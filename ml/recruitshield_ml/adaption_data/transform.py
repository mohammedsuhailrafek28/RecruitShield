"""Build an inference-aligned training artifact from the Adaption export.

Input  := observable case material only (what the deployed model will see):
          job text, recruiter communication, and evidence as described in the case,
          explicitly marked as *reported in the case, not independently retrieved*.
Output := assessment JSON: risk_category, four dimension statuses, supporting_spans
          (verbatim from the new input), a grounded explanation, and uncertainty.

Rules: the original export is never modified; nothing is invented — a field that
is not present in the row stays absent; label-revealing text is removed from the
input, never moved into it; rows that cannot be made inference-aligned are
rejected with reasons. Row counts are reported against the 1,000-row SFT minimum.

    python -m recruitshield_ml.adaption_data.transform <export.jsonl|csv|json>
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from recruitshield.adaption import contract
from recruitshield.adaption.contract import STATUS_MAP

from .leakage import L1_LABEL, L3_GENERATE, L6_RETRIEVED, RISK_TOKENS, row_flags, single_label_statements
from .validate import DIM_ALIASES, OUT_DIR, RISK_LABELS, SFT_MIN_ROWS, load_rows, normalize_row

OBSERVABLE_KEYS = {
    "job_text": ("job_posting", "job_description", "job_text", "posting", "advertisement", "job_ad"),
    "recruiter_message": ("recruitment_message", "recruiter_message", "message", "communication", "email", "whatsapp_message", "chat"),
    "evidence": ("evidence", "evidence_records", "evidence_items", "sources", "observations"),
    "salary": ("salary", "salary_offer", "compensation"),
}
EVIDENCE_HEADER = "Evidence described in the case (reported, not independently retrieved by the assessor):"
_SENT = re.compile(r"(?<=[.!?\n])\s+")


def _get(obj: Any, names: tuple[str, ...]) -> Any:
    if isinstance(obj, dict):
        for n in names:
            if n in obj and obj[n] not in (None, "", [], {}):
                return obj[n]
        for v in obj.values():
            r = _get(v, names)
            if r is not None:
                return r
    return None


def _evidence_lines(ev: Any) -> list[str]:
    lines = []
    items = ev if isinstance(ev, list) else [ev]
    for it in items:
        if isinstance(it, dict):
            parts = [f"{k}: {v}" for k, v in it.items() if k not in ("label", "ground_truth", "expected", "is_fraud", "verdict") and isinstance(v, (str, int, float))]
            if parts:
                lines.append("- " + "; ".join(parts))
        elif isinstance(it, str) and it.strip():
            lines.append("- " + it.strip())
    return lines


def strip_leakage(prompt: str) -> tuple[str, list[str]]:
    """Remove sentences/lines that reveal labels or ask for generation; mark retrieval claims as reported."""
    removed: list[str] = []
    kept: list[str] = []
    for line in prompt.splitlines():
        sents = _SENT.split(line) if line.strip() else [line]
        out_sents = []
        for s in sents:
            leak = L1_LABEL.search(s) or single_label_statements(s) or L3_GENERATE.search(s)
            if leak:
                removed.append(s.strip()[:160])
                continue
            out_sents.append(s)
        kept.append(" ".join(out_sents).rstrip())
    text = "\n".join(kept)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if L6_RETRIEVED.search(text):
        text = EVIDENCE_HEADER + "\n" + text
    return text, removed


def build_input(row: dict[str, Any]) -> tuple[str | None, str, list[str]]:
    """Return (input_text, mode, removed_segments)."""
    target = row["target"] or {}
    flags = row_flags(row["prompt"], [])
    if "L3_generation_task" in flags:
        parts = []
        job = _get(target, OBSERVABLE_KEYS["job_text"])
        msg = _get(target, OBSERVABLE_KEYS["recruiter_message"])
        ev = _get(target, OBSERVABLE_KEYS["evidence"])
        sal = _get(target, OBSERVABLE_KEYS["salary"])
        if isinstance(job, str):
            parts.append(f"Job description:\n{job.strip()}")
        if isinstance(msg, str):
            parts.append(f"Recruiter communication:\n{msg.strip()}")
        if isinstance(sal, (str, int, float)):
            parts.append(f"Stated salary: {sal}")
        if ev is not None and _evidence_lines(ev):
            parts.append(EVIDENCE_HEADER + "\n" + "\n".join(_evidence_lines(ev)))
        if not (isinstance(job, str) or isinstance(msg, str)):
            return None, "generation_without_observable_case", []
        text, removed = strip_leakage("\n\n".join(parts))
        return text, "rebuilt_from_generated_case", removed
    text, removed = strip_leakage(row["prompt"])
    return text, "stripped_prompt", removed


def _status(v: Any) -> str | None:
    """Map the dataset's status vocabulary onto the inference contract; unknown values are not guessed."""
    if isinstance(v, dict):
        v = v.get("status")
    if v is None:
        return None
    return STATUS_MAP.get(str(v).lower().strip())


def uncertainty_for(risk: str, dims: dict[str, str | None]) -> str:
    unresolved = [d for d, s in dims.items() if s in (None, "unresolved")]
    if risk == "unresolved":
        return f"high — insufficient independent evidence ({', '.join(unresolved) or 'several dimensions'} unresolved); abstain"
    if risk == "high_risk_indicator":
        return "low that the quoted indicator is present; it does not by itself identify who is responsible"
    return f"moderate — verification needed ({', '.join(unresolved) or 'conflicting signals'})"


