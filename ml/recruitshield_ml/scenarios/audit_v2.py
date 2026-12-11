"""Dataset V2 audit: the Phase 2C audit (real_export.process) run unchanged on every proposed row, plus extended checks.

    python -m recruitshield_ml.scenarios.audit_v2 [--in data/scenarios/v2/generated_full.jsonl] [--extra legacy.jsonl ...]

Writes data/scenarios/v2/{audit_rows.jsonl, dataset_v2_train.jsonl, dataset_v2_full.jsonl} and
reports/adaption/phase2d/{audit_v2.json, counterfactual_integrity.json, distribution.json, gates.json}.
Rejection rules are fixed in code; they are not relaxed to reach a target size.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from recruitshield_ml.adaption_data.real_export import process as phase2c_process

from .generate import ROOT, contract, sentence_diff
from .policy import assess
from .schema import CONTEXT_VALUES, Context, Entities, HiddenTruth, Observable, Scenario, validate

BENCH_FILES = [ROOT / "benchmark" / "recruit_bench_v1" / "cases.jsonl", ROOT / "benchmark" / "dev_cases_v1" / "cases.jsonl"]
OUT_DATA = ROOT / "data" / "scenarios" / "v2"
OUT_REP = ROOT / "reports" / "adaption" / "phase2d"
DIMS = ("company_existence", "vacancy_existence", "recruiter_identity", "recruiter_authorization")
RISKS = ("high_risk_indicator", "review_required", "no_major_indicators", "unresolved")

# words that state or hint at the answer, the generator, or hidden truth; none may appear in a model input
LEAK = re.compile(r"\b(?:scam\w*|fraud\w*|legitimate|illegitimate|genuine|suspicious|red flags?|warning signs?|high[- ]risk|low[- ]risk|"
                  r"no major indicators?|review required|unresolved|supported|contradicted|conflicting|risk[_ ]category|label\w*|"
                  r"synthetic|fictional|scenario|counterfactual|variant|ground truth|expected|impersonat\w*|advance[- ]fee|"
                  r"credential[_ ]harvest|observability|hidden|mechanism|rsv2|policy[_ ]version|json)\b", re.I)


def _strings(obj: Any) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in _strings(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in _strings(v)]
    return []


def bench_material() -> tuple[set[str], set[tuple[str, ...]], set[str]]:
    """Sentences, 8-grams and entity names of the frozen benchmark and dev cases (read only, for exclusion checks)."""
    sents: set[str] = set()
    grams: set[tuple[str, ...]] = set()
    names: set[str] = set()
    for f in BENCH_FILES:
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            c = json.loads(line)
            req = c.get("request", {})
            for k in ("company_name", "recruiter_name", "agency_name"):
                if isinstance(req.get(k), str) and req[k].strip():
                    names.add(req[k].strip().lower())
            dom = req.get("company_domain")
            if isinstance(dom, str) and dom:
                names.add(dom.split(".")[0].lower())
            for s in _strings(req) + _strings(c.get("evidence", [])):
                for sent in re.split(r"(?<=[.!?])\s+|\n+", s):
                    t = _norm(sent)
                    if len(t.split()) >= 6:
                        sents.add(t)
                toks = _norm(s).split()
                grams.update(tuple(toks[i:i + 8]) for i in range(len(toks) - 7))
    return sents, grams, names


def _norm(s: str) -> str:
    return re.sub(r"[^\w₹$€£]+", " ", s.lower()).strip()


def masked(row: dict[str, Any]) -> str:
    """Entity-masked text: what remains is the template wording."""
    t = row["case_material"]
    e = row["entities"]
    for k in ("company", "lookalike_domain", "domain", "recruiter", "agency", "role", "city", "country", "amount", "salary_text", "board"):
        v = e.get(k)
        if v:
            t = t.replace(v, f"<{k}>")
    return re.sub(r"\b\d[\d,]*\b", "<n>", t)


def shingles(text: str, k: int = 5) -> set[int]:
    toks = _norm(text).split()
    return {hash(tuple(toks[i:i + k])) for i in range(max(1, len(toks) - k + 1))}


def scenario_of(row: dict[str, Any]) -> Scenario:
    return Scenario(family_id=row["family_id"], variant=row["variant"], hidden=HiddenTruth(**row["hidden_truth"]),
                    observable=Observable(**row["observable"]), context=Context(**row["context"]), entities=Entities(**row["entities"]),
                    seed=0, cf_of=row.get("cf_of"), cf_changed=tuple(row.get("cf_changed") or ()))


def cramers_v_null(xs: list[str], ys: list[str], n_perm: int = 200, seed: int = 0) -> dict[str, float]:
    """Observed V against a label-permutation null, so small values can be read against chance."""
    rng = np.random.default_rng(seed)
    obs = cramers_v(xs, ys)
    null = [cramers_v(xs, list(rng.permutation(ys))) for _ in range(n_perm)]
    return {"v": round(obs, 3), "null_p95": round(float(np.percentile(null, 95)), 3), "p_value": round(float(np.mean([n >= obs for n in null])), 3)}


def cramers_v(xs: list[str], ys: list[str]) -> float:
    xi = {v: i for i, v in enumerate(sorted(set(xs)))}
    yi = {v: i for i, v in enumerate(sorted(set(ys)))}
    if len(xi) < 2 or len(yi) < 2:
        return 0.0
    m = np.zeros((len(xi), len(yi)))
    for a, b in zip(xs, ys, strict=True):
        m[xi[a], yi[b]] += 1
    n = m.sum()
    exp = m.sum(1, keepdims=True) @ m.sum(0, keepdims=True) / n
    chi2 = float(((m - exp) ** 2 / np.where(exp == 0, 1, exp)).sum())
    return math.sqrt(chi2 / (n * (min(m.shape) - 1)))


def shortcut_probe(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Can the label be predicted from text that the policy says is irrelevant? Grouped CV by family."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import f1_score
    from sklearn.model_selection import GroupKFold

    decisive_slots = {"company", "vacancy", "recruiter_identity", "authorization", "company_policy", "financial", "credential"}
    irrelevant = []
    for r in rows:
        txt = r["case_material"]
        for slot, sent in r["slot_sentences"].items():
            if slot in decisive_slots:
                txt = txt.replace(sent, " ")
        irrelevant.append(masked({**r, "case_material": txt}))
    y = np.array([r["labels"]["risk_category"] for r in rows])
    groups = np.array([r["family_id"] for r in rows])
    out: dict[str, Any] = {"majority_macro_f1": round(float(f1_score(y, np.full_like(y, Counter(y).most_common(1)[0][0]), average="macro")), 3)}
    rng = np.random.default_rng(0)
    y_perm = rng.permutation(y)
    for name, texts, yy in (("irrelevant_text_only", irrelevant, y), ("PERMUTED_LABELS_irrelevant_text (chance reference)", irrelevant, y_perm),
                        ("length_and_format_only", [f"len{len(r['case_material']) // 150} fmt_{r['context']['format']} "
                                                    f"n{r['case_material'].count(chr(10))}" for r in rows], y)):
        pred = np.empty_like(yy)
        for tr, te in GroupKFold(n_splits=5).split(texts, yy, groups):
            vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, token_pattern=r"(?u)\b\w+\b")
            clf = LogisticRegression(max_iter=2000, class_weight="balanced")
            clf.fit(vec.fit_transform([texts[i] for i in tr]), yy[tr])
            pred[te] = clf.predict(vec.transform([texts[i] for i in te]))
        out[f"{name}_macro_f1"] = round(float(f1_score(yy, pred, average="macro")), 3)
    return out


def correlated_tokens(rows: list[dict[str, Any]], min_count: int = 40, purity: float = 0.9) -> list[dict[str, Any]]:
    """Tokens (masked text) whose rows fall almost entirely into one class. Decisive evidence words are expected here;
    anything else is a candidate shortcut and is listed for review."""
    df: dict[str, Counter[str]] = defaultdict(Counter)
    for r in rows:
        for tok in set(_norm(masked(r)).split()):
            df[tok][r["labels"]["risk_category"]] += 1
    out = []
    for tok, c in df.items():
        n = sum(c.values())
        if n >= min_count:
            cls, k = c.most_common(1)[0]
            if k / n >= purity:
                out.append({"token": tok, "rows": n, "class": cls, "purity": round(k / n, 3)})
    return sorted(out, key=lambda d: -d["rows"])


def run(rows: list[dict[str, Any]], prefix: str = "dataset_v2", report: str = "audit_v2") -> dict[str, Any]:
    OUT_DATA.mkdir(parents=True, exist_ok=True)
    OUT_REP.mkdir(parents=True, exist_ok=True)
    reasons: dict[str, list[str]] = {r["example_id"]: [] for r in rows}

    # ---- 1. the unchanged Phase 2C audit on every row -------------------------------------------------------
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "v2_as_export.jsonl"
        with open(src, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps({"enhanced_prompt": r["case_material"], "enhanced_completion": r["response"]}, ensure_ascii=False) + "\n")
        rep = phase2c_process(src, Path(td) / "out")
        acc = {json.loads(x)["source_row"]: json.loads(x) for x in (Path(td) / "out" / "lineage.jsonl").read_text(encoding="utf-8").splitlines() if x}
        canon = [json.loads(x) for x in (Path(td) / "out" / "canonical_train.jsonl").read_text(encoding="utf-8").splitlines() if x]
        rej = [json.loads(x) for x in (Path(td) / "out" / "rejected.jsonl").read_text(encoding="utf-8").splitlines() if x]
    canon_by_id = {c["example_id"]: c for c in canon}
    canon_by_row = {i: canon_by_id[lin["example_id"]] for i, lin in acc.items()}
    for x in rej:
        rid = rows[x["source_row"]]["example_id"]
        reasons[rid].append("phase2c:" + x.get("all_reasons", [x["reason"]])[0])
    for i, r in enumerate(rows):
        if i not in acc:
            if not any(z.startswith("phase2c") for z in reasons[r["example_id"]]):
                reasons[r["example_id"]].append("phase2c:no_example")
            continue
        lin = acc[i]
        if lin["removed_from_input"]:
            reasons[r["example_id"]].append("phase2c:cleaner_removed_text:" + lin["removed_from_input"][0][:60])
        p2 = json.loads(canon_by_row[i]["response"])
        if any(p2[d] != r["labels"][d] for d in DIMS) or p2["risk_category"] != r["labels"]["risk_category"]:
            reasons[r["example_id"]].append("phase2c:independent_label_mapping_disagrees")

    # ---- 2. extended row checks ----------------------------------------------------------------------------
    b_sents, b_grams, b_names = bench_material()
    for r in rows:
        rid, text, out = r["example_id"], r["case_material"], json.loads(r["response"])
        rs = reasons[rid]
        if contract.validate_output(out):
            rs.append("schema:contract_violation")
        s = scenario_of(r)
        if validate(s):
            rs.append("schema:scenario_invalid")
        a = assess(s.observable)  # recompute labels from observable slots only
        if (a.risk_category, a.company_existence, a.vacancy_existence, a.recruiter_identity, a.recruiter_authorization) != \
                (out["risk_category"], *[out[d] for d in DIMS]):
            rs.append("labels:inconsistent_with_policy")
        if any(sp not in text for sp in out["supporting_spans"]):
            rs.append("grounding:span_not_in_input")
        for slot in a.decisive_slots:  # fabricated verification: every decisive status must have its evidence sentence in the input
            sent = r["slot_sentences"].get(slot)
            if not sent or sent not in text or sent not in out["supporting_spans"]:
                rs.append(f"evidence:decisive_{slot}_not_quoted")
        if a.risk_category == "high_risk_indicator" and not any(r["slot_sentences"].get(k) in out["supporting_spans"] for k in ("financial", "credential")):
            rs.append("evidence:high_risk_without_request_quote")
        m = LEAK.search(text)
        if m:
            rs.append(f"leakage:{m.group(0).lower()}")
        if re.search(r"\{|\}|\[|\]", text):
            rs.append("leakage:structured_markup")
        for sent in re.split(r"(?<=[.!?])\s+|\n+", text):
            if _norm(sent) in b_sents:
                rs.append("benchmark:sentence_overlap")
                break
        toks = _norm(text).split()
        if any(tuple(toks[i:i + 8]) in b_grams for i in range(len(toks) - 7)):
            rs.append("benchmark:8gram_overlap")
        ent = r["entities"]
        if ent["company"].split()[0].lower() in b_names or ent["recruiter"].lower() in b_names or ent["domain"].split(".")[0] in b_names:
            rs.append("benchmark:entity_name_overlap")

    # ---- 3. near-duplicate templates across families (entity-masked) -----------------------------------------
    sh = [shingles(masked(r)) for r in rows]
    fam = [r["family_id"] for r in rows]
    best = np.zeros(len(rows))
    dup_pairs = 0
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            if fam[i] == fam[j]:
                continue
            inter = len(sh[i] & sh[j])
            if not inter:
                continue
            jac = inter / len(sh[i] | sh[j])
            best[i], best[j] = max(best[i], jac), max(best[j], jac)
            if jac >= 0.8:
                dup_pairs += 1
                rid = rows[j]["example_id"]  # keep the first, reject the later one
                if "template:near_duplicate_of_other_family" not in reasons[rid]:
                    reasons[rid].append("template:near_duplicate_of_other_family")

    # ---- 4. counterfactual integrity -----------------------------------------------------------------------
    by_id = {r["example_id"]: r for r in rows}
    cf_report = []
    for r in rows:
        if r["variant"] != "cf":
            continue
        b = by_id.get(r["cf_of"])
        item: dict[str, Any] = {"family_id": r["family_id"], "changed": r["cf_changed"], "problems": []}
        if b is None:
            item["problems"].append("base_missing")
        else:
            diff = [k for k in r["observable"] if r["observable"][k] != b["observable"][k]] + \
                   [f"context.{k}" for k in r["context"] if r["context"][k] != b["context"][k]]
            item["variables_changed"] = diff
            if len(diff) != 1:
                item["problems"].append(f"changed_{len(diff)}_variables")
            if r["entities"] != b["entities"] or r["hidden_truth"] != b["hidden_truth"]:
                item["problems"].append("unrelated_facts_changed")
            removed, added = sentence_diff(b["case_material"], r["case_material"])
            item["sentences_removed"], item["sentences_added"] = len(removed), len(added)
            if len(removed) > 1 or len(added) > 1 or not (removed or added):
                item["problems"].append("text_change_not_single_sentence")
            la, lb = b["labels"], r["labels"]
            item["label_change"] = {k: [la[k], lb[k]] for k in la if la[k] != lb[k]}
            item["assessment_changed"] = bool(item["label_change"])
            changed_var = diff[0] if diff else ""
            relevant = not changed_var.startswith("context.") and changed_var not in ("communication", "sources")
            if not relevant and item["assessment_changed"]:
                item["problems"].append("irrelevant_variable_changed_assessment")
            for slot, sent in b["slot_sentences"].items():  # preserved facts keep identical wording
                if slot != changed_var.replace("context.", "") and slot in r["slot_sentences"] and r["slot_sentences"][slot] != sent:
                    item["problems"].append(f"unchanged_slot_{slot}_reworded")
            if reasons[b["example_id"]] or reasons[r["example_id"]]:
                item["problems"].append("a_member_failed_row_checks")
        cf_report.append(item)
        if item["problems"]:
            for rid in (r["example_id"], r["cf_of"]):
                if rid in reasons and "counterfactual:pair_invalid" not in reasons[rid]:
                    reasons[rid].append("counterfactual:pair_invalid")

    # ---- 5. distribution, shortcuts, retained set -----------------------------------------------------------
    kept = [r for r in rows if not reasons[r["example_id"]]]
    rejected = [r for r in rows if reasons[r["example_id"]]]
    labels = [r["labels"]["risk_category"] for r in kept]
    # one row per family: pair members share context, which would otherwise inflate significance
    one = list({r["family_id"]: r for r in kept}.values())
    lab1 = [r["labels"]["risk_category"] for r in one]
    indep = {k: cramers_v_null([r["context"][k] for r in one], lab1) for k in CONTEXT_VALUES if k != "n_details"} | \
        {k: cramers_v_null([r["observable"][k] for r in one], lab1) for k in ("communication", "sources")} | \
        {"country": cramers_v_null([r["entities"]["country"] for r in one], lab1),
         "n_neutral_details": cramers_v_null([str(r["context"]["n_details"]) for r in one], lab1),
         "hidden_truth.fraudulent (expected to associate)": cramers_v_null([str(r["hidden_truth"]["fraudulent"]) for r in one], lab1),
         "_note": f"computed on one row per family (n={len(one)}); with 12 tests, at least one p<0.05 is expected by chance "
                  "about 46% of the time (1 - 0.95**12); Bonferroni threshold 0.0042"}
    valid_pairs = [c for c in cf_report if not c["problems"]]
    dist = {
        "retained": len(kept), "rejected": len(rejected), "proposed": len(rows),
        "risk_distribution": dict(Counter(labels)),
        "risk_share": {k: round(v / max(1, len(kept)), 3) for k, v in Counter(labels).items()},
        "dimension_distribution": {d: dict(Counter(r["labels"][d] for r in kept)) for d in DIMS},
        "rules": dict(Counter(r["rule"] for r in kept)),
        "formats": dict(Counter(r["context"]["format"] for r in kept)), "stages": dict(Counter(r["context"]["stage"] for r in kept)),
        "countries": dict(Counter(r["entities"]["country"] for r in kept)),
        "distinct_role_titles": len({r["entities"]["role"] for r in kept}),
        "families": len({r["family_id"] for r in kept}),
        "max_rows_per_family": max(Counter(r["family_id"] for r in kept).values()) if kept else 0,
        "hard_negatives_no_major_or_unresolved_with_lawful_request": sum(
            1 for r in kept if r["labels"]["risk_category"] in ("no_major_indicators", "unresolved")
            and (r["observable"]["financial"] in ("employer_paid_check", "optional_service_separate")
                 or r["observable"]["credential"] in ("payroll_via_official_portal", "id_check_via_official_portal"))),
        "hidden_fraud_not_labelled_high_risk": sum(1 for r in kept if r["hidden_truth"]["fraudulent"] and r["labels"]["risk_category"] != "high_risk_indicator"),
        "hidden_legit_not_labelled_no_major": sum(1 for r in kept if not r["hidden_truth"]["fraudulent"] and r["labels"]["risk_category"] != "no_major_indicators"),
        "irrelevant_variable_association_cramers_v": indep,
        "template_similarity_masked_jaccard": {"median_best_match": round(float(np.median(best)), 3), "p95_best_match": round(float(np.percentile(best, 95)), 3),
                                               "max": round(float(np.max(best)), 3), "pairs_ge_0_8": dup_pairs},
        "distinct_masked_sentences": len({s for r in kept for s in re.split(r"(?<=[.!?])\s+|\n+", masked(r)) if s.strip()}),
    }
    dist["shortcut_probe"] = shortcut_probe(kept) if len(kept) > 50 else {}
    dist["label_correlated_tokens"] = correlated_tokens(kept)
    reason_counts = Counter(z.split(":")[0] + ":" + z.split(":")[1] for v in reasons.values() for z in v)
    cf_summary = {
        "pairs_proposed": len(cf_report), "pairs_valid": len(valid_pairs),
        "valid_assessment_changed": sum(c["assessment_changed"] for c in valid_pairs),
        "valid_assessment_preserved": sum(not c["assessment_changed"] for c in valid_pairs),
        "changed_variable_distribution": dict(Counter((c.get("variables_changed") or ["?"])[0] for c in valid_pairs)),
        "problems": dict(Counter(p.split(":")[0] for c in cf_report for p in c["problems"])),
    }
    share = {k: v / max(1, len(kept)) for k, v in Counter(labels).items()}
    gates = {
        "G01_at_least_1000_usable": {"value": len(kept), "pass": len(kept) >= 1000, "target": 1600},
        "G02_each_class_at_least_15pct": {"value": dist["risk_share"], "pass": all(share.get(k, 0) >= 0.15 for k in RISKS)},
        "G03_canonical_schema": {"pass": all(not contract.validate_output(json.loads(r["response"])) for r in kept)},
        "G04_no_detected_leakage": {"pass": not any(z.startswith("leakage") for r in kept for z in reasons[r["example_id"]])},
        "G05_quotes_grounded": {"pass": all(sp in r["case_material"] for r in kept for sp in json.loads(r["response"])["supporting_spans"])},
        "G06_valid_counterfactual_pairs": {"value": len(valid_pairs), "pass": len(valid_pairs) >= 200},
        "G07_no_benchmark_overlap": {"pass": not any(z.startswith("benchmark") for r in kept for z in reasons[r["example_id"]])},
    }
    with open(OUT_DATA / f"{prefix}_audit_rows.jsonl" if prefix != "dataset_v2" else OUT_DATA / "audit_rows.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({"example_id": r["example_id"], "reasons": reasons[r["example_id"]]}) + "\n")
    with open(OUT_DATA / f"{prefix}_full.jsonl", "w", encoding="utf-8") as f:
        for r in kept:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(OUT_DATA / f"{prefix}_train.jsonl", "w", encoding="utf-8") as f:  # the file to upload: model input and target only
        for r in kept:
            f.write(json.dumps({"instruction": r["instruction"], "response": r["response"]}, ensure_ascii=False) + "\n")
    summary = {"phase2c_audit_on_v2": {k: rep["canonical"][k] for k in ("examples", "rows_with_no_example")},
               "rejection_reasons": dict(reason_counts.most_common()), "distribution": dist, "counterfactuals": cf_summary, "gates": gates,
               "outputs_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                                  (OUT_DATA / f"{prefix}_train.jsonl", OUT_DATA / f"{prefix}_full.jsonl")}}
    (OUT_REP / f"{report}.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT_REP / ("counterfactual_integrity.json" if report == "audit_v2" else f"{report}_counterfactual_integrity.json")).write_text(json.dumps({"summary": cf_summary, "pairs": cf_report}, indent=1), encoding="utf-8")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default=str(OUT_DATA / "generated_full.jsonl"))
    ap.add_argument("--extra", nargs="*", default=[])
    a = ap.parse_args()
    rows = [json.loads(x) for p in [a.inp, *a.extra] for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()]
    s = run(rows)
    print(json.dumps({k: s[k] for k in ("phase2c_audit_on_v2", "rejection_reasons", "counterfactuals", "gates")}, indent=1))
    print(json.dumps({k: v for k, v in s["distribution"].items() if k != "label_correlated_tokens"}, indent=1))


if __name__ == "__main__":
    main()
