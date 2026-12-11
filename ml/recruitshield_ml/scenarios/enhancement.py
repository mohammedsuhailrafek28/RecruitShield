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

ANCHORS = ("company", "recruiter", "domain", "lookalike_domain", "agency", "amount", "role", "salary_text")
# non-decisive observable facts must also survive (they carry the irrelevant-feature balance the dataset was built for)
NON_DECISIVE = {
    "communication:messaging_app_switch": r"messaging",
    "communication:urgency": r"within a few hours|end of the day|by tonight|urgent|pressed|hurry|quickly",
    "sources:copies_one_origin": r"identical|same (?:advert|ad|listing|reference)|copies|copied|word for word",
    "salary:high": r"above|higher|double|twice|well over",
}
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


PERIOD_SYNONYMS = {
    "a month": r"(?:a|per|each|every) month|monthly|/\s?month|a-month",
    "a year": r"(?:a|per|each|every) year|annually|per annum|yearly|annual|/\s?year|a-year",
}


def _anchor_present(kind: str, value: str, text: str) -> bool:
    """Exact anchor, except: salary may restate its period with an equivalent word (the amount itself must be identical),
    and role titles compare case-insensitively. A salary with its period dropped does NOT pass."""
    if value in text:
        return True
    if kind == "role":
        return value.lower() in text.lower()
    if kind == "salary_text":
        for per, syn in PERIOD_SYNONYMS.items():
            if value.endswith(" " + per):
                amount = value[: -len(per) - 1]
                return bool(re.search(re.escape(amount) + r"\s*(?:\(\w+\)\s*)?(?:" + syn + r")\b", text, re.I))
    return False


def check_enhanced(orig: dict[str, Any], new_text: str) -> tuple[list[str], dict[str, str]]:
    """Return (problems, new_slot_quotes) for one rephrased case text."""
    problems: list[str] = []
    obs = orig["observable"]
    a = assess(Observable(**obs))
    sents = _sentences(new_text)
    for k in ANCHORS:  # entity anchors present in the original must survive
        v = orig["entities"].get(k)
        if v and v in orig["case_material"] and not _anchor_present(k, v, new_text):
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
    old = _sentences(orig["case_material"])
    for key, cue in NON_DECISIVE.items():
        slot, val = key.split(":")
        present = (obs.get(slot) if slot in obs else orig["context"].get(slot)) == val
        rx = re.compile(cue, re.I)
        # count against the original: the cue word may also occur elsewhere (e.g. "messaging" in the channel intro)
        if present and sum(bool(rx.search(x)) for x in sents) < sum(bool(rx.search(x)) for x in old):
            problems.append(f"fact_removed:{key}")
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


# ---- Phase 3B: stricter equivalence checks for real Adaption rewrites ---------------------------------------
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
DOMAIN = re.compile(r"[\w.@+-]+\.example(?:/[\w/.-]*)?", re.I)
NEG = re.compile(r"\b(?:no|not|never|nobody|none|nothing|nowhere|cannot|without|neither|nor|yet to|absent|lacks?|fail\w*|unable|"
                 r"den(?:y|ies|ied)|unrelated|unconnected|unaffiliated|dissolved|struck off|wound up|closed|liquidation)\b|n't\b", re.I)
CLAIM_CUE = re.compile(r"\b(?:says?|said|claims?|claimed|according to|asserts?|states?|presents?|introduc\w*|purports?|represent\w*)\b", re.I)
PENDING_CUE = re.compile(r"\b(?:not yet|yet to|awaiting|still waiting|pending|no (?:reply|response|confirmation)|unconfirmed)\b", re.I)
WEBMAIL_CUE = re.compile(r"\b(?:webmail|free (?:e-?mail|mail)|personal (?:e-?mail|webmail|account|address))\b", re.I)


def _nums(t: str) -> list[str]:
    return sorted(x.replace(",", "").rstrip(".") for x in NUM.findall(t))


