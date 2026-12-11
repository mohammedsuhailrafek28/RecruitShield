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

Gold risk can be a set of acceptable categories. A prediction is correct if it is in the set. For confusion
matrices and per-class precision/recall, a correct prediction counts as its own class, and an incorrect one is
charged to the first listed gold class. The benchmark files are hash-checked and read-only.
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any

from recruitshield.adaption import contract
from recruitshield.adaption.inference import parse_model_output
from recruitshield.assessment.model_fusion import grounded_spans, mechanism_bearing
from recruitshield.assessment.pipeline import run_investigation
from recruitshield.core.schemas import InvestigationRequest, ModelAdvice

from ..bench.evaluate import BENCH, load_frozen, score_case, summarize

REPO = Path(__file__).resolve().parents[3]
RAW = REPO / "reports" / "model_eval" / "raw"
OUT = REPO / "reports" / "model_eval" / "phase4"
CLASSES = ["high_risk_indicators", "review_required", "no_major_indicators_observed", "insufficient_evidence"]
TO_GOLD = {"high_risk_indicator": "high_risk_indicators", "review_required": "review_required",
           "no_major_indicators": "no_major_indicators_observed", "unresolved": "insufficient_evidence"}
FLAG = {"high_risk_indicators", "review_required"}
POSITIVE_STATUS = {"supported", "verified", "genuine", "confirmed", "weakly_supported"}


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
    return {"accuracy": round(correct / len(cases), 4), "correct": correct, "n": len(cases),
            "macro_f1": round(sum(v["f1"] for v in per.values()) / len(CLASSES), 4), "per_class": per, "confusion": cm}


def binary(cases: list[dict[str, Any]], flagged: dict[str, bool]) -> dict[str, Any]:
    pos = [c for c in cases if gold_pos(c)]
    hn = [c for c in cases if c["category"] == "hard_negative"]
    uns = [c for c in cases if c["category"] == "unseen_mechanism"]
    neg = [c for c in cases if set(c["gold"]["risk"]) <= {"no_major_indicators_observed", "insufficient_evidence"}]

    def r(n: int, d: int) -> dict[str, Any]:
        return {"n": n, "of": d, "rate": round(n / d, 4) if d else None}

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
    rep = {"raw_dir": str(RAW.relative_to(REPO)) if RAW.is_relative_to(REPO) else str(RAW),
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

    row("Risk accuracy", lambda s: f"{s['classification']['accuracy']:.3f}")
    row("Macro F1 (4 classes)", lambda s: f"{s['classification']['macro_f1']:.3f}")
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
