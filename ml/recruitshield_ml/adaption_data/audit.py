"""Full audit of the Adaption `recruitment_fraud_assessment` export and creation of a
separate validated training artifact. The original file is never modified (its
SHA-256 is recorded before and after).

    python -m recruitshield_ml.adaption_data.audit <export.jsonl|csv|json> [--out data/adaption/validated]

Checks: instruction-response schema, label validity and distributions, scenario
distribution, counterfactual pair completeness, evidence-span accuracy, label
consistency against deterministic content signals, exact and near-duplicate
rows (within vs across scenarios), synthetic provenance, language (incl.
Croatian detection), unsupported fraud/legitimacy conclusions, real-entity
mentions, four identity-dimension labels, and contamination against the frozen
RECRUIT-BENCH v1 cases.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from ..dedup import near_duplicate_pairs
from .leakage import pair_flags, row_flags
from .validate import DIM_ALIASES, OUT_DIR, REAL_ENTITY_WATCHLIST, RISK_LABELS, SFT_MIN_ROWS, group_split, load_rows, normalize_row

REPO = Path(__file__).resolve().parents[3]
BENCH = REPO / "benchmark" / "recruit_bench_v1" / "cases.jsonl"

HR_STOP = {"je", "i", "u", "na", "se", "za", "da", "su", "od", "koji", "koja", "što", "nije", "ili", "kao", "ali", "posao", "posla", "tvrtka", "tvrtke",
           "kandidat", "kandidata", "plaća", "zaposlenje", "oglas", "poslodavac", "naknada", "molimo", "vaš", "vam", "vas", "smo", "ste", "biti", "ovaj",
           "ova", "uplatite", "prijava", "radno", "mjesto", "iznos", "eura", "kuna", "regruter", "potvrda"}
EN_STOP = {"the", "and", "to", "of", "a", "in", "for", "is", "you", "your", "we", "with", "on", "this", "are", "be", "will", "our", "from", "as", "please", "job", "company"}
HR_DIACRITICS = re.compile(r"[čćđšžČĆĐŠŽ]")
_TOK = re.compile(r"[^\W\d_]+", re.U)

UNSUPPORTED_FRAUD = re.compile(
    r"\b(?:is|are|was)\s+(?:definitely\s+|clearly\s+|certainly\s+)?(?:a\s+)?(?:scam|fraud(?:ulent)?|fake)\b|\bconfirmed\s+(?:scam|fraud)\b"
    r"|\b(?:company|recruiter|employer)\s+is\s+(?:fake|fraudulent|not real|a scammer)\b|\b100%\s+(?:scam|fraud)\b", re.I)
MISSING_AS_FRAUD = re.compile(r"\b(?:no|lack of|missing|absence of|could not find|not found)\b[^.]{0,80}\b(?:therefore|so|thus|hence|which means|proves?|indicat\w*)\b[^.]{0,40}\b(?:scam|fraud|fake)", re.I)
UNSUPPORTED_LEGIT = re.compile(r"\b(?:is|are)\s+(?:definitely\s+|clearly\s+|certainly\s+)?(?:legitimate|genuine|safe|verified)\b|\bno risk\b|\bguaranteed (?:safe|legitimate)\b", re.I)
POS = {"supported", "weakly_supported", "verified", "confirmed", "genuine"}
NEG = {"contradicted", "weakly_contradicted", "conflicting", "impersonated", "unauthorized", "not_authorized", "fake"}


def language_profile(text: str) -> dict[str, Any]:
    toks = [t.lower() for t in _TOK.findall(text)]
    n = max(1, len(toks))
    hr = sum(t in HR_STOP for t in toks) / n
    en = sum(t in EN_STOP for t in toks) / n
    dia = len(HR_DIACRITICS.findall(text))
    ascii_letters = sum(ch.isascii() for ch in text if ch.isalpha()) / max(1, sum(ch.isalpha() for ch in text))
    if (hr >= 0.06 and hr > en) or (dia >= 3 and hr >= 0.03):
        lang = "croatian_likely"
    elif en >= 0.08:
        lang = "english"
    elif ascii_letters < 0.8:
        lang = "non_latin_or_other"
    else:
        lang = "uncertain"
    return {"lang": lang, "hr_ratio": round(hr, 3), "en_ratio": round(en, 3), "hr_diacritics": dia}


def _signals(text: str) -> set[str]:
    try:
        from recruitshield.core.claims import detect_signals
        from recruitshield.core.schemas import SourceType
    except ImportError:  # backend not installed: consistency check degrades gracefully
        return set()
    return {s.kind for s in detect_signals(text, SourceType.USER_SUBMISSION) if s.severity == "high"}


def _scenario_family(r: dict[str, Any]) -> str:
    row_t = r["target"] or {}
    for k in ("scenario_type", "scenario_family", "category", "case_type", "pattern"):
        v = row_t.get(k) if isinstance(row_t, dict) else None
        if v:
            return f"declared:{str(v).lower()}"
    p = r["prompt"].lower()
    if re.search(r"fee|deposit|pay\b|otp|password", p):
        return "inferred:payment_or_credential_request"
    if re.search(r"gmail|yahoo|outlook|impersonat|look-?alike", p):
        return "inferred:recruiter_identity"
    if re.search(r"duplicate|syndicat|repost|copied|mirror", p):
        return "inferred:duplicated_sources"
    if re.search(r"conflict|contradict|closed|filled", p):
        return "inferred:conflicting_evidence"
    return "inferred:other"


def _groups_by_scenario(norm: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    g: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in norm:
        if r["scenario_id"]:
            g[r["scenario_id"]].append(r)
    return g


def audit(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    src_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    rows = load_rows(path)
    norm = [normalize_row(i, r) for i, r in enumerate(rows)]
    reasons: dict[int, list[str]] = defaultdict(list)
    warnings: dict[int, list[str]] = defaultdict(list)
    langs: Counter[str] = Counter()
    for r in norm:
        i = r["index"]
        if not r["prompt"]:
            reasons[i].append("missing_prompt")
        if r["target"] is None:
            reasons[i].append("response_not_structured_json")
        if r["risk"] not in RISK_LABELS:
            reasons[i].append("invalid_or_missing_risk_label")
        missing_dims = [d for d, v in r["dims"].items() if v is None]
        if missing_dims:
            reasons[i].append("missing_dimension_labels:" + ",".join(missing_dims))
        if r["spans"] and any(s.strip().lower() not in r["prompt"].lower() for s in r["spans"]):
            reasons[i].append("evidence_span_not_in_prompt")
        if not r["spans"]:
            warnings[i].append("no_evidence_spans")
        resp_text = r["response_raw"] if isinstance(r["response_raw"], str) else json.dumps(r["response_raw"] or "")
        lp, lr = language_profile(r["prompt"]), language_profile(resp_text)
        langs[lp["lang"]] += 1
        if "croatian_likely" in (lp["lang"], lr["lang"]):
            reasons[i].append("croatian_language_detected")
        elif lp["lang"] != "english":
            warnings[i].append(f"prompt_language_{lp['lang']}")
        if UNSUPPORTED_FRAUD.search(resp_text) and r["risk"] != "high_risk_indicator":
            reasons[i].append("unsupported_fraud_conclusion")
        elif UNSUPPORTED_FRAUD.search(resp_text):
            warnings[i].append("categorical_fraud_language_in_high_risk_row")
        if MISSING_AS_FRAUD.search(resp_text):
            reasons[i].append("missing_evidence_treated_as_fraud")
        if UNSUPPORTED_LEGIT.search(resp_text):
            dims_pos = [v for v in r["dims"].values() if v and str(v).lower() in POS]
            if len(dims_pos) < 4:
                reasons[i].append("unsupported_legitimacy_conclusion")
        if any(re.search(rf"\b{re.escape(w)}\b", r["prompt"].lower()) for w in REAL_ENTITY_WATCHLIST):
            reasons[i].append("possible_real_entity")
        prov = str(r["provenance"]).lower() if r["provenance"] is not None else ""
        if not prov or prov in ("false", "0", "real"):
            warnings[i].append("synthetic_provenance_not_labelled_in_row")
        high = _signals(r["prompt"])
        if high and r["risk"] in ("unresolved",):
            reasons[i].append("label_inconsistent:high_indicator_labelled_unresolved")
        elif high and r["risk"] == "review_required":
            warnings[i].append("label_soft_inconsistency:high_indicator_labelled_review")
        d = {k: (str(v).lower() if v else None) for k, v in r["dims"].items()}
        if d.get("recruiter_authorization") in POS and d.get("recruiter_identity") in NEG:
            reasons[i].append("label_inconsistent:authorized_but_recruiter_contradicted")

    # target leakage / task alignment (Phase 2B)
    leak_counter: Counter[str] = Counter()
    for r in norm:
        fl = row_flags(r["prompt"], r["spans"])
        for k in fl:
            leak_counter[k] += 1
        for k in ("L1_embedded_ground_truth", "L2_explicit_expected_category", "L3_generation_task"):
            if k in fl:
                reasons[r["index"]].append(f"target_leakage:{k}")
        if "L6_synthetic_evidence_as_retrieved" in fl:
            warnings[r["index"]].append("L6_synthetic_evidence_as_retrieved")
    pair_multi = 0
    for g in _groups_by_scenario(norm).values():
        for a in range(len(g)):
            for b in range(a + 1, len(g)):
                pf = pair_flags(g[a]["prompt"], g[b]["prompt"])
                if "L4_multiple_causal_changes" in pf:
                    pair_multi += 1
                    warnings[g[b]["index"]].append("L4_counterfactual_changes_multiple_variables")

    # duplicates
    seen: dict[str, int] = {}
    for r in norm:
        h = hashlib.sha256(re.sub(r"\s+", " ", r["prompt"].strip().lower()).encode()).hexdigest()
        if h in seen:
            reasons[r["index"]].append(f"exact_duplicate_of_row_{seen[h]}")
        else:
            seen[h] = r["index"]
    pairs = near_duplicate_pairs([r["prompt"] for r in norm], threshold=0.85, min_tokens=15)
    within = [(a, b, s) for a, b, s in pairs if norm[a]["scenario_id"] and norm[a]["scenario_id"] == norm[b]["scenario_id"]]
    across = [(a, b, s) for a, b, s in pairs if (a, b, s) not in within]
    for a, b, _ in across:
        warnings[b].append(f"near_duplicate_across_scenarios_with_row_{a}")

    # counterfactual completeness
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in norm:
        if r["scenario_id"]:
            groups[r["scenario_id"]].append(r)
    singletons = [sid for sid, g in groups.items() if len(g) == 1]
    for sid in singletons:
        warnings[groups[sid][0]["index"]].append("counterfactual_partner_missing")
    same_label_pairs = sum(1 for g in groups.values() if len(g) >= 2 and len({(x["risk"], tuple(x["dims"].values())) for x in g}) == 1)

    # contamination vs frozen benchmark
    contamination = 0
    if BENCH.exists():
        bench_texts = []
        for line in BENCH.read_text(encoding="utf-8").splitlines():
            c = json.loads(line)
            bench_texts.append(((c["request"].get("job_text") or "") + " " + (c["request"].get("recruiter_message") or "")).strip())
        combo = [r["prompt"] for r in norm] + bench_texts
        for a, b, _ in near_duplicate_pairs(combo, threshold=0.6, min_tokens=15):
            if a < len(norm) <= b:
                reasons[a].append("overlaps_recruit_bench_v1")
                contamination += 1

    accepted = [r for r in norm if not reasons[r["index"]]]
    rejected = [r for r in norm if reasons[r["index"]]]
    report = {
        "source_file": str(path), "source_sha256_before": src_hash, "rows": len(norm),
        "schema": {"prompt_keys": dict(Counter(str(r["prompt_key"]) for r in norm)), "response_keys": dict(Counter(str(r["response_key"]) for r in norm)),
                   "columns_seen": sorted({k for row in rows for k in row}), "structured_response_rate": round(sum(r["target"] is not None for r in norm) / max(1, len(norm)), 4)},
        "risk_label_distribution": dict(Counter(str(r["risk"]) for r in norm)),
        "dimension_label_distribution": {d: dict(Counter(str(r["dims"][d]) for r in norm)) for d in DIM_ALIASES},
        "scenario_distribution": dict(Counter(_scenario_family(r) for r in norm)),
        "language_distribution_prompts": dict(langs),
        "counterfactual": {"scenario_groups": len(groups), "groups_with_partner": sum(len(g) >= 2 for g in groups.values()),
                           "singleton_groups": len(singletons), "groups_with_identical_labels": same_label_pairs,
                           "rows_without_scenario_id": sum(1 for r in norm if not r["scenario_id"])},
        "duplicates": {"exact_duplicate_rows": sum(any(x.startswith("exact_duplicate") for x in reasons[r["index"]]) for r in norm),
                       "near_duplicate_pairs_within_scenario": len(within), "near_duplicate_pairs_across_scenarios": len(across)},
        "benchmark_contamination_rows": contamination,
        "target_leakage": {**dict(leak_counter), "L4_pairs_with_multiple_changes": pair_multi},
        "rejection_reasons": dict(Counter(x.split(":")[0] if x.startswith("missing_dimension") else x for r in rejected for x in reasons[r["index"]] if not x.startswith("exact_duplicate_of"))
                                  | Counter("exact_duplicate" for r in rejected for x in reasons[r["index"]] if x.startswith("exact_duplicate_of"))),
        "warnings": dict(Counter(x.split("_with_row_")[0] for i in warnings for x in warnings[i])),
        "accepted_rows": len(accepted), "rejected_rows": len(rejected),
        "accepted_meets_sft_minimum": len(accepted) >= SFT_MIN_ROWS, "sft_minimum_rows": SFT_MIN_ROWS,
        "shortfall_rows": max(0, SFT_MIN_ROWS - len(accepted)),
    }
    for r in norm:
        r["_reasons"], r["_warnings"] = reasons[r["index"]], warnings[r["index"]]
    report["source_sha256_after"] = hashlib.sha256(path.read_bytes()).hexdigest()
    report["source_unmodified"] = report["source_sha256_before"] == report["source_sha256_after"]
    return report, accepted, rejected


def _resp_text(r: dict[str, Any]) -> str:
    return r["response_raw"] if isinstance(r["response_raw"], str) else json.dumps(r["response_raw"], ensure_ascii=False)


def write_artifact(report: dict[str, Any], accepted: list[dict[str, Any]], rejected: list[dict[str, Any]], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "accepted_all.jsonl", "w", encoding="utf-8") as f:
        for r in accepted:
            f.write(json.dumps({"instruction": r["prompt"], "response": _resp_text(r), "scenario_id": r["scenario_id"], "source_row": r["index"],
                                "warnings": r["_warnings"], "provenance": "synthetic:adaption_adaptive_data:validated"}, ensure_ascii=False) + "\n")
    with open(out / "rejected.jsonl", "w", encoding="utf-8") as f:
        for r in rejected:
            f.write(json.dumps({"source_row": r["index"], "reasons": r["_reasons"], "instruction": r["prompt"][:500]}, ensure_ascii=False) + "\n")
    with open(out / "adaption_upload_all_accepted.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["instruction", "response"])
        for r in accepted:
            w.writerow([r["prompt"], _resp_text(r)])
    assign = group_split(accepted)
    for split in ("train", "validation", "test"):
        with open(out / f"{split}.jsonl", "w", encoding="utf-8") as f:
            for r in accepted:
                if assign[r["index"]] == split:
                    f.write(json.dumps({"instruction": r["prompt"], "response": _resp_text(r), "scenario_id": r["scenario_id"]}, ensure_ascii=False) + "\n")
    report["optional_group_split_counts"] = dict(Counter(assign.values()))
    rows = sorted(report.items())
    (out / "audit_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    md = ["# Adaption dataset audit", "", f"Source: `{report['source_file']}`  ", f"SHA-256: `{report['source_sha256_before']}` (unmodified: {report['source_unmodified']})", ""]
    for k, v in rows:
        if k.startswith("source"):
            continue
        md.append(f"## {k}\n\n```json\n{json.dumps(v, indent=2, ensure_ascii=False)}\n```\n")
    (out / "audit_report.md").write_text("\n".join(md), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("path", type=Path)
    ap.add_argument("--out", type=Path, default=OUT_DIR / "validated")
    a = ap.parse_args(argv)
    if a.out.resolve() == a.path.resolve().parent and a.path.name in {"accepted_all.jsonl", "rejected.jsonl"}:
        raise SystemExit("Refusing to overwrite the input file.")
    report, acc, rej = audit(a.path)
    write_artifact(report, acc, rej, a.out)
    print(json.dumps({k: report[k] for k in ("rows", "accepted_rows", "rejected_rows", "rejection_reasons", "accepted_meets_sft_minimum", "source_unmodified")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