def build_output(row: dict[str, Any], input_text: str) -> tuple[dict[str, Any] | None, str | None]:
    risk = row["risk"]
    if risk not in RISK_LABELS:
        return None, "invalid_or_missing_risk_label"
    dims = {d: _status(row["dims"].get(d)) for d in DIM_ALIASES}
    if any(v is None for v in dims.values()):
        return None, "missing_or_unmappable_dimension_labels"
    low = input_text.lower()
    spans = [s.strip() for s in row["spans"] if s.strip() and s.strip().lower() in low]
    dropped = len(row["spans"]) - len(spans)
    if risk == "high_risk_indicator" and not spans:
        return None, "high_risk_without_grounded_span_after_transformation"
    rationale = _get(row["target"], ("rationale", "explanation", "reasoning", "justification"))
    explanation = None
    if isinstance(rationale, str):
        quoted = re.findall(r"[\"“']([^\"”']{8,})[\"”']", rationale)
        leaks = L1_LABEL.search(rationale) or any(t in rationale.lower() for t in ("ground truth", "expected label"))
        if all(q.lower() in low for q in quoted) and not leaks:
            explanation = rationale.strip()
    if explanation is None:
        bits = [f"{d.replace('_', ' ')}: {s}" for d, s in dims.items()]
        explanation = ("Indicators quoted from the case: " + "; ".join(f'"{s}"' for s in spans) + ". " if spans else "No indicator quoted. ") + \
                      "Dimension assessment — " + "; ".join(bits) + "."
    out = {"risk_category": risk, **dims, "supporting_spans": spans, "explanation": explanation, "uncertainty": uncertainty_for(risk, dims)}
    if dropped:
        out["_dropped_ungrounded_spans"] = dropped
    return out, None


def transform(path: Path, out_dir: Path = OUT_DIR / "inference_aligned") -> dict[str, Any]:
    raw = path.read_bytes()
    before = hashlib.sha256(raw).hexdigest()
    rows = load_rows(path)
    norm = [normalize_row(i, r) for i, r in enumerate(rows)]
    accepted, rejected = [], []
    modes: Counter[str] = Counter()
    leak_counts: Counter[str] = Counter()
    for r in norm:
        for k in row_flags(r["prompt"], r["spans"]):
            leak_counts[k] += 1
        inp, mode, removed = build_input(r)
        modes[mode] += 1
        if inp is None or len(inp) < 40:
            rejected.append({"source_row": r["index"], "reason": mode if inp is None else "too_little_observable_content_after_stripping"})
            continue
        residual = row_flags(inp, [])
        residual.pop("L6_synthetic_evidence_as_retrieved", None)  # now explicitly marked as reported
        if residual:
            rejected.append({"source_row": r["index"], "reason": "residual_leakage", "flags": list(residual)})
            continue
        out, why = build_output(r, inp)
        if out is None:
            rejected.append({"source_row": r["index"], "reason": why})
            continue
        out.pop("_dropped_ungrounded_spans", None)
        problems = contract.validate_output(out)
        if problems:
            rejected.append({"source_row": r["index"], "reason": "output_fails_contract", "flags": problems})
            continue
        instruction = contract.render(inp, "(evidence, if any, is included in the case material above)")
        accepted.append({"instruction": instruction, "response": json.dumps(out, ensure_ascii=False), "scenario_id": r["scenario_id"], "source_row": r["index"],
                         "mode": mode, "removed_segments": removed, "provenance": "synthetic:adaption_adaptive_data:inference_aligned"})
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "accepted.jsonl", "w", encoding="utf-8") as f:
        for a in accepted:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")
    with open(out_dir / "rejected.jsonl", "w", encoding="utf-8") as f:
        for x in rejected:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    with open(out_dir / "adaption_upload.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["instruction", "response"])
        for a in accepted:
            w.writerow([a["instruction"], a["response"]])
    n = len(accepted)
    report = {
        "source_file": str(path), "source_sha256_before": before, "source_sha256_after": hashlib.sha256(path.read_bytes()).hexdigest(),
        "rows": len(norm), "leakage_flags_in_original_inputs": dict(leak_counts), "input_construction_modes": dict(modes),
        "accepted": n, "rejected": len(rejected), "rejection_reasons": dict(Counter(x["reason"] for x in rejected)),
        "risk_distribution_accepted": dict(Counter(json.loads(a["response"])["risk_category"] for a in accepted)),
        "sft_minimum_rows": SFT_MIN_ROWS, "shortfall_rows": max(0, SFT_MIN_ROWS - n),
        "augmentation_options_if_short": [
            "Quote only (free): python -m recruitshield_ml.adaption_data.estimate --dataset-id <ID> --domain-rows <N>",
            "SDK datasets.augment(..., similar_rows=N, estimate=True) quotes rows generated in the style of the dataset (verify the style is the corrected, inference-aligned one first)",
            "Regenerate with docs/adaption/adaption_prompt_v2.txt (inference-aligned instructions); quote before running",
            "Pass augmentation_domain_rows / augmentation_general_rows to autoscientist.create (counts toward the minimum; priced before training; requires explicit authorization)",
        ],
        "never_invented": "Inputs contain only text present in the original row; label-revealing sentences were removed, not rewritten.",
    }
    report["source_unmodified"] = report["source_sha256_before"] == report["source_sha256_after"]
    (out_dir / "transform_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("path", type=Path)
    ap.add_argument("--out", type=Path, default=OUT_DIR / "inference_aligned")
    a = ap.parse_args(argv)
    rep = transform(a.path, a.out)
    print(json.dumps({k: rep[k] for k in ("rows", "accepted", "rejected", "rejection_reasons", "leakage_flags_in_original_inputs", "shortfall_rows", "source_unmodified")}, indent=2))
    return 0


__all__ = ["RISK_TOKENS", "transform"]

if __name__ == "__main__":
    raise SystemExit(main())
