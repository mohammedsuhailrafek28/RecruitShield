"""Phase 4 GPU run: real inference with the Adaption-trained Gemma 3 4B PT LoRA and the unadapted base model.

    .venv\\Scripts\\python scripts\\phase4_gpu_run.py all            # env -> load -> probe -> smoke -> bench (resumable)
    .venv\\Scripts\\python scripts\\phase4_gpu_run.py all --limit 10 # quick first pass (first 10 frozen cases)

Every number written by this script comes from an actual run on this machine. Nothing is estimated or filled in.

Design
- ONE model is loaded: google/gemma-3-4b-pt (text model, 4-bit NF4) + the LoRA. Trained outputs use the adapter; base outputs use
  ``disable_adapter()``. Same weights, quantization, tokenizer, serialization, prompt (rs-contract) and greedy decoding.
- The serialization (chat template vs plain prompt) is chosen BEFORE any benchmark generation, by the lowest mean response NLL of the
  trained model on 24 *training* rows (fixed seed). The frozen benchmark plays no part in that choice.
- Benchmark prompts are built exactly as ml/recruitshield_ml/model_eval/evaluate.py builds them (rules evidence summary), and outputs
  are saved in its RecordedRunner format, so scoring is a separate, model-free step.

Outputs: reports/gpu/phase4_*.json, reports/gpu/phase4_inference_log.jsonl, reports/model_eval/raw/synthetic_{trained,base}.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ml")]
GPU = ROOT / "reports" / "gpu"
RAW = ROOT / "reports" / "model_eval" / "raw"
ADAPTER = Path(os.environ.get("RS_PHASE4_ADAPTER", ROOT / "models" / "adaption" / "38df1a96"))  # overrides exist for CPU plumbing tests only
BASE = os.environ.get("RS_PHASE4_BASE", "google/gemma-3-4b-pt")
FOUR_BIT = os.environ.get("RS_PHASE4_4BIT", "1") == "1"
TRAIN = ROOT / "data" / "scenarios" / "v2" / "dataset_final_train.jsonl"


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def write(name: str, obj: Any) -> None:
    GPU.mkdir(parents=True, exist_ok=True)
    (GPU / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  wrote reports/gpu/{name}")


def log(rec: dict[str, Any]) -> None:
    GPU.mkdir(parents=True, exist_ok=True)
    with (GPU / "phase4_inference_log.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"time": now(), **rec}, ensure_ascii=False) + "\n")


def vram() -> dict[str, float]:
    import torch

    if not torch.cuda.is_available():
        return {}
    return {"allocated_gib": round(torch.cuda.memory_allocated() / 2**30, 3), "peak_allocated_gib": round(torch.cuda.max_memory_allocated() / 2**30, 3),
            "peak_reserved_gib": round(torch.cuda.max_memory_reserved() / 2**30, 3)}


# ---------------------------------------------------------------- 1. environment
def stage_env(allow_cpu: bool) -> dict[str, Any]:
    print("== 1. environment")
    import importlib.metadata as md

    import torch

    def ver(p: str) -> str | None:
        try:
            return md.version(p)
        except md.PackageNotFoundError:
            return None

    env: dict[str, Any] = {"time": now(), "python": sys.version.split()[0], "platform": platform.platform(),
                           "packages": {p: ver(p) for p in ("torch", "transformers", "peft", "accelerate", "bitsandbytes", "safetensors", "huggingface_hub")},
                           "cuda_available": torch.cuda.is_available(), "torch_cuda": torch.version.cuda}
    try:
        env["nvidia_smi"] = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.used,compute_cap", "--format=csv,noheader"],
                                           capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception as exc:  # noqa: BLE001
        env["nvidia_smi"] = f"unavailable: {exc}"
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        free, total = torch.cuda.mem_get_info()
        env.update({"device": p.name, "capability": f"{p.major}.{p.minor}", "vram_total_gib": round(total / 2**30, 2), "vram_free_gib": round(free / 2**30, 2),
                    "arch_list": torch.cuda.get_arch_list()})
        x = torch.randn(256, 256, device="cuda")
        env["cuda_matmul_ok"] = bool(torch.isfinite(x @ x).all())
    write("phase4_env.json", env)
    if not torch.cuda.is_available() and not allow_cpu:
        raise SystemExit("CUDA is not available to PyTorch. Install the cu128 build (see docs/deployment/PHASE4_GPU.md).")
    return env


# ---------------------------------------------------------------- 2. load
def stage_load() -> Any:
    print("== 2. load base + adapter (4-bit NF4)")
    import torch

    from recruitshield.adaption.inference import LocalPeftAdvisor

    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    adv = LocalPeftAdvisor(ADAPTER, BASE, load_in_4bit=FOUR_BIT, serialization="chat")  # serialization re-set by the probe
    adv.load()
    m = adv._model
    tc = m.get_base_model().config
    exported = json.loads((ADAPTER / "config.json").read_text(encoding="utf-8"))
    keys = ("hidden_size", "intermediate_size", "num_hidden_layers", "num_attention_heads", "num_key_value_heads", "head_dim",
            "vocab_size", "sliding_window", "rms_norm_eps", "query_pre_attn_scalar", "tie_word_embeddings")
    cmp = {k: {"export": exported.get(k), "loaded": getattr(tc, k, None)} for k in keys}
    mismatch = [k for k, v in cmp.items() if v["export"] != v["loaded"]]
    rep = {"time": now(), "base_model": BASE, "base_revision": getattr(tc, "_commit_hash", None) or getattr(m.get_base_model().config, "_commit_hash", None),
           "loaded_class": type(m.get_base_model()).__name__, "quantization": "bnb nf4 4-bit, bf16 compute" if FOUR_BIT else "none", "load_seconds": adv.load_seconds,
           "adapter_dir": str(ADAPTER), "adapter_check": adv.adapter_check, "architecture_vs_export_config": cmp,
           "architecture_mismatches": mismatch, "vram_after_load": vram()}
    write("phase4_load.json", rep)
    if mismatch:
        raise SystemExit(f"Base architecture differs from the adapter's training config: {mismatch}. Not continuing.")
    return adv


# ---------------------------------------------------------------- 3. serialization probe (training rows only)
def stage_probe(adv: Any) -> str:
    print("== 3. serialization probe on 24 training rows")
    from recruitshield.adaption.inference import SERIALIZATIONS

    rows = [json.loads(x) for x in TRAIN.read_text(encoding="utf-8").splitlines() if x.strip()]
    by: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by.setdefault(json.loads(r["response"])["risk_category"], []).append(r)
    rng = random.Random(2026)
    sample = [x for k in sorted(by) for x in rng.sample(by[k], 6)]
    res: dict[str, Any] = {}
    for mode in SERIALIZATIONS:
        tr = [adv.response_nll(r["instruction"], r["response"], mode, use_adapter=True) for r in sample]
        ba = [adv.response_nll(r["instruction"], r["response"], mode, use_adapter=False) for r in sample]
        res[mode] = {"trained_mean_nll": round(sum(tr) / len(tr), 5), "base_mean_nll": round(sum(ba) / len(ba), 5)}
        print(f"  {mode:16s} trained NLL {res[mode]['trained_mean_nll']:.4f}   base NLL {res[mode]['base_mean_nll']:.4f}")
    selected = min(res, key=lambda k: res[k]["trained_mean_nll"])
    out = {"time": now(), "rule": "lowest mean trained-model response NLL on 24 training rows (6 per class, seed 2026); frozen benchmark not used",
           "rows": [hashlib.sha256(r["instruction"].encode()).hexdigest()[:16] for r in sample], "results": res, "selected": selected}
    write("phase4_serialization_probe.json", out)
    (ADAPTER / "rs_serialization.json").write_text(json.dumps({"selected": selected, "source": "reports/gpu/phase4_serialization_probe.json"}), encoding="utf-8")
    adv.serialization = selected
    return selected


# ---------------------------------------------------------------- shared: benchmark-style prompt
def case_prompt(request: dict[str, Any]) -> str:
    from recruitshield.adaption.inference import build_prompt
    from recruitshield.assessment.pipeline import _evidence_summary, run_investigation
    from recruitshield.core.schemas import InvestigationRequest

    req = InvestigationRequest.model_validate(request)
    return build_prompt(req, _evidence_summary(run_investigation(req, use_model=False)))


def first_token_seconds(adv: Any, prompt: str, use_adapter: bool) -> float:
    return float(adv.generate_with_stats(prompt, use_adapter=use_adapter, max_new_tokens=1)["seconds"])


# ---------------------------------------------------------------- 4. smoke metrics
def stage_smoke(adv: Any) -> None:
    print("== 4. smoke: demo cases, both systems, deterministic repeat")
    import torch

    from recruitshield.adaption import contract

    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    cases = sorted((ROOT / "demo" / "cases").glob("*.json"))
    out = []
    first_token_seconds(adv, "warm-up", True)  # CUDA/kernel warm-up, not reported
    for p in cases:
        case = json.loads(p.read_text(encoding="utf-8"))
        prompt = case_prompt(case["request"])
        for system, use in (("trained", True), ("base", False)):
            ttft = first_token_seconds(adv, prompt, use)
            a = adv.generate_with_stats(prompt, use_adapter=use)
            b = adv.generate_with_stats(prompt, use_adapter=use)
            obj = contract.extract_json(a["text"])
            errs = contract.validate_output(obj)
            rec = {"case": p.stem, "system": system, "serialization": a["serialization"], "prompt_tokens": a["prompt_tokens"],
                   "first_token_s": ttft, "total_s": a["seconds"], "output_tokens": a["output_tokens"],
                   "tokens_per_s": round(a["output_tokens"] / a["seconds"], 2) if a["seconds"] else None,
                   "json_parsed": obj is not None, "contract_valid": not errs, "contract_errors": errs, "repeat_identical": a["text"] == b["text"],
                   "output": a["text"]}
            log({"stage": "smoke", **rec})
            out.append(rec)
            print(f"  {p.stem[:34]:34s} {system:7s} ttft {ttft:.2f}s total {a['seconds']:.1f}s tok {a['output_tokens']} valid {not errs} repeat {rec['repeat_identical']}")

    def agg(sys_: str) -> dict[str, Any]:
        r = [x for x in out if x["system"] == sys_]
        return {"n": len(r), "json_parsed": sum(x["json_parsed"] for x in r), "contract_valid": sum(x["contract_valid"] for x in r),
                "repeat_identical": sum(x["repeat_identical"] for x in r), "median_total_s": sorted(x["total_s"] for x in r)[len(r) // 2],
                "median_first_token_s": sorted(x["first_token_s"] for x in r)[len(r) // 2], "median_output_tokens": sorted(x["output_tokens"] for x in r)[len(r) // 2]}

    write("phase4_smoke.json", {"time": now(), "generation": contract.GENERATION, "summary": {"trained": agg("trained"), "base": agg("base")},
                                "vram": vram(), "cases": out})


# ---------------------------------------------------------------- 5. frozen benchmark generation
def stage_bench(adv: Any, limit: int | None) -> None:
    print("== 5. RECRUIT-BENCH v1 (frozen) generation, paired per case, resumable")
    from recruitshield_ml.bench.evaluate import load_frozen

    cases = load_frozen()[:limit] if limit else load_frozen()
    RAW.mkdir(parents=True, exist_ok=True)
    files = {"trained": RAW / "synthetic_trained.jsonl", "base": RAW / "synthetic_base.jsonl"}
    done = {k: {json.loads(x)["case_id"] for x in f.read_text(encoding="utf-8").splitlines() if x.strip()} if f.exists() else set() for k, f in files.items()}
    t_start = time.time()
    for i, c in enumerate(cases, 1):
        prompt = case_prompt(c["request"])
        h = hashlib.sha256(prompt.encode()).hexdigest()
        for system, use in (("trained", True), ("base", False)):
            if c["case_id"] in done[system]:
                continue
            g = adv.generate_with_stats(prompt, use_adapter=use)
            rec = {"case_id": c["case_id"], "prompt_sha256": h, "output": g["text"], "prompt_tokens": g["prompt_tokens"], "output_tokens": g["output_tokens"],
                   "seconds": g["seconds"], "serialization": g["serialization"], "system": system,
                   "prompt_format": os.environ.get("RECRUITSHIELD_PROMPT_FORMAT", "training_aligned")}
            with files[system].open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        el = time.time() - t_start
        print(f"  [{i}/{len(cases)}] {c['case_id']}  elapsed {el / 60:.1f} min")
    write("phase4_bench_run.json", {"time": now(), "cases_requested": len(cases), "files": {k: str(v.relative_to(ROOT)) for k, v in files.items()},
                                    "vram": vram(), "serialization": adv.serialization})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["env", "load", "smoke", "bench", "all"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--allow-cpu", action="store_true")
    a = ap.parse_args(argv)
    stage_env(a.allow_cpu)
    if a.stage == "env":
        return 0
    if not (ADAPTER / "adapter_model.safetensors").exists():
        raise SystemExit(f"Adapter not found at {ADAPTER}. Extract the AutoScientist export there (see docs/deployment/PHASE4_GPU.md).")
    adv = stage_load()
    if a.stage == "load":
        return 0
    stage_probe(adv)
    if a.stage in ("smoke", "all"):
        stage_smoke(adv)
    if a.stage in ("bench", "all"):
        stage_bench(adv, a.limit)
    print("Done. Share the reports/gpu and reports/model_eval/raw folders (no secrets are written).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
