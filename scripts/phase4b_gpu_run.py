"""Phase 4B GPU run: latency profile, prompt-format comparison on DEVELOPMENT cases, then (optionally) frozen-benchmark subsets.

    .venv\\Scripts\\python scripts\\phase4b_gpu_run.py profile                     # ~3 min after load
    .venv\\Scripts\\python scripts\\phase4b_gpu_run.py dev                         # 27 dev cases x 2 prompt formats, trained model only
    .venv\\Scripts\\python scripts\\phase4b_gpu_run.py frozen --categories unseen_mechanism,hard_negative,missing_evidence

Rules
- Configuration choices (prompt format, prefill) are made on benchmark/dev_cases_v1 only. The frozen benchmark is never used to choose.
- Phase 4 raw outputs (reports/model_eval/raw/) are left untouched; Phase 4B writes reports/model_eval/raw_phase4b/ and records
  prompt_format / prefill / lora dtype on every record.
- One model is loaded; base outputs use the same weights with the adapter disabled. Greedy decoding throughout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ml")]
OUT = ROOT / "reports" / "model_eval" / "phase4b"
RAW = ROOT / "reports" / "model_eval" / "raw_phase4b"
GPU = ROOT / "reports" / "gpu"
ADAPTER = Path(os.environ.get("RS_PHASE4_ADAPTER", ROOT / "models" / "adaption" / "38df1a96"))
BASE = os.environ.get("RS_PHASE4_BASE", "google/gemma-3-4b-pt")
FOUR_BIT = os.environ.get("RS_PHASE4_4BIT", "1") == "1"
DEV = ROOT / "benchmark" / "dev_cases_v1" / "cases.jsonl"


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def dump(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  wrote {path.relative_to(ROOT)}")


class GpuSampler:
    """nvidia-smi every 0.5 s while a block runs: utilisation, memory, power, SM clock, performance state."""

    Q = "utilization.gpu,memory.used,power.draw,clocks.sm,pstate"

    def __init__(self) -> None:
        self.samples: list[list[str]] = []
        self._stop = threading.Event()

    def __enter__(self) -> GpuSampler:
        def run() -> None:
            while not self._stop.is_set():
                try:
                    r = subprocess.run(["nvidia-smi", f"--query-gpu={self.Q}", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5)
                    self.samples.append([x.strip() for x in r.stdout.strip().split(",")])
                except Exception:  # noqa: BLE001
                    pass
                self._stop.wait(0.5)

        self._t = threading.Thread(target=run, daemon=True)
        self._t.start()
        return self

    def __exit__(self, *a: Any) -> None:
        self._stop.set()
        self._t.join(5)

    def summary(self) -> dict[str, Any]:
        def col(i: int) -> list[float]:
            out = []
            for s in self.samples:
                try:
                    out.append(float(s[i]))
                except (ValueError, IndexError):
                    pass
            return out

        u, m, p, c = col(0), col(1), col(2), col(3)
        f = lambda xs: {"median": sorted(xs)[len(xs) // 2], "max": max(xs)} if xs else None  # noqa: E731
        return {"samples": len(self.samples), "gpu_util_pct": f(u), "mem_used_mib": f(m), "power_w": f(p), "sm_clock_mhz": f(c),
                "pstates": sorted({s[4] for s in self.samples if len(s) > 4})}


def windows_counters() -> dict[str, Any]:
    """Windows performance counters: dedicated vs SHARED GPU memory (shared = system RAM used by the GPU) and CPU load.
    This is how the Phase 4 question "was 12.98 GiB reserved real spill?" is answered by measurement. Non-Windows: {}."""
    if os.name != "nt":
        return {}
    paths = [r"\GPU Adapter Memory(*)\Dedicated Usage", r"\GPU Adapter Memory(*)\Shared Usage", r"\Processor(_Total)\% Processor Time"]
    try:
        r = subprocess.run(["typeperf", *paths, "-sc", "1"], capture_output=True, text=True, timeout=20)
        lines = [x for x in r.stdout.splitlines() if x.startswith('"')]
        head, vals = [h.strip('"') for h in lines[0].split('","')], [v.strip('"') for v in lines[1].split('","')]
        ded = shr = 0.0
        cpu = None
        for h, v in zip(head[1:], vals[1:], strict=False):
            try:
                f = float(v)
            except ValueError:
                continue
            if "Dedicated Usage" in h:
                ded = max(ded, f)
            elif "Shared Usage" in h:
                shr = max(shr, f)
            elif "Processor Time" in h:
                cpu = f
        return {"gpu_dedicated_gib": round(ded / 2**30, 3), "gpu_shared_gib": round(shr / 2**30, 3), "cpu_pct": None if cpu is None else round(cpu, 1),
                "note": "max over GPU adapters; shared = system RAM used by the GPU"}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"{type(exc).__name__}: {exc}"}


def mem() -> dict[str, float]:
    import torch

    if not torch.cuda.is_available():
        return {}
    free, total = torch.cuda.mem_get_info()
    return {"allocated_gib": round(torch.cuda.memory_allocated() / 2**30, 3), "reserved_gib": round(torch.cuda.memory_reserved() / 2**30, 3),
            "peak_reserved_gib": round(torch.cuda.max_memory_reserved() / 2**30, 3), "device_free_gib": round(free / 2**30, 3),
            "device_total_gib": round(total / 2**30, 3), "windows": windows_counters()}


def load() -> Any:
    import torch

    from recruitshield.adaption.inference import LocalPeftAdvisor

    adv = LocalPeftAdvisor(ADAPTER, BASE, load_in_4bit=FOUR_BIT)  # serialization from the Phase 4 probe (rs_serialization.json)
    with GpuSampler() as g:
        adv.ensure_loaded()
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    offloaded = {k: v for k, v in adv.device_map.items() if v in ("cpu", "disk")}
    info = {"time": now(), "load_seconds": adv.load_seconds, "serialization": adv.serialization, "device_map_values": sorted(set(adv.device_map.values())),
            "offloaded_modules": offloaded, "mem_after_load": mem(), "gpu_during_load": g.summary(), "adapter_ok": (adv.adapter_check or {}).get("ok"),
            "cuda_mem_fraction": os.environ.get("RECRUITSHIELD_CUDA_MEM_FRACTION", "0.92"), "lora_dtype": os.environ.get("RECRUITSHIELD_LORA_DTYPE", "float32")}
    print(f"  loaded in {adv.load_seconds}s; device map {info['device_map_values']}; offloaded {len(offloaded)}; {info['mem_after_load']}")
    return adv, info


def dev_cases() -> list[dict[str, Any]]:
    return [json.loads(x) for x in DEV.read_text(encoding="utf-8").splitlines() if x.strip()]


def prompt_for(request: dict[str, Any], fmt: str) -> str:
    from recruitshield.adaption.inference import build_prompt
    from recruitshield.assessment.pipeline import _evidence_summary, run_investigation
    from recruitshield.core.schemas import InvestigationRequest

    req = InvestigationRequest.model_validate(request)
    return build_prompt(req, _evidence_summary(run_investigation(req, use_model=False)), fmt=fmt)


# ---------------------------------------------------------------- profile
def stage_profile(adv: Any, info: dict[str, Any]) -> None:
    print("== profile")
    import torch

    case = dev_cases()[0]
    prompt = prompt_for(case["request"], "training_aligned")
    from recruitshield.adaption.inference import serialize

    ids = torch.tensor([serialize(adv._tok, prompt, adv.serialization)], device=adv._model.device)

    def timed_decode(n: int, adapter: bool) -> dict[str, Any]:
        sync = torch.cuda.synchronize if torch.cuda.is_available() else (lambda: None)
        sync()
        with GpuSampler() as g:
            t0 = time.perf_counter()
            with torch.inference_mode(), adv._ctx(adapter):
                out = adv._model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), min_new_tokens=n, max_new_tokens=n, do_sample=False,
                                          pad_token_id=adv._tok.pad_token_id)
            sync()
            s = time.perf_counter() - t0
        k = int(out.shape[1] - ids.shape[1])
        return {"tokens": k, "seconds": round(s, 3), "tokens_per_s": round(k / s, 2), "gpu": g.summary()}

    rep: dict[str, Any] = {"time": now(), "load": info, "prompt_tokens": int(ids.shape[1])}
    timed_decode(4, True)  # warm-up
    rep["prefill_plus_1_token_s"] = {"trained": timed_decode(1, True)["seconds"], "base": timed_decode(1, False)["seconds"]}
    rep["decode_64_trained_lora_fp32"] = timed_decode(64, True)
    rep["decode_64_base_adapter_disabled"] = timed_decode(64, False)
    rep["mem_after_decode"] = mem()
    tr, ba = rep["decode_64_trained_lora_fp32"]["tokens_per_s"], rep["decode_64_base_adapter_disabled"]["tokens_per_s"]
    rep["lora_overhead_pct"] = round(100 * (ba - tr) / ba, 1) if ba else None
    print(f"  prefill {rep['prefill_plus_1_token_s']}  decode trained {tr} tok/s, base {ba} tok/s, GPU util {rep['decode_64_trained_lora_fp32']['gpu']['gpu_util_pct']}")
    dump(GPU / "phase4b_profile.json", rep)


# ---------------------------------------------------------------- dev comparison
def score_one(case: dict[str, Any], output: str, out_tokens: int) -> dict[str, Any]:
    from recruitshield_ml.model_eval.defects import classify
    from recruitshield_ml.model_eval.phase4_score import TO_GOLD, _Fixed

    from recruitshield.adaption.inference import parse_model_output
    from recruitshield.assessment.pipeline import run_investigation
    from recruitshield.core.schemas import InvestigationRequest

    req = InvestigationRequest.model_validate(case["request"])
    a = parse_model_output(output, "adaption_trained")
    rules = run_investigation(req, use_model=False)
    fused = run_investigation(req, advisor=_Fixed(a))
    gold = case["gold"]["risk"]
    model_label = TO_GOLD.get(a.risk_label or "")
    return {"defects": classify(output, out_tokens, case["request"]), "model_label": model_label, "model_correct": model_label in gold,
            "rules": rules.risk.category if rules.risk else None, "hybrid": fused.risk.category if fused.risk else None,
            "rules_correct": (rules.risk.category if rules.risk else None) in gold, "hybrid_correct": (fused.risk.category if fused.risk else None) in gold,
            "model_influence": fused.risk.model_influence if fused.risk else []}


def stage_dev(adv: Any, configs: list[str], categories: list[str] | None = None) -> None:
    print("== dev comparison (benchmark/dev_cases_v1; debugging set, not a result)")
    cases = [c for c in dev_cases() if not categories or c["category"] in categories]
    summary: dict[str, Any] = {"time": now(), "n_cases": len(cases), "categories": categories or "all", "choice_rule": CHOICE_RULE, "configs": {}}
    for cfg in configs:
        fmt, prefill, schema = cfg.split("+")[0], "+prefill" in cfg, "+schema" in cfg
        adv.prefill = prefill
        path = OUT / f"dev_{cfg.replace('+', '_')}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        done = {json.loads(x)["case_id"] for x in path.read_text(encoding="utf-8").splitlines()} if path.exists() else set()
        with GpuSampler() as g:
            for i, c in enumerate(cases, 1):
                if c["case_id"] in done:
                    continue
                prompt = prompt_for(c["request"], fmt)
                r = adv.generate_schema_guided(prompt, use_adapter=True) if schema else adv.generate_with_stats(prompt, use_adapter=True)
                rec = {"case_id": c["case_id"], "category": c["category"], "gold": c["gold"]["risk"], "prompt_format": fmt, "prefill": prefill,
                       "decoding": "schema" if schema else "free", "enum_scores": r.get("enum_scores"),
                       "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(), "output": r["text"], "prompt_tokens": r["prompt_tokens"],
                       "output_tokens": r["output_tokens"], "seconds": r["seconds"], **score_one(c, r["text"], r["output_tokens"])}
                with path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print(f"  [{cfg} {i}/{len(cases)}] {c['case_id']:10s} {r['seconds']:6.1f}s {r['output_tokens']:3d} tok  "
                      f"defects={','.join(x.split(':')[0] for x in rec['defects'])}  model={rec['model_label']} hybrid={rec['hybrid']} gold={rec['gold']}")
        ids = {c["case_id"] for c in cases}
        rows = [r for r in (json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()) if r["case_id"] in ids]
        summary["configs"][cfg] = agg(rows) | {"gpu": g.summary(), "mem": mem()}
    dump(OUT / "dev_summary.json", summary)
    print(render(summary))
    (OUT / "dev_summary.md").write_text(render(summary), encoding="utf-8")


def agg(rows: list[dict[str, Any]]) -> dict[str, Any]:
    from collections import Counter

    n = len(rows)
    fam: Counter[str] = Counter()
    for r in rows:
        fam.update({x.split(":")[0] for x in r["defects"]})
    secs = sorted(r["seconds"] for r in rows)
    toks = sum(r["output_tokens"] for r in rows)

    def by(cat: str, key: str) -> str:
        rs = [r for r in rows if r["category"] == cat]
        return f"{sum(r[key] for r in rs)}/{len(rs)}"

    return {"n": n, "contract_valid": fam["contract_valid"], "defect_counts": dict(fam), "model_label_correct": sum(r["model_correct"] for r in rows),
            "hybrid_correct": sum(r["hybrid_correct"] for r in rows), "rules_correct": sum(r["rules_correct"] for r in rows),
            "hybrid_changed": sum(r["hybrid"] != r["rules"] for r in rows),
            "hybrid_changed_now_correct": sum(r["hybrid"] != r["rules"] and r["hybrid_correct"] for r in rows),
            "hybrid_changed_now_wrong": sum(r["hybrid"] != r["rules"] and not r["hybrid_correct"] for r in rows),
            "unseen_hybrid_correct": by("unseen_mechanism", "hybrid_correct"), "hard_negative_hybrid_correct": by("hard_negative", "hybrid_correct"),
            "median_seconds": secs[n // 2] if n else None, "tokens_per_s": round(toks / sum(secs), 2) if secs else None,
            "median_output_tokens": sorted(r["output_tokens"] for r in rows)[n // 2] if n else None}


def render(s: dict[str, Any]) -> str:
    cfgs = list(s["configs"])
    keys = ["n", "contract_valid", "model_label_correct", "rules_correct", "hybrid_correct", "hybrid_changed", "hybrid_changed_now_correct",
            "hybrid_changed_now_wrong", "unseen_hybrid_correct", "hard_negative_hybrid_correct", "median_seconds", "tokens_per_s", "median_output_tokens"]
    lines = [f"# Phase 4B development-set comparison ({s['n_cases']} dev cases, categories: {s.get('categories')}; debugging set, NOT a benchmark result)", "", "| | " + " | ".join(cfgs) + " |",
             "|---|" + "---|" * len(cfgs)]
    lines += [f"| {k} | " + " | ".join(str(s["configs"][c].get(k)) for c in cfgs) + " |" for k in keys]
    lines += ["", "Defect counts: " + "; ".join(f"**{c}** {s['configs'][c]['defect_counts']}" for c in cfgs)]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- frozen subsets (after the dev choice)
CHOICE_RULE = ("Pre-registered (written before any dev result existed): choose the dev configuration with the most contract-valid outputs; "
               "ties -> fewer model-driven verdict changes that became wrong; ties -> training_aligned with free decoding. "
               "(Schema-guided decoding was added to the candidate list on 2026-12-12, before any dev result existed.)")


def choose_from_dev() -> tuple[str, bool, bool, dict[str, Any]]:
    s = json.loads((OUT / "dev_summary.json").read_text(encoding="utf-8"))["configs"]
    order = sorted(s, key=lambda k: (-s[k]["contract_valid"], s[k]["hybrid_changed_now_wrong"], k != "training_aligned", "+schema" in k))
    best = order[0]
    return best.split("+")[0], "+prefill" in best, "+schema" in best, {"rule": CHOICE_RULE, "ranking": order, "chosen": best}


def stage_frozen(adv: Any, categories: list[str], fmt: str, with_base: bool, schema: bool = False) -> None:
    print(f"== frozen RECRUIT-BENCH v1 subset {categories} (prompt {fmt}, prefill {adv.prefill}, schema {schema}); configuration fixed on dev beforehand")
    from recruitshield_ml.bench.evaluate import load_frozen

    cases = [c for c in load_frozen() if c["category"] in categories]
    RAW.mkdir(parents=True, exist_ok=True)
    systems = [("trained", True)] + ([("base", False)] if with_base else [])
    files = {s: RAW / f"synthetic_{s}.jsonl" for s, _ in systems}
    done = {s: {json.loads(x)["case_id"] for x in f.read_text(encoding="utf-8").splitlines() if x.strip()} if f.exists() else set() for s, f in files.items()}
    t0 = time.time()
    for i, c in enumerate(cases, 1):
        prompt = prompt_for(c["request"], fmt)
        for s, use in systems:
            if c["case_id"] in done[s]:
                continue
            r = adv.generate_schema_guided(prompt, use_adapter=use) if schema else adv.generate_with_stats(prompt, use_adapter=use)
            rec = {"case_id": c["case_id"], "decoding": "schema" if schema else "free", "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(), "output": r["text"], "prompt_tokens": r["prompt_tokens"],
                   "output_tokens": r["output_tokens"], "seconds": r["seconds"], "serialization": r["serialization"], "system": s, "prompt_format": fmt,
                   "prefill": r["prefill"], "lora_dtype": os.environ.get("RECRUITSHIELD_LORA_DTYPE", "float32")}
            with files[s].open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"  [{i}/{len(cases)}] {c['case_id']} {c['category']}  elapsed {(time.time() - t0) / 60:.1f} min")
    dump(GPU / "phase4b_frozen_run.json", {"time": now(), "categories": categories, "prompt_format": fmt, "prefill": adv.prefill, "n_cases": len(cases),
                                           "with_base": with_base, "schema": schema, "mem": mem(), "choice": getattr(adv, "_choice", None)})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["profile", "dev", "frozen", "all"])
    ap.add_argument("--configs", default="training_aligned,evidence_lines,training_aligned+schema",
                    help="comma list; append +prefill (JSON prefill) or +schema (schema-guided slot decoding) to a format")
    ap.add_argument("--categories", default="unseen_mechanism,hard_negative,missing_evidence")
    ap.add_argument("--format", default="auto", help="frozen stage: 'auto' applies the pre-registered rule to dev_summary.json")
    ap.add_argument("--dev-categories", default="", help="dev stage: restrict to these categories (comma list) to save time")
    ap.add_argument("--prefill", action="store_true", help="frozen stage: use JSON prefill (only if chosen on dev)")
    ap.add_argument("--no-base", action="store_true")
    a = ap.parse_args(argv)
    adv, info = load()
    if a.stage in ("profile", "all"):
        stage_profile(adv, info)
    if a.stage in ("dev", "all"):
        stage_dev(adv, a.configs.split(","), [x for x in a.dev_categories.split(",") if x])
    if a.stage == "frozen":
        fmt, prefill, schema = a.format, a.prefill, False
        if fmt == "auto":
            fmt, prefill, schema, adv._choice = choose_from_dev()
            print(f"  dev choice: {adv._choice['chosen']} ({adv._choice['rule']})")
        adv.prefill = prefill
        stage_frozen(adv, a.categories.split(","), fmt, with_base=not a.no_base, schema=schema)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
