"""Classify raw model outputs into defect types. Diagnostic only: nothing here repairs or rescores an output.

Categories (an output can have several):
  empty                     no text generated (immediate end-of-sequence)
  prompt_echo               the model repeated the instruction/prompt instead of answering
  no_json_object            no '{' at all
  truncated                 hit the max_new_tokens cap before the JSON object closed
  malformed_json            object closed but is not valid JSON (e.g. missing commas between list items)
  missing_fields / extra_fields / invalid_risk_label / invalid_status:<value>
  spans_source_tags         'supporting_spans' holds evidence-source tags such as "official_website/user_reported"
  spans_from_evidence_lines spans copied from the rules engine's evidence lines ("- [src/status] dim: stance — text")
  spans_not_verbatim        spans that occur nowhere in the submitted case material (job text, recruiter message, user evidence)
  explanation_unquoted      explanation quotes text that is not in the case material
  contract_valid            no structural defect (the only "pass" label)
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

from recruitshield.adaption import contract

RISK = {"high_risk_indicator", "review_required", "no_major_indicators", "unresolved"}
STATUS = {"supported", "contradicted", "conflicting", "unresolved"}
DIMS = ("company_existence", "vacancy_existence", "recruiter_identity", "recruiter_authorization")
KEYS = {"risk_category", *DIMS, "supporting_spans", "explanation", "uncertainty"}
TAG = re.compile(r"\b[a-z_]+/(?:user_reported|derived|verified|retrieved|unverified|reported)\b")
EVLINE = re.compile(r"^\s*-?\s*\[[a-z_]+/[a-z_]+\]|\b(?:company_existence|vacancy_existence|recruiter_identity|recruiter_authorization|context):\s*(?:supports|contradicts|neutral)\b")
_WS = re.compile(r"\s+")


def _norm(s: str) -> str:
    return _WS.sub(" ", s).strip().lower()


def case_material(request: dict[str, Any]) -> str:
    parts = [request.get("job_text") or "", request.get("recruiter_message") or ""]
    parts += [str(e.get("supporting_text") or "") for e in request.get("user_evidence") or []]
    return "\n".join(parts)


def classify(output: str, output_tokens: int, request: dict[str, Any], max_new_tokens: int = 384) -> list[str]:
    text = output or ""
    d: list[str] = []
    if not text.strip():
        return ["empty"]
    if "[INST]" in text or "You assess recruitment cases" in text:
        d.append("prompt_echo")
    if "{" not in text:
        return d + ["no_json_object"]
    closed = _closed(text)
    if not closed and output_tokens >= max_new_tokens:
        d.append("truncated")
    obj = contract.extract_json(text)
    if obj is None:
        if closed:
            d.append("malformed_json")
        elif "truncated" not in d:
            d.append("unterminated_json")
        return d
    if missing := sorted(KEYS - set(obj)):
        d.append("missing_fields:" + ",".join(missing))
    if extra := sorted(set(obj) - KEYS):
        d.append("extra_fields:" + ",".join(extra))
    if obj.get("risk_category") not in RISK:
        d.append(f"invalid_risk_label:{obj.get('risk_category')}")
    for k in DIMS:
        if k in obj and obj[k] not in STATUS:
            d.append(f"invalid_status:{obj[k]}")
    spans = obj.get("supporting_spans") if isinstance(obj.get("supporting_spans"), list) else []
    hay = _norm(case_material(request))
    if any(TAG.search(str(s)) for s in spans):
        d.append("spans_source_tags")
    if any(EVLINE.search(str(s)) for s in spans):
        d.append("spans_from_evidence_lines")
    if any(len(str(s)) >= 8 and _norm(str(s)) not in hay for s in spans):
        d.append("spans_not_verbatim")
    quotes = re.findall(r'"([^"]{8,})"', str(obj.get("explanation") or ""))
    if any(_norm(q) not in hay for q in quotes):
        d.append("explanation_unquoted")
    if not contract.validate_output(obj) and not any(x.startswith(("prompt_echo", "truncated")) for x in d):
        d.append("contract_valid")
    return d


def _closed(text: str) -> bool:
    from recruitshield.adaption.inference import json_object_closed

    return json_object_closed(text)


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """rows: [{case_id, output, output_tokens, request}] -> counts by top-level defect family."""
    per = []
    c: Counter[str] = Counter()
    for r in rows:
        labels = classify(r["output"], int(r.get("output_tokens") or 0), r["request"])
        fam = sorted({x.split(":")[0] for x in labels})
        c.update(fam)
        per.append({"case_id": r["case_id"], "defects": labels})
    return {"n": len(rows), "counts": dict(sorted(c.items())), "cases": per}


if __name__ == "__main__":
    import sys

    print(json.dumps(classify(sys.stdin.read(), 0, {}), indent=1))