def phase3b_checks(orig: dict[str, Any], new_text: str, quotes: dict[str, str], persona: str | None = None) -> list[str]:
    problems: list[str] = []
    old = orig["case_material"]
    if _nums(old) != _nums(new_text):
        problems.append("numbers_changed")
    norm = lambda t: sorted({d.rstrip(".,;:").lower() for d in DOMAIN.findall(t)})  # noqa: E731
    if norm(old) != norm(new_text):
        problems.append("domains_or_emails_changed")
    for slot, q in quotes.items():  # negation polarity of every decisive fact
        src = orig["slot_sentences"].get(slot)
        if src and slot not in ("financial", "credential") and bool(NEG.search(src)) != bool(NEG.search(q)):
            problems.append(f"negation_changed:{slot}")
    o = orig["observable"]
    if o["authorization"] == "agency_claims_unconfirmed" and not any(
            CLAIM_CUE.search(x) and PENDING_CUE.search(x) for x in _sentences(new_text)):
        problems.append("uncertainty_changed:agency_claim_no_longer_pending")
    if o["recruiter_identity"] == "free_email_only" and not WEBMAIL_CUE.search(new_text):
        problems.append("uncertainty_changed:webmail_contact_lost")
    # a recruiter's claimed affiliation must not become an asserted one unless identity is supported by evidence
    if orig["labels"]["recruiter_identity"] != "supported":
        e = orig["entities"]
        rn, co = re.escape(e["recruiter"]), re.escape(e["company"])
        affil = re.compile(rf"{rn}[^.\n]{{0,40}}\b(?:representing|on behalf of|from|of|at|with|working for|employed by)\s+{co}|"
                           rf"{co}(?:'s)?\s+(?:recruiter|hr|talent|hiring|recruitment)[^.\n]{{0,30}}{rn}", re.I)
        if len(affil.findall(new_text)) > len(affil.findall(old)):
            problems.append("uncertainty_changed:recruiter_affiliation_asserted")
    if persona:
        toks = re.findall(r"\w+", persona.lower())
        grams = {" ".join(toks[i:i + 6]) for i in range(len(toks) - 5)}
        nt = " ".join(re.findall(r"\w+", new_text.lower()))
        if any(g in nt for g in grams):
            problems.append("persona_text_present")
    return problems


def similarity(a: str, b: str) -> float:
    import difflib

    ta, tb = re.findall(r"\w+", a.lower()), re.findall(r"\w+", b.lower())
    return difflib.SequenceMatcher(None, ta, tb, autojunk=False).ratio()


# ---- robust ingestion of the Adaption download (Phase 3A) ------------------------------------------------------
ENHANCED_COLS = ("enhanced_prompt", "prompt_enhanced", "adapted_prompt", "rephrased_prompt", "enhanced_case_text", "new_prompt")
ORIGINAL_COLS = ("original_prompt", "case_text", "original_case_text", "source_prompt", "original_text", "input_prompt")
ID_COLS = ("row_ref", "original_row_ref", "metadata.row_ref", "source_row_ref", "id_row_ref")
IGNORED_COLS = ("enhanced_completion", "completion", "original_completion", "response", "label", "labels")  # never read
ID_LEAK = re.compile(r"\brsv2-\d{5}|\brow_ref\b|\bcase_text\b|\bfamily_id\b|\bexample_id\b|\b(?:risk_category|company_existence|"
                     r"vacancy_existence|recruiter_identity|recruiter_authorization)\b|[{}]", re.I)


def load_download(path: Path) -> tuple[list[dict[str, Any]], str]:
    """Read JSONL, JSON (list or {data: [...]}), CSV or Parquet into flat dicts. Nested dicts are flattened with dots."""
    suf = path.suffix.lower()
    if suf in (".jsonl", ".ndjson"):
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    elif suf == ".json":
        obj = json.loads(path.read_text(encoding="utf-8"))
        rows = obj if isinstance(obj, list) else next((v for v in obj.values() if isinstance(v, list)), [])
    elif suf in (".csv", ".parquet"):
        import pandas as pd

        try:
            df = pd.read_csv(path, dtype=str, keep_default_na=False) if suf == ".csv" else pd.read_parquet(path)
        except ImportError as exc:
            raise SystemExit(f"Reading {suf} needs an extra package ({exc}). Re-download as JSONL, or pip install pyarrow.") from exc
        rows = df.to_dict(orient="records")
    else:
        raise SystemExit(f"Unsupported download format {suf!r}; use JSONL, JSON, CSV or Parquet.")

    def flat(d: dict[str, Any], pre: str = "") -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in d.items():
            if isinstance(v, dict):
                out.update(flat(v, f"{pre}{k}."))
            else:
                out[f"{pre}{k}"] = v
        return out

    return [flat(r) for r in rows if isinstance(r, dict)], suf


