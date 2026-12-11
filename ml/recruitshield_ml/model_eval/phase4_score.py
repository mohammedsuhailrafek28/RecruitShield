"""Phase 4 scoring on the frozen RECRUIT-BENCH v1. No model is loaded here.

Inputs are the raw generations recorded by scripts/phase4_gpu_run.py (reports/model_eval/raw/synthetic_{trained,base}.jsonl).

    python -m recruitshield_ml.model_eval.phase4_score

Systems (same 132 frozen cases, same prompts for both LLM systems):
  1. rules_only        the evidence engine with no model
  2. emscad_baseline   EMSCAD TF-IDF + calibrated linear SVM on job text + recruiter message. It is a binary detector
                       ("fraud_like"), so only binary metrics are reported for it, never 4-class accuracy.
  3. base_gemma        unadapted google/gemma-3-4b-pt, model output alone
  4. trained_gemma     Adaption-trained LoRA, model output alone
  5. hybrid_trained    full RecruitShield: rules + trained model under the guarded fusion policy (E1-E6)
     (hybrid_base is also reported, as a control for what the fusion policy does with an untrained model)

Counting rules (fixed before any Phase 4B result):
  * Model-alone systems: an invalid, unparseable, empty or unresolved-label output is a prediction like any other. Unparseable
    or empty output is the "invalid" column and is always WRONG. It stays in every denominator; nothing is excluded.
  * Hybrid systems: an invalid model output is ignored by the fusion policy, so the hybrid verdict is the rules verdict. That
    is the deployed behaviour and is scored as such.
  * "unresolved" from a model maps to insufficient_evidence (an abstention); it is correct only where gold allows abstention.
  * 95% intervals are Wilson score intervals; paired comparisons use the exact two-sided McNemar test on per-case correctness.

Gold risk can be a set of acceptable categories. A prediction is correct if it is in the set. For confusion
matrices and per-class precision/recall, a correct prediction counts as its own class, and an incorrect one is
charged to the first listed gold class. The benchmark files are hash-checked and read-only.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from typing import Any

try:  # the backend package may not be pip-installed (Phase 4B Windows run); fall back to the repository checkout
    import recruitshield  # noqa: F401
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend"))

from recruitshield.adaption import contract  # noqa: E402
from recruitshield.adaption.inference import parse_model_output  # noqa: E402
from recruitshield.assessment.model_fusion import grounded_spans, mechanism_bearing  # noqa: E402
from recruitshield.assessment.pipeline import run_investigation  # noqa: E402
from recruitshield.core.schemas import InvestigationRequest, ModelAdvice  # noqa: E402

from ..bench.evaluate import BENCH, load_frozen, score_case, summarize  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
RAW = REPO / "reports" / "model_eval" / "raw"
OUT = REPO / "reports" / "model_eval" / "phase4"
CLASSES = ["high_risk_indicators", "review_required", "no_major_indicators_observed", "insufficient_evidence"]
TO_GOLD = {"high_risk_indicator": "high_risk_indicators", "review_required": "review_required",
           "no_major_indicators": "no_major_indicators_observed", "unresolved": "insufficient_evidence"}
FLAG = {"high_risk_indicators", "review_required"}
POSITIVE_STATUS = {"supported", "verified", "genuine", "confirmed", "weakly_supported"}


_ADVICE: dict[str, dict[str, ModelAdvice]] = {}
_FUSED: dict[str, dict[str, str | None]] = {}


def _write_cases_csv(sub: list[dict[str, Any]], preds: dict[str, dict[str, str | None]], raws: dict[str, dict[str, dict[str, Any]]]) -> None:
    import csv

    OUT.mkdir(parents=True, exist_ok=True)
    cols = list(preds)
    with (OUT / "cases.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["case_id", "category", "gold", *cols, *[f"{k}_seconds" for k in raws if raws[k]], *[f"{k}_output_tokens" for k in raws if raws[k]]])
        for c in sub:
            w.writerow([c["case_id"], c["category"], "|".join(c["gold"]["risk"]), *[preds[k].get(c["case_id"]) or "invalid" for k in cols],
                        *[raws[k][c["case_id"]].get("seconds") for k in raws if raws[k]], *[raws[k][c["case_id"]].get("output_tokens") for k in raws if raws[k]]])


class _Fixed:
    def __init__(self, advice: ModelAdvice) -> None:
        self.source = advice.source
        self._a = advice

    def advise(self, req: InvestigationRequest, evidence_summary: str) -> ModelAdvice:
        return self._a


def load_raw(name: str) -> dict[str, dict[str, Any]]:
    p = RAW / f"synthetic_{name}.jsonl"
    if not p.exists():
        return {}
    return {r["case_id"]: r for r in (json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip())}


def gold_pos(c: dict[str, Any]) -> bool:
    return c["category"] == "unseen_mechanism" or set(c["gold"]["risk"]) == {"high_risk_indicators"} or "high_risk_indicators" in c["gold"]["risk"]


def classification(cases: list[dict[str, Any]], preds: dict[str, str | None]) -> dict[str, Any]:
    labels = CLASSES + ["invalid"]
    cm = {g: {p: 0 for p in labels} for g in CLASSES}
    correct = 0
    for c in cases:
        p = preds.get(c["case_id"])
        gold = c["gold"]["risk"]
        ok = p in gold
        correct += ok
        cm[p if ok else gold[0]][p if p in CLASSES else "invalid"] += 1
    per = {}
    for k in CLASSES:
        tp = cm[k][k]
        fp = sum(cm[g][k] for g in CLASSES if g != k)
        fn = sum(v for p, v in cm[k].items() if p != k)
        prec = tp / (tp + fp) if tp + fp else None
        rec = tp / (tp + fn) if tp + fn else None
        f1 = 2 * prec * rec / (prec + rec) if prec and rec else 0.0
        per[k] = {"precision": None if prec is None else round(prec, 4), "recall": None if rec is None else round(rec, 4), "f1": round(f1, 4), "support": tp + fn}
    sup = sum(v["support"] for v in per.values())
    by_cat: dict[str, list[int]] = {}
    for c in cases:
        by_cat.setdefault(c["category"], [0, 0])
        by_cat[c["category"]][0] += preds.get(c["case_id"]) in c["gold"]["risk"]
        by_cat[c["category"]][1] += 1
    return {"accuracy": round(correct / len(cases), 4), "accuracy_wilson95": wilson(correct, len(cases)), "correct": correct, "n": len(cases),
            "macro_f1": round(sum(v["f1"] for v in per.values()) / len(CLASSES), 4),
            "macro_f1_note": "mean over the 4 classes; a class with no support and no predictions contributes 0",
            "weighted_f1": round(sum(v["f1"] * v["support"] for v in per.values()) / sup, 4) if sup else None,
            "per_category_accuracy": {k: {"correct": v[0], "n": v[1], "wilson95": wilson(v[0], v[1])} for k, v in sorted(by_cat.items())},
            "invalid_predictions": sum(1 for c in cases if preds.get(c["case_id"]) not in CLASSES),
            "per_class": per, "confusion": cm}


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def mcnemar(a_correct: list[bool], b_correct: list[bool]) -> dict[str, Any]:
    """Exact two-sided McNemar test: b = A right & B wrong, c = A wrong & B right."""
    from math import comb

    b = sum(x and not y for x, y in zip(a_correct, b_correct, strict=True))
    c = sum(y and not x for x, y in zip(a_correct, b_correct, strict=True))
    n = b + c
    p = 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(0, min(b, c) + 1)) / 2**n)
    return {"a_only_correct": b, "b_only_correct": c, "discordant": n, "p_value_exact": round(p, 4)}


def binary(cases: list[dict[str, Any]], flagged: dict[str, bool]) -> dict[str, Any]:
    pos = [c for c in cases if gold_pos(c)]
    hn = [c for c in cases if c["category"] == "hard_negative"]
    uns = [c for c in cases if c["category"] == "unseen_mechanism"]
    neg = [c for c in cases if set(c["gold"]["risk"]) <= {"no_major_indicators_observed", "insufficient_evidence"}]

    def r(n: int, d: int) -> dict[str, Any]:
        return {"n": n, "of": d, "rate": round(n / d, 4) if d else None, "wilson95": wilson(n, d)}

    return {"high_risk_recall[flagged]": r(sum(flagged[c["case_id"]] for c in pos), len(pos)),
            "hard_negative_false_positive_rate": r(sum(flagged[c["case_id"]] for c in hn), len(hn)),
            "unseen_mechanism_detected": r(sum(flagged[c["case_id"]] for c in uns), len(uns)),
            "flagged_on_gold_negative_or_abstain": r(sum(flagged[c["case_id"]] for c in neg), len(neg))}


def model_quality(cases: list[dict[str, Any]], raw: dict[str, dict[str, Any]], rules: dict[str, Any], source: str) -> tuple[dict[str, Any], dict[str, ModelAdvice]]:
    advice: dict[str, ModelAdvice] = {}
    valid = parsed = spans_total = spans_ok = spans_mech = unsupported = abst_missing = 0
    lat, toks, bad_quotes = [], [], []
    for c in cases:
        r = raw[c["case_id"]]
        a = parse_model_output(r["output"], source)
        advice[c["case_id"]] = a
        obj = contract.extract_json(r["output"])
        parsed += obj is not None
        valid += not contract.validate_output(obj)
        req = c["request"]
        ok, bad = grounded_spans(a, f"{req.get('job_text') or ''}\n{req.get('recruiter_message') or ''}")
        spans_total += len(a.spans)
        spans_ok += len(ok)
        spans_mech += sum(mechanism_bearing(x) for x in ok)
        if bad:
            bad_quotes.append({"case_id": c["case_id"], "ungrounded": bad[:3]})
        inv = rules[c["case_id"]]
        for d, status in a.dims.items():  # a dimension claimed supported with no supporting evidence for it in the case
            if status.lower() in POSITIVE_STATUS and not any(e.dimension is not None and e.dimension.value == d and e.stance.value == "supports" for e in inv.evidence):
                unsupported += 1
        if c["category"] == "missing_evidence" and a.risk_label == "unresolved":
            abst_missing += 1
        lat.append(r["seconds"])
        toks.append(r["output_tokens"])
    n = len(cases)
    mis = sum(c["category"] == "missing_evidence" for c in cases)
    return ({"json_parsed": {"n": parsed, "of": n}, "contract_valid": {"n": valid, "of": n, "rate": round(valid / n, 4)},
             "evidence_quotes": {"total": spans_total, "verbatim_in_case": spans_ok, "rate": round(spans_ok / spans_total, 4) if spans_total else None,
                                 "verbatim_and_mechanism_bearing": spans_mech},
             "ungrounded_quote_examples": bad_quotes[:8],
             "unsupported_verification_claims": unsupported,
             "abstains_on_missing_evidence": {"n": abst_missing, "of": mis},
             "latency_s": {"median": round(statistics.median(lat), 2), "p90": round(sorted(lat)[int(0.9 * (n - 1))], 2), "mean": round(statistics.mean(lat), 2)},
             "output_tokens": {"median": statistics.median(toks), "max": max(toks)}}, advice)


def counterfactual(cases: list[dict[str, Any]], preds: dict[str, str | None]) -> dict[str, Any]:
    rank = {"insufficient_evidence": 0, "no_major_indicators_observed": 0, "review_required": 1, "high_risk_indicators": 2}
    pairs: dict[str, dict[str, dict[str, Any]]] = {}
    for c in cases:
        if c["category"] == "counterfactual" and c.get("pair_id"):
            pairs.setdefault(c["pair_id"], {})[c["pair_role"]] = c
    sens = sens_n = inv_ok = inv_n = 0
    for p in pairs.values():
        if "base" not in p or "variant" not in p:
            continue
        g = rank[p["variant"]["gold"]["risk"][0]] - rank[p["base"]["gold"]["risk"][0]]
        pb, pv = preds.get(p["base"]["case_id"]), preds.get(p["variant"]["case_id"])
        if pb not in rank or pv not in rank:
            m = None
        else:
            m = rank[pv] - rank[pb]
        if g != 0:
            sens_n += 1
            sens += m is not None and (m > 0) == (g > 0) and m != 0
        else:
            inv_n += 1
            inv_ok += m == 0
    return {"sensitivity[direction_matches_when_gold_changes]": {"n": sens, "of": sens_n}, "invariance[unchanged_when_gold_unchanged]": {"n": inv_ok, "of": inv_n}}


def main(argv: list[str] | None = None) -> int:
    import argparse

    global RAW, OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", default=str(RAW))
    ap.add_argument("--out-dir", default=str(OUT))
    a = ap.parse_args(argv)
    RAW, OUT = Path(a.raw_dir), Path(a.out_dir)
    cases = load_frozen()
    manifest = json.loads((BENCH / "MANIFEST.json").read_text(encoding="utf-8"))
    raws = {k: load_raw(k) for k in ("trained", "base")}
    ids = {c["case_id"] for c in cases}
    complete = {k: ids <= set(v) for k, v in raws.items()}
    if not any(raws.values()):
        raise SystemExit("No recorded generations in reports/model_eval/raw. Run scripts/phase4_gpu_run.py first.")
    scored_ids = set.intersection(*[set(v) for v in raws.values() if v]) & ids
    sub = [c for c in cases if c["case_id"] in scored_ids]

    rules = {c["case_id"]: run_investigation(InvestigationRequest.model_validate(c["request"]), use_model=False) for c in sub}
    systems: dict[str, Any] = {}
    rules_pred = {k: v.risk.category if v.risk else None for k, v in rules.items()}
    rules_final = [score_case(c, rules[c["case_id"]]) for c in sub]
    systems["rules_only"] = {"classification": classification(sub, rules_pred), "binary": binary(sub, {k: v in FLAG for k, v in rules_pred.items()}),
                             "counterfactual": counterfactual(sub, rules_pred), "full_case_checks": summarize(rules_final) if len(sub) == len(cases) else None}

    from recruitshield.ml import baseline

    bl = {c["case_id"]: baseline.predict(f"{c['request'].get('job_text') or ''}\n{c['request'].get('recruiter_message') or ''}") for c in sub}
    systems["emscad_baseline"] = {"available": all(o.available for o in bl.values()),
                                  "binary": binary(sub, {k: o.label == "fraud_like" for k, o in bl.items()}) if all(o.available for o in bl.values()) else None,
                                  "note": "Binary detector trained on EMSCAD; 4-class metrics not applicable."}

    for name, src in (("trained", "adaption_trained"), ("base", "base_unadapted")):
        if not raws[name]:
            continue
        q, advice = model_quality(sub, raws[name], rules, src)
        mp = {k: TO_GOLD.get(a.risk_label or "") for k, a in advice.items()}
        systems[f"{name}_gemma"] = {"classification": classification(sub, mp), "binary": binary(sub, {k: v in FLAG for k, v in mp.items()}),
                                    "counterfactual": counterfactual(sub, mp), "quality": q}
        fused = {c["case_id"]: run_investigation(InvestigationRequest.model_validate(c["request"]), advisor=_Fixed(advice[c["case_id"]])) for c in sub}
        fp = {k: v.risk.category if v.risk else None for k, v in fused.items()}
        _ADVICE[name], _FUSED[name] = advice, fp
        fs = [score_case(c, fused[c["case_id"]]) for c in sub]
        changes = [c for c in sub if fp[c["case_id"]] != rules_pred[c["case_id"]]]
        systems[f"hybrid_{name}"] = {
            "classification": classification(sub, fp), "binary": binary(sub, {k: v in FLAG for k, v in fp.items()}), "counterfactual": counterfactual(sub, fp),
            "full_case_checks": summarize(fs) if len(sub) == len(cases) else None,
            "model_driven_changes": {"n": len(changes),
                                     "now_correct_was_wrong": sum(fp[c["case_id"]] in c["gold"]["risk"] and rules_pred[c["case_id"]] not in c["gold"]["risk"] for c in changes),
                                     "now_wrong_was_correct": sum(fp[c["case_id"]] not in c["gold"]["risk"] and rules_pred[c["case_id"]] in c["gold"]["risk"] for c in changes),
                                     "cases": [{"case_id": c["case_id"], "category": c["category"], "rules": rules_pred[c["case_id"]], "hybrid": fp[c["case_id"]],
                                                "gold": c["gold"]["risk"]} for c in changes]}}
    preds_by_system = {"rules_only": rules_pred}
    for name in ("trained", "base"):
        if f"{name}_gemma" in systems:
            preds_by_system[f"{name}_gemma"] = {k: TO_GOLD.get(a.risk_label or "") for k, a in _ADVICE[name].items()}
            preds_by_system[f"hybrid_{name}"] = _FUSED[name]
    ok = {k: [v.get(c["case_id"]) in c["gold"]["risk"] for c in sub] for k, v in preds_by_system.items()}
    pairs = [("hybrid_trained", "rules_only"), ("trained_gemma", "base_gemma"), ("hybrid_trained", "hybrid_base")]
    paired = {f"{a}_vs_{b}": mcnemar(ok[a], ok[b]) for a, b in pairs if a in ok and b in ok}
    _write_cases_csv(sub, preds_by_system, raws)
    rep = {"counting_rules": __doc__.split("Counting rules")[1].split("Gold risk")[0].strip() if __doc__ else None,
           "paired_comparisons": paired,
           "raw_dir": str(RAW.relative_to(REPO)) if RAW.is_relative_to(REPO) else str(RAW),
           "prompt_formats": sorted({r.get("prompt_format", "evidence_lines") for v in raws.values() for r in v.values()}),
           "categories_scored": sorted({c["category"] for c in sub}), "partial": len(sub) < len(cases),
           "benchmark": manifest["version"], "benchmark_sha256": manifest["sha256"], "cases_scored": len(sub), "cases_in_benchmark": len(cases),
           "generation_complete": complete, "serialization": sorted({r.get("serialization") for v in raws.values() for r in v.values()} - {None}),
           "contract": contract.CONTRACT_VERSION, "generation": contract.GENERATION,
           "note": "Synthetic, fictional benchmark authored by the system's developer; frozen before any model was evaluated. Not comparable to EMSCAD.",
           "systems": systems}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "comparison.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "comparison.md").write_text(render_md(rep), encoding="utf-8")
    print(render_md(rep))
    return 0


def _pct(x: dict[str, Any] | None) -> str:
    if not x or x.get("of") in (0, None):
        return "n/a"
    return f"{x['n']}/{x['of']}"


def render_md(rep: dict[str, Any]) -> str:
    S = rep["systems"]
    order = [k for k in ("rules_only", "emscad_baseline", "base_gemma", "trained_gemma", "hybrid_trained", "hybrid_base") if k in S]
    lines = [f"# RECRUIT-BENCH v1 comparison ({rep['cases_scored']}/{rep['cases_in_benchmark']} frozen cases)", "",
             f"Benchmark sha256 `{rep['benchmark_sha256'][:16]}…`; contract {rep['contract']}; serialization {', '.join(rep['serialization']) or 'n/a'}; "
             f"prompt format {', '.join(rep['prompt_formats'])}; greedy decoding.",
             ("**PARTIAL and non-representative: categories " + ", ".join(rep["categories_scored"]) + " only.**") if rep["partial"] else "Complete benchmark.",
             rep["note"], "", "| Metric | " + " | ".join(order) + " |", "|---|" + "---|" * len(order)]

    def row(label: str, f: Any) -> None:
        vals = []
        for k in order:
            try:
                v = f(S[k])
            except (KeyError, TypeError):
                v = "n/a"
            vals.append(str(v))
        lines.append(f"| {label} | " + " | ".join(vals) + " |")

    row("Risk accuracy [95% CI]", lambda s: f"{s['classification']['accuracy']:.3f} {s['classification']['accuracy_wilson95']}")
    row("Macro F1 (4 classes)", lambda s: f"{s['classification']['macro_f1']:.3f}")
    row("Weighted F1", lambda s: f"{s['classification']['weighted_f1']:.3f}")
    row("Invalid model predictions", lambda s: s["classification"]["invalid_predictions"])
    row("High-risk recall (flagged)", lambda s: _pct(s["binary"]["high_risk_recall[flagged]"]))
    row("Hard-negative false positives", lambda s: _pct(s["binary"]["hard_negative_false_positive_rate"]))
    row("Unseen mechanisms detected", lambda s: _pct(s["binary"]["unseen_mechanism_detected"]))
    row("Counterfactual sensitivity", lambda s: _pct(s["counterfactual"]["sensitivity[direction_matches_when_gold_changes]"]))
    row("Counterfactual invariance", lambda s: _pct(s["counterfactual"]["invariance[unchanged_when_gold_unchanged]"]))
    row("JSON contract valid", lambda s: _pct(s["quality"]["contract_valid"]))
    row("Quotes verbatim in case", lambda s: f"{s['quality']['evidence_quotes']['verbatim_in_case']}/{s['quality']['evidence_quotes']['total']}")
    row("Unsupported verification claims", lambda s: s["quality"]["unsupported_verification_claims"])
    row("Abstains on missing evidence", lambda s: _pct(s["quality"]["abstains_on_missing_evidence"]))
    row("Median latency (s)", lambda s: s["quality"]["latency_s"]["median"])
    row("Full case checks passed", lambda s: _pct(s["full_case_checks"]["overall_case_pass"]))
    row("Model-driven verdict changes (better/worse)", lambda s: f"{s['model_driven_changes']['n']} ({s['model_driven_changes']['now_correct_was_wrong']}/{s['model_driven_changes']['now_wrong_was_correct']})")
    lines += ["", "## Paired comparisons (exact McNemar on per-case correctness)", ""]
    lines += [f"- {k}: A-only correct {v['a_only_correct']}, B-only correct {v['b_only_correct']}, p = {v['p_value_exact']}" for k, v in rep.get("paired_comparisons", {}).items()]
    lines += ["", "## Accuracy by category", ""]
    cats = sorted({c for k in order if "classification" in S[k] for c in S[k]["classification"]["per_category_accuracy"]})
    lines += ["| Category | " + " | ".join(k for k in order if "classification" in S[k]) + " |", "|---|" + "---|" * sum("classification" in S[k] for k in order)]
    for cat in cats:
        lines.append(f"| {cat} | " + " | ".join(f"{S[k]['classification']['per_category_accuracy'][cat]['correct']}/{S[k]['classification']['per_category_accuracy'][cat]['n']}"
                                                 for k in order if "classification" in S[k]) + " |")
    lines += ["", "Counting rules: invalid model outputs stay in every denominator and count as wrong; hybrid systems fall back to rules on invalid output.", ""]
    lines += ["", "## Per-class precision / recall", ""]
    for k in order:
        if "classification" not in S[k]:
            continue
        pc = S[k]["classification"]["per_class"]
        lines.append(f"**{k}**: " + "; ".join(f"{c}: P {v['precision']} R {v['recall']} (n={v['support']})" for c, v in pc.items()))
    lines += ["", "## Confusion matrices (rows gold, columns predicted)", ""]
    for k in order:
        if "classification" not in S[k]:
            continue
        cm = S[k]["classification"]["confusion"]
        cols = list(next(iter(cm.values())).keys())
        lines += [f"**{k}**", "", "| gold \\ pred | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
        lines += [f"| {g} | " + " | ".join(str(cm[g][p]) for p in cols) + " |" for g in cm]
        lines.append("")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
