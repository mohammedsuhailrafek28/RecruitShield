"""Adaption-enhanced linguistic diversity with label preservation enforced locally.

    python -m recruitshield_ml.scenarios.enhancement prepare           # writes the upload file
    python -m recruitshield_ml.scenarios.enhancement ingest <download>  # audits Adaption's rephrased rows

What the platform documents (adaption SDK 0.21.0, datasets.adapt): the adaptation pipeline "improves the rows already in
the dataset without changing how many there are"; recipe toggles are prompt_rephrase, deduplication and reasoning_traces;
brand_controls.blueprint is "injected as a system prompt for every generated completion"; downloads carry
enhanced_prompt / enhanced_completion and original_* columns (stated in datasets.invent: original_* are null only for
invented data). Nothing documents that labels, ids or facts are preserved. So:

  * only the observable case text is uploaded, as the prompt column; labels never leave this machine;
  * counterfactual pairs are NOT sent (independent rephrasing would break their one-sentence difference);
  * the generated completion is discarded; labels come from the unchanged evidence slots (policy.py);
  * every returned row must keep every decisive fact, introduce no new decisive fact, and keep its entity anchors;
    quotes are re-grounded in the new wording; the row then goes through the full Phase 2C audit again.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from recruitshield_ml.adaption_data.real_export import demand_sentence

from .audit_v2 import LEAK, OUT_DATA, OUT_REP
from .generate import DIM_NAME, EVIDENCE_NOTE, RULE_TEXT, contract
from .policy import assess
from .schema import Observable

UPLOAD = OUT_DATA / "adaption_enhance_upload.jsonl"

# Meaning-bearing cues per evidence value. A rephrased row keeps a decisive fact only if one sentence carries the cue.
SEMANTIC: dict[str, str] = {
    "company:registry_active": r"regist\w*.*\b(?:active|incorporat\w*|since|status)|\b(?:active|incorporat\w*)\b.*regist",
    "company:registry_absent": r"\b(?:no|not|cannot|could not|couldn't)\b.*\bregist|regist\w*.*\b(?:no (?:entity|record|company)|not (?:found|listed)|returns? no)",
    "company:registry_dissolved": r"dissolv|struck off|wound up|closed|liquidat",
    "company:registry_conflict": r"(?:active.*(?:dissolv|struck off|liquidat))|(?:(?:dissolv|struck off|liquidat).*active)",
    "vacancy:official_careers_listed": r"careers? (?:page|site)|official.*(?:list|show|post)",
    "vacancy:hr_confirms_opening": r"(?:opening|vacanc\w*|role|position)\b.*\b(?:exists|is real|still open|being filled)|\bis hiring (?:a|an)\b",
    "vacancy:company_denies_opening": r"(?:no|not)\b.*(?:opening|vacanc|hiring|position)",
    "vacancy:listing_conflict": r"(?:filled|withdrawn|closed)",
    "recruiter_identity:directory_listed": r"directory|team page|contact page|published",
    "recruiter_identity:hr_confirms_employee": r"confirm\w*.*\b(?:works? (?:in|for|at)|employed by|is employed|on (?:its|the) staff)",
    "recruiter_identity:company_denies_employee": r"(?:nobody|no one|not|never)\b.*(?:work|employ|staff|recruit)|\bno recruiter\b",
    "recruiter_identity:lookalike_domain": r"regist\w* \d+ days|not owned|unconnected|unrelated",
    "recruiter_identity:identity_conflict": r"left|moved to another",
    "recruiter_identity:agency_confirms_employee": r"confirm\w*.*\b(?:one of its recruiters|works there|works for (?:the agency|it))",
    "authorization:company_confirms_mandate": r"authori[sz]|mandate|assigned|on its behalf",
    "authorization:company_denies_mandate": r"(?:not|never|no)\b.*(?:engag|authori[sz]|authority|involved|worked with)",
    "company_policy:states_never_charges": r"free of charge|pay for nothing|covers all recruitment costs|no cost",
}
# Generic detectors for each decisive slot: a sentence that matches one of these introduces a fact for that slot.
SLOT_DETECT: dict[str, str] = {
    "company": r"\bregist(?:ry|er|ered)\b|incorporat|struck off|dissolv|liquidat|wound up",
    "vacancy": r"careers? (?:page|site)|(?:opening|vacanc\w*|position) (?:exists|is real|was filled|was withdrawn)|not hiring|no such",
    "recruiter_identity": r"staff directory|team page|webmail|domain (?:was )?regist|works? (?:in|for) (?:its|the) recruit|left the company",
    "authorization": r"mandate|authori[sz]ed to recruit|has not engaged|on its behalf|no authority",
    "company_policy": r"free of charge|pay for nothing|covers all recruitment costs",
}
# Request detection for rephrased text: the backend lexicon (demand_sentence) misses plain paraphrases such as
# "told the candidate to pay £180 for training", so a money amount or credential cue plus a request verb also counts.
MONEY = re.compile(r"(?:[$€£₹₦₱]|\b(?:AED|KES|S\$|C\$|R\$|zl)\s?)\s?\d[\d,.]*|\d[\d,.]*\s?(?:zl|AED|KES)\b")
REQUEST_VERB = re.compile(r"\b(?:pay|paid|send|sent|transfer|buy|purchase|deposit|remit|wire|asked|asks|told|wants|requested|requires?|must|need(?:s|ed)? to|"
                          r"forward|share|install|download|read out|upload|give)\b", re.I)
CREDENTIAL_CUE = re.compile(r"password|log-?in|card (?:number|details)|debit card|credit card|both sides|security code|expiry|one-time code|verification code|otp|remote-access|"
                            r"screen-sharing|access code|passport|id card|national id|selfie", re.I)
LAWFUL = re.compile(r"employer (?:covers|pays|meets)|at (?:our|no) cost|free of charge|optional|paid (?:for )?by the employer|"
                    r"(?:HR|onboarding) (?:portal|system)|covers all recruitment costs", re.I)


def is_request(sent: str) -> bool:
    if demand_sentence(sent):
        return True
    return bool(REQUEST_VERB.search(sent)) and bool(MONEY.search(sent) or CREDENTIAL_CUE.search(sent)) and not LAWFUL.search(sent)


# each slot detector also covers every phrasing of that slot's values, so that an equivalent rewording is not "new"
SLOT_DETECT = {slot: "|".join([f"(?:{pat})"] + [f"(?:{v})" for k, v in SEMANTIC.items() if k.split(":")[0] == slot])
               for slot, pat in SLOT_DETECT.items()}

SLOT_ANCHOR = {"company": ("company",), "vacancy": ("role",), "recruiter_identity": ("recruiter", "lookalike_domain"),
               "authorization": ("agency", "recruiter"), "company_policy": ("company", "domain"), "financial": (), "credential": ()}

ANCHORS = ("company", "recruiter", "domain", "lookalike_domain", "agency", "amount", "role")
SENT = re.compile(r"(?<=[.!?\"])\s+|\n+")


def prepare(full_path: Path = OUT_DATA / "dataset_v2_full.jsonl") -> dict[str, Any]:
    rows = [json.loads(x) for x in full_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    paired = {r["family_id"] for r in rows if r["variant"] == "cf"}
    singles = [r for r in rows if r["family_id"] not in paired]
    with open(UPLOAD, "w", encoding="utf-8") as f:
        for r in singles:  # the prompt column is the case text only; the id column is not mapped
            f.write(json.dumps({"case_text": r["case_material"], "row_ref": r["example_id"]}, ensure_ascii=False) + "\n")
    meta = {"rows": len(singles), "excluded_counterfactual_rows": len(rows) - len(singles),
            "sha256": hashlib.sha256(UPLOAD.read_bytes()).hexdigest(),
            "column_mapping": {"prompt": "case_text"}, "unmapped_columns": ["row_ref"],
            "recipes": {"prompt_rephrase": True, "deduplication": False, "reasoning_traces": False}}
    (OUT_DATA / "adaption_enhance_upload.meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in SENT.split(text) if s.strip()]


def check_enhanced(orig: dict[str, Any], new_text: str) -> tuple[list[str], dict[str, str]]:
    """Return (problems, new_slot_quotes) for one rephrased case text."""
    problems: list[str] = []
    obs = orig["observable"]
    a = assess(Observable(**obs))
    sents = _sentences(new_text)
    for k in ANCHORS:  # entity anchors present in the original must survive
        v = orig["entities"].get(k)
        if v and v in orig["case_material"] and v not in new_text:
            problems.append(f"anchor_lost:{k}")
    # each decisive fact needs its own sentence: matching its meaning cue AND naming its own entity anchor;
    # sentences are assigned one-to-one (bipartite matching), so one sentence cannot stand in for two facts
    cand: dict[str, list[int]] = {}
    for slot in a.decisive_slots:
        anchors = [orig["entities"][k] for k in SLOT_ANCHOR[slot] if orig["entities"].get(k)]
        if slot in ("financial", "credential"):
            ok = [i for i, x in enumerate(sents) if is_request(x)]
            if slot == "financial":
                ok = [i for i in ok if orig["entities"]["amount"] in sents[i] or orig["entities"]["amount"] not in orig["case_material"]]
        else:
            pat = re.compile(SEMANTIC[f"{slot}:{obs[slot]}"], re.I)
            ok = [i for i, x in enumerate(sents) if pat.search(x) and (not anchors or any(an in x for an in anchors))]
        cand[slot] = ok
    match: dict[int, str] = {}

    def assign(slot: str, seen: set[int]) -> bool:
        for i in cand[slot]:
            if i in seen:
                continue
            seen.add(i)
            if i not in match or assign(match[i], seen):
                match[i] = slot
                return True
        return False

    for slot in a.decisive_slots:
        if not assign(slot, set()):
            problems.append(f"decisive_fact_lost:{slot}")
    quotes = {slot: sents[i] for i, slot in match.items()}
    # no new decisive facts: the rephrased text may not contain MORE sentences about a slot (or more requests) than the
    # original did. Counting against the original avoids flagging facts that were already there (e.g. a careers page in a
    # policy statement); splitting a sentence in two can only make this stricter.
    old_sents = _sentences(orig["case_material"])
    for slot, detect in SLOT_DETECT.items():
        rx = re.compile(detect, re.I)
        if sum(bool(rx.search(x)) for x in sents) > sum(bool(rx.search(x)) for x in old_sents):
            problems.append(f"new_fact_introduced:{slot}")
    if sum(is_request(x) for x in sents) > sum(is_request(x) for x in old_sents):
        problems.append("new_fact_introduced:demand")
    m = LEAK.search(new_text)
    if m:
        problems.append(f"leakage:{m.group(0).lower()}")
    return problems, quotes


def rebuild_row(orig: dict[str, Any], new_text: str, quotes: dict[str, str]) -> dict[str, Any]:
    a = assess(Observable(**orig["observable"]))
    spans = [quotes[s] for s in a.decisive_slots if s in quotes]
    dims = {"company_existence": a.company_existence, "vacancy_existence": a.vacancy_existence,
            "recruiter_identity": a.recruiter_identity, "recruiter_authorization": a.recruiter_authorization}
    open_dims = [DIM_NAME[d] for d, v in dims.items() if v == "unresolved"]
    quoted = "; ".join(f"\"{sp}\"" for sp in spans[:3])
    output = {"risk_category": a.risk_category, **dims, "supporting_spans": spans,
              "explanation": RULE_TEXT[a.rule] + (f": {quoted}" if quoted else "."),
              "uncertainty": ("Not established from the case: " + ", ".join(open_dims) + ".") if open_dims else
              "All four points are covered by reported checks; they were not independently re-checked."}
    assert not contract.validate_output(output)
    row = dict(orig)
    row.update({"example_id": orig["example_id"] + "-ad", "case_material": new_text, "response": json.dumps(output, ensure_ascii=False),
                "instruction": contract.render(EVIDENCE_NOTE + "\n" + new_text, "(none beyond the case material)"), "spans": spans,
                "slot_sentences": {**{k: v for k, v in orig["slot_sentences"].items() if v in new_text}, **quotes}})
    row["provenance"] = {**orig["provenance"], "adaption_generated": True, "adaption_step": "datasets.adapt prompt_rephrase",
                         "original_text_sha256": hashlib.sha256(orig["case_material"].encode()).hexdigest()}
    return row


def ingest(download: Path, full_path: Path = OUT_DATA / "dataset_v2_full.jsonl") -> dict[str, Any]:
    orig = {r["case_material"]: r for r in (json.loads(x) for x in full_path.read_text(encoding="utf-8").splitlines() if x.strip())}
    out_rows: list[dict[str, Any]] = []
    report: Counter[str] = Counter()
    for line in download.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        src = d.get("original_prompt") or d.get("case_text")
        new = d.get("enhanced_prompt")
        if src not in orig or not isinstance(new, str):
            report["unjoinable_row"] += 1
            continue
        problems, quotes = check_enhanced(orig[src], new)
        if problems:
            report.update(p.split(":")[0] + ":" + p.split(":")[1] for p in problems)
            continue
        out_rows.append(rebuild_row(orig[src], new, quotes))
    dest = OUT_DATA / "adaption_enhanced_candidates.jsonl"
    with open(dest, "w", encoding="utf-8") as f:
        for r in out_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = {"accepted_before_phase2c_audit": len(out_rows), "rejections": dict(report),
               "next": "python -m recruitshield_ml.scenarios.audit_v2 --in data/scenarios/v2/adaption_enhanced_candidates.jsonl "
                       "(then replace the matching originals; counterfactual pairs are untouched)"}
    (OUT_REP / "enhancement_ingest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "prepare":
        print(json.dumps(prepare(), indent=2))
    elif len(sys.argv) >= 3 and sys.argv[1] == "ingest":
        print(json.dumps(ingest(Path(sys.argv[2])), indent=2))
    else:
        print(__doc__)