def _pick_col(cols: set[str], candidates: tuple[str, ...]) -> str | None:
    for c in candidates:
        if c in cols:
            return c
    return None


def detect_columns(rows: list[dict[str, Any]]) -> dict[str, str | None]:
    cols = set().union(*(r.keys() for r in rows)) if rows else set()
    enhanced = _pick_col(cols, ENHANCED_COLS)
    original = _pick_col(cols, ORIGINAL_COLS)
    if enhanced is None and original is not None and "case_text" in cols:
        enhanced = "case_text"  # rewritten in place, original kept in original_*
    if enhanced is None and original is not None and "prompt" in cols:
        enhanced = "prompt"
    return {"enhanced": enhanced, "original": original, "row_ref": _pick_col(cols, ID_COLS),
            "ignored_present": ",".join(sorted(c for c in cols if c in IGNORED_COLS)) or None}


def match_rows(dl: list[dict[str, Any]], cols: dict[str, str | None], originals: dict[str, dict[str, Any]],
               report: Counter[str]) -> list[tuple[dict[str, Any], str, dict[str, Any]]]:
    """Return (original_row, enhanced_text) pairs. Ordering is never used. A match needs row_ref AND agreement with the
    original text (when exported) or with every entity anchor; without row_ref it needs an exact original-text match.
    Anything ambiguous (duplicate refs, one original claimed twice, ref and text disagreeing) is rejected."""
    by_text = {r["case_material"]: rid for rid, r in originals.items()}
    claims: dict[str, list[str]] = {}
    records: dict[str, dict[str, Any]] = {}
    for d in dl:
        new = d.get(cols["enhanced"] or "")
        if not isinstance(new, str) or not new.strip():
            report["no_enhanced_text"] += 1
            continue
        ref = str(d.get(cols["row_ref"] or "") or "").strip() or None
        otext = d.get(cols["original"] or "")
        otext = otext if isinstance(otext, str) and otext.strip() else None
        rid = None
        if ref is not None:
            if ref not in originals:
                report["unknown_row_ref"] += 1
                continue
            if otext is not None and otext != originals[ref]["case_material"]:
                report["row_ref_and_original_text_disagree"] += 1
                continue
            if otext is None:  # verify the ref independently through the entity anchors of the original
                e = originals[ref]["entities"]
                if not all(e[k] in new for k in ("company", "recruiter") if e.get(k) and e[k] in originals[ref]["case_material"]):
                    report["row_ref_not_verified_by_anchors"] += 1
                    continue
            rid = ref
        elif otext is not None:
            rid = by_text.get(otext)
            if rid is None:
                report["original_text_not_found"] += 1
                continue
        else:
            report["no_identifier"] += 1
            continue
        claims.setdefault(rid, []).append(new)
        records[rid] = d
    out = []
    for rid, texts in claims.items():
        if len(set(texts)) > 1:
            report["ambiguous_multiple_enhancements_for_one_original"] += len(texts)
            continue
        out.append((originals[rid], texts[0], records[rid]))
    return out


NEAR_IDENTICAL = 0.95  # word-level similarity at or above this is not counted as an enhancement


def _evaluate(orig: dict[str, Any], field: Any, persona: Any) -> tuple[str, str | None, dict[str, str], float]:
    """Extract case text from one Adaption field and run every equivalence check. Returns (reason, text, quotes, sim)."""
    from .adaption_extract import extract_case

    if not isinstance(field, str) or not field.strip():
        return "empty_field", None, {}, 0.0
    text, why, _ = extract_case(field)
    if text is None:
        return why, None, {}, 0.0
    if ID_LEAK.search(text):
        return "metadata_or_label_injected_into_text", None, {}, 0.0
    sim = similarity(orig["case_material"], text)
    if text == orig["case_material"] or sim >= NEAR_IDENTICAL:
        return "near_identical", None, {}, sim
    problems, quotes = check_enhanced(orig, text)
    problems += phase3b_checks(orig, text, quotes, persona if isinstance(persona, str) else None)
    if problems:
        return problems[0], None, {}, sim
    return "ok", text, quotes, sim


