"""Run on the RTX 5050 machine (inside the venv with backend[inference] installed):
    python scripts/gpu_env_check.py [--load google/gemma-3-4b-pt] [--4bit]
Prints driver/CUDA/PyTorch/transformers/PEFT/bitsandbytes versions, compute capability and VRAM, and optionally
loads the base model under the RecruitShield contract and generates once. Writes reports/gpu/env_check.json.
Nothing here is claimed as executed until this script's own output exists."""

from __future__ import annotations

import json
import platform
import sys
import time
from pathlib import Path

out: dict = {"python": sys.version.split()[0], "platform": platform.platform()}
try:
    import torch

    out.update(torch=torch.__version__, torch_cuda=torch.version.cuda, cuda_available=torch.cuda.is_available(),
               arch_list=torch.cuda.get_arch_list() if torch.cuda.is_available() else [])
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        out.update(gpu=p.name, compute_capability=f"{p.major}.{p.minor}", vram_gib=round(p.total_memory / 2**30, 2),
                   sm120_in_build=any(a.endswith("120") for a in torch.cuda.get_arch_list()))
except Exception as e:  # noqa: BLE001
    out["torch_error"] = repr(e)
for mod in ("transformers", "peft", "bitsandbytes", "accelerate"):
    try:
        out[mod] = __import__(mod).__version__
    except Exception as e:  # noqa: BLE001
        out[mod] = f"not available: {e!r}"[:200]

if "--load" in sys.argv:
    base = sys.argv[sys.argv.index("--load") + 1]
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from recruitshield.adaption.inference import LocalPeftAdvisor, build_prompt, parse_model_output
    from recruitshield.core.schemas import InvestigationRequest

    adapter = Path(sys.argv[sys.argv.index("--adapter") + 1]) if "--adapter" in sys.argv else None
    out["base_model"], out["adapter"], out["quantization"] = base, str(adapter) if adapter else None, "nf4-4bit" if "--4bit" in sys.argv else "bf16"
    t0 = time.time()
    adv = LocalPeftAdvisor(adapter, base, load_in_4bit="--4bit" in sys.argv)
    adv.load()
    out["load_seconds"] = round(time.time() - t0, 1)
    import torch

    out["vram_allocated_gib_after_load"] = round(torch.cuda.memory_allocated() / 2**30, 2) if torch.cuda.is_available() else None
    prompt = build_prompt(InvestigationRequest(recruiter_message="Please pay a refundable deposit of Rs 2,000 to confirm your interview slot."), "")
    t0 = time.time()
    sample = adv.complete(prompt)
    out["sample_output"] = sample[:800]
    out["generate_seconds"] = round(time.time() - t0, 1)
    if torch.cuda.is_available():
        out["vram_peak_gib"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
    parsed = parse_model_output(sample, adv.source)
    out["json_parse_ok"], out["contract_errors"], out["channel"] = parsed.parse_ok, parsed.contract_errors, adv.source
    if adapter is None:
        out["note"] = ("Unadapted base model: valid contract JSON is NOT expected from a pretrained checkpoint; this run checks "
                       "loading, memory and speed only. It is never reported as the Adaption-trained model.")

dest = Path(__file__).resolve().parents[1] / "reports" / "gpu"
dest.mkdir(parents=True, exist_ok=True)
(dest / "env_check.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
print(json.dumps(out, indent=2))
