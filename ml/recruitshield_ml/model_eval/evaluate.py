"""Model evaluation under the shared inference contract (recruitshield.adaption.contract).

The unadapted base model and the Adaption-trained model are evaluated with the identical prompt,
decoding settings and output schema. Three suites are reported separately and never pooled:

  synthetic  : RECRUIT-BENCH v1 (frozen; hash-checked; read-only)
  dev        : benchmark/dev_cases_v1 (debugging only; not a result)
  emscad     : real-world EMSCAD grouped test split (job-ad text only)

Systems
  --runner hf --base <hf id>                     unadapted base model
  --runner hf --base <hf id> --adapter <ckpt>    Adaption-trained LoRA
  --runner recorded --predictions <jsonl>        replay saved raw outputs {"case_id", "output"}

    python -m recruitshield_ml.model_eval.evaluate --suite synthetic --system base --runner hf --base <id>
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from recruitshield.adaption import contract
from recruitshield.adaption.inference import build_prompt, parse_model_output
from recruitshield.assessment.model_fusion import grounded_spans, mechanism_bearing
from recruitshield.assessment.pipeline import _evidence_summary, run_investigation
from recruitshield.core.schemas import InvestigationRequest, ModelAdvice

from ..bench.evaluate import BENCH, load_frozen, score_case, summarize

REPO = Path(__file__).resolve().parents[3]
DEV = REPO / "benchmark" / "dev_cases_v1" / "cases.jsonl"
OUT = REPO / "reports" / "model_eval"
RANK_MODEL = {"unresolved": 0, "review_required": 1, "high_risk_indicator": 2}
RANK_GOLD = {"insufficient_evidence": 0, "no_major_indicators_observed": 0, "review_required": 1, "high_risk_indicators": 2}


class Runner(Protocol):
    name: str

    def complete(self, prompt: str) -> str: ...


class RecordedRunner:
    def __init__(self, path: Path) -> None:
        self.name = f"recorded:{path.name}"
        self._by_prompt: dict[str, str] = {}
        self._by_id: dict[str, str] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                self._by_id[r["case_id"]] = r["output"]
                if "prompt_sha256" in r:
                    self._by_prompt[r["prompt_sha256"]] = r["output"]
        self.current_id: str | None = None

    def complete(self, prompt: str) -> str:
        h = hashlib.sha256(prompt.encode()).hexdigest()
        if h in self._by_prompt:
            return self._by_prompt[h]
        if self.current_id is None or self.current_id not in self._by_id:
            raise KeyError(f"no recorded output for case {self.current_id}")
        return self._by_id[self.current_id]


class HFRunner:
    """Base model (adapter=None) or base+LoRA through the backend loader; identical contract either way."""

    def __init__(self, base: str, adapter: Path | None = None, load_in_4bit: bool = False) -> None:
        from recruitshield.adaption.inference import LocalPeftAdvisor

        self._adv = LocalPeftAdvisor(adapter, base, load_in_4bit=load_in_4bit)
        self.name = f"{'adaption_trained' if adapter else 'base_unadapted'}:{base}"

    def complete(self, prompt: str) -> str:
        return self._adv.complete(prompt)


class _CachedAdvisor:
    def __init__(self, advice: ModelAdvice) -> None:
        self.source = advice.source
        self._a = advice

    def advise(self, req: InvestigationRequest, evidence_summary: str) -> ModelAdvice:
        return self._a


def run_case(c: dict[str, Any], runner: Runner, source: str) -> dict[str, Any]:
    req = InvestigationRequest.model_validate(c["request"])
    rules_inv = run_investigation(req, use_model=False)
    prompt = build_prompt(req, _evidence_summary(rules_inv))  # identical for every system
    if isinstance(runner, RecordedRunner):
        runner.current_id = c["case_id"]
    raw = runner.complete(prompt)
    obj = contract.extract_json(raw)
    schema_errors = contract.validate_output(obj)
    advice = parse_model_output(raw, source)
    material = f"{req.job_text}\n{req.recruiter_message}"
    ok, bad = grounded_spans(advice, material)
    mech = [s for s in ok if mechanism_bearing(s)]
    fused = run_investigation(req, advisor=_CachedAdvisor(advice))
    return {"case_id": c["case_id"], "category": c["category"], "pair_id": c.get("pair_id"), "pair_role": c.get("pair_role"), "gold": c["gold"],
            "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(), "raw_output": raw[:4000],
            "valid": not schema_errors, "schema_errors": schema_errors, "model_risk": advice.risk_label,
            "spans_total": len(advice.spans), "spans_grounded": len(ok), "spans_mechanism": len(mech),
            "final": score_case(c, fused), "final_decided_by": fused.risk.decided_by if fused.risk else None}


def _rate(n: int, d: int) -> dict[str, Any]:
    return {"n": n, "of": d, "rate": round(n / d, 4) if d else None}


def model_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def gold_pos(r: dict[str, Any]) -> bool:
        return r["category"] == "unseen_mechanism" or set(r["gold"]["risk"]) == {"high_risk_indicators"}

    def gold_neg(r: dict[str, Any]) -> bool:
        return set(r["gold"]["risk"]) == {"no_major_indicators_observed"}

    pos = [r for r in rows if gold_pos(r)]
    neg = [r for r in rows if gold_neg(r)]
    out: dict[str, Any] = {"structured_output_validity": _rate(sum(r["valid"] for r in rows), len(rows))}
    for name, pred in (("high", lambda r: r["model_risk"] == "high_risk_indicator"),
                       ("high_or_review", lambda r: r["model_risk"] in ("high_risk_indicator", "review_required"))):
        tp = sum(pred(r) for r in pos)
        fp = sum(pred(r) for r in neg)
        prec = tp / (tp + fp) if tp + fp else None
        rec = tp / len(pos) if pos else None
        out[f"fraud_precision_recall[{name}]"] = {"precision": round(prec, 4) if prec is not None else None, "recall": round(rec, 4) if rec is not None else None,
                                                  "tp": tp, "fp": fp, "positives": len(pos), "negatives": len(neg)}
    uns = [r for r in rows if r["category"] == "unseen_mechanism"]
    out["unseen_mechanism_recall[high_or_review]"] = _rate(sum(r["model_risk"] in ("high_risk_indicator", "review_required") for r in uns), len(uns))
    out["unseen_mechanism_recall[high]"] = _rate(sum(r["model_risk"] == "high_risk_indicator" for r in uns), len(uns))
    hn = [r for r in rows if r["category"] == "hard_negative"]
    out["hard_negative_escalation[model]"] = _rate(sum(r["model_risk"] in ("high_risk_indicator", "review_required") for r in hn), len(hn))
    esc = [r for r in rows if r["model_risk"] in ("high_risk_indicator", "review_required")]
    out["unsupported_risk_escalation[model]"] = _rate(sum(r["spans_mechanism"] == 0 or r["category"] == "missing_evidence" for r in esc), len(esc))
    span_total = sum(r["spans_total"] for r in rows)
    out["evidence_grounding[span_level]"] = _rate(sum(r["spans_grounded"] for r in rows), span_total)
    out["evidence_grounding[case_level_all_grounded]"] = _rate(sum(r["spans_total"] > 0 and r["spans_grounded"] == r["spans_total"] for r in rows),
                                                              sum(r["spans_total"] > 0 for r in rows))
    pairs: dict[str, dict[str, dict[str, Any]]] = {}
    for r in rows:
        if r["category"] == "counterfactual" and r["pair_id"]:
            pairs.setdefault(r["pair_id"], {})[r["pair_role"]] = r
    consistent = 0
    for p in pairs.values():
        if "base" not in p or "variant" not in p:
            continue
        g = RANK_GOLD[p["variant"]["gold"]["risk"][0]] - RANK_GOLD[p["base"]["gold"]["risk"][0]]
        m = RANK_MODEL.get(p["variant"]["model_risk"] or "", -9) - RANK_MODEL.get(p["base"]["model_risk"] or "", -9)
        consistent += (g > 0 and m > 0) or (g < 0 and m < 0) or (g == 0 and m == 0)
    out["counterfactual_consistency[model_direction]"] = _rate(consistent, len(pairs))
    return out


def evaluate_cases(cases: list[dict[str, Any]], runner: Runner, source: str) -> dict[str, Any]:
    rows = [run_case(c, runner, source) for c in cases]
    final = [r["final"] for r in rows]
    return {"model_alone": model_metrics(rows),
            "rules_plus_model_final": summarize(final) if len({c["category"] for c in cases}) >= 7 else {"overall_case_pass": _rate(sum(f["passed"] for f in final), len(final))},
            "model_changed_final_category": sum(r["final_decided_by"] not in (None, "rules") for r in rows),
            "rows": rows}


def evaluate_emscad(runner: Runner, source: str, limit: int | None = None, max_chars: int = 3000) -> dict[str, Any]:
    """Real-world: grouped EMSCAD test split, job-ad text only. Sample (if any) is deterministic and keeps the base rate."""
    import pandas as pd

    from ..emscad.data import PROCESSED_DIR, combined_text, load, locate

    path = locate()
    if path is None:
        raise SystemExit("EMSCAD not registered")
    df = load(path)
    split = pd.read_csv(PROCESSED_DIR / "emscad_splits.csv", dtype={"job_id": str})
    test = df[df["job_id"].astype(str).isin(set(split[split["split"] == "test"]["job_id"]))].copy()
    if limit and limit < len(test):
        test = test.sample(n=limit, random_state=2026)
    text = combined_text(test)
    tp = fp = fn = tn = valid = 0
    for t, y in zip(text, test["fraudulent"], strict=True):
        req = InvestigationRequest(job_text=t[:max_chars])
        raw = runner.complete(build_prompt(req, ""))
        valid += not contract.validate_output(contract.extract_json(raw))
        pred = parse_model_output(raw, source).risk_label == "high_risk_indicator"
        tp += pred and y == 1
        fp += pred and y == 0
        fn += (not pred) and y == 1
        tn += (not pred) and y == 0
    n = len(test)
    return {"suite": "emscad_grouped_test", "n": n, "positives": int(test["fraudulent"].sum()), "sampled": bool(limit and limit < n),
            "fraud_precision": round(tp / (tp + fp), 4) if tp + fp else None, "fraud_recall": round(tp / (tp + fn), 4) if tp + fn else None,
            "false_positive_rate": round(fp / (fp + tn), 4) if fp + tn else None, "confusion": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
            "structured_output_validity": round(valid / n, 4) if n else None,
            "note": "Input is the job ad only (no recruiter message or evidence); predicted positive = high_risk_indicator."}


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", choices=["synthetic", "dev", "emscad"], required=True)
    ap.add_argument("--system", required=True, help="label for the report, e.g. base-qwen3.5-0.8b or trained-<run id>")
    ap.add_argument("--runner", choices=["hf", "recorded"], required=True)
    ap.add_argument("--base")
    ap.add_argument("--adapter", type=Path)
    ap.add_argument("--predictions", type=Path)
    ap.add_argument("--load-in-4bit", action="store_true")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    runner: Runner
    if a.runner == "hf":
        if not a.base:
            raise SystemExit("--base is required for --runner hf")
        runner = HFRunner(a.base, a.adapter, a.load_in_4bit)
    else:
        runner = RecordedRunner(a.predictions)
    source = "adaption_trained" if (a.adapter or "trained" in a.system) else "base_unadapted"
    out_dir = OUT / a.system
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {"system": a.system, "runner": runner.name, "contract": contract.CONTRACT_VERSION, "generation": contract.GENERATION}
    if a.suite == "emscad":
        res = {**meta, **evaluate_emscad(runner, source, a.limit)}
    else:
        loader: Callable[[], list[dict[str, Any]]] = load_frozen if a.suite == "synthetic" else (lambda: [json.loads(x) for x in DEV.read_text(encoding="utf-8").splitlines() if x.strip()])
        res = {**meta, "suite": a.suite, "benchmark_sha256": json.loads((BENCH / "MANIFEST.json").read_text())["sha256"] if a.suite == "synthetic" else None,
               **evaluate_cases(loader(), runner, source)}
    (out_dir / f"{a.suite}.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=2)[:6000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