def ingest(download: Path, full_path: Path = OUT_DATA / "dataset_v2_full.jsonl", out_dir: Path = OUT_DATA,
           report_dir: Path = OUT_REP) -> dict[str, Any]:
    """Validate every enhanced row; write the accepted ones. Original rows are never modified here."""
    originals = {r["example_id"]: r for r in (json.loads(x) for x in full_path.read_text(encoding="utf-8").splitlines() if x.strip())}
    cf_targets = {r.get("cf_of") for r in originals.values() if r.get("cf_of")}
    paired_families = {r["family_id"] for r in originals.values() if r["variant"] == "cf" or r.get("cf_of") or r["example_id"] in cf_targets}
    dl, fmt = load_download(download)
    cols = detect_columns(dl)
    report: Counter[str] = Counter()
    if cols["enhanced"] is None:
        raise SystemExit(f"No enhanced-text column found. Columns: {sorted(set().union(*(r.keys() for r in dl)))[:30]}")
    out_rows: list[dict[str, Any]] = []
    field_reasons: dict[str, Counter[str]] = {}
    outcomes: Counter[str] = Counter()
    per_row: list[dict[str, Any]] = []
    for orig, _new, rec in match_rows(dl, cols, originals, report):
        if orig["family_id"] in paired_families:
            report["counterfactual_pair_row_not_eligible"] += 1  # pairs keep their controlled wording
            continue
        fields = [cols["enhanced"]] + [f for f in ("enhanced_completion",) if f in rec and f != cols["enhanced"]]
        chosen: tuple[str, str, dict[str, str], float] | None = None
        reasons: dict[str, str] = {}
        for f in fields:  # completions are read only as candidate TEXT; never as labels
            why, text, quotes, sim = _evaluate(orig, rec.get(f), rec.get("persona_injection"))
            reasons[f] = why
            field_reasons.setdefault(f, Counter())[why.split(":")[0] + (":" + why.split(":")[1] if why.count(":") else "")] += 1
            if why == "ok" and text is not None:
                chosen = (f, text, quotes, sim)
                break
        if chosen is None:
            outcome = "near_identical_kept_original" if any(r == "near_identical" for r in reasons.values()) else "rejected_kept_original"
            outcomes[outcome] += 1
            per_row.append({"row_ref": orig["example_id"], "outcome": outcome, "reasons": reasons})
            continue
        field_used, text_used, quotes_used, sim = chosen
        row = rebuild_row(orig, text_used, quotes_used)
        row["provenance"].update({"adaption_field": field_used, "word_similarity_to_original": round(sim, 3),
                                  "adaption_export_sha256": hashlib.sha256(download.read_bytes()).hexdigest()})
        out_rows.append(row)
        outcomes[f"accepted_from_{field_used}"] += 1
        per_row.append({"row_ref": orig["example_id"], "outcome": f"accepted_from_{field_used}", "similarity": round(sim, 3), "reasons": reasons})
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "enhancement_rows.json").write_text(json.dumps(per_row, indent=1), encoding="utf-8")
    dest = out_dir / "adaption_enhanced_candidates.jsonl"
    with open(dest, "w", encoding="utf-8") as fh:
        for r in out_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = {"download": str(download), "download_sha256": hashlib.sha256(download.read_bytes()).hexdigest(), "format": fmt,
               "download_rows": len(dl), "columns_used": cols, "accepted_before_full_audit": len(out_rows),
               "row_outcomes": dict(outcomes), "field_reasons": {k: dict(v.most_common()) for k, v in field_reasons.items()},
               "rejections": dict(report.most_common())}
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "enhancement_ingest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "prepare":
        print(json.dumps(prepare(), indent=2))
    elif len(sys.argv) >= 3 and sys.argv[1] == "ingest":
        print(json.dumps(ingest(Path(sys.argv[2])), indent=2))
    else:
        print(__doc__)
