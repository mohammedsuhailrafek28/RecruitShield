"""Adaption integration.

Only SDK methods verified against the official ``adaption`` Python package
(introspected at version 0.21.0) and https://docs.adaptionlabs.ai are used:

  client = Adaption()                          # reads ADAPTION_API_KEY
  client.datasets.get(dataset_id)              -> Dataset(status, row_count, ...)
  client.datasets.get_status(dataset_id)       -> status, row_count, error_data
  client.datasets.download(dataset_id, file_format="jsonl"|"csv"|"json"|"parquet")
  client.autoscientist.list_models()
  client.autoscientist.get(experiment_id)      -> AutoscientistRun(status, best_win_rate, download_available, ...)
  client.autoscientist.with_streaming_response.download(experiment_id) -> .tgz (LoRA: adapter_config.json,
                                                adapter_model.safetensors, tokenizer.json, trainer_state.json)
  client.autoscientist.create(dataset_id=..., ...)   # PAID â€” guarded, never called by the app

Inference on a downloaded checkpoint is NOT documented by Adaption (as of
2026-12-10). The local inference path below is therefore a declared gap, not
an implementation; see docs/adaption/INTEGRATION.md.
"""

from __future__ import annotations

import json
import os
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..core.schemas import ModelOutput

PAID_GUARD_ENV = "RECRUITSHIELD_ALLOW_PAID_ADAPTION_JOBS"


class AdaptionNotConfigured(RuntimeError):
    pass


class PaidActionBlocked(RuntimeError):
    pass


def sdk_available() -> bool:
    try:
        import adaption  # noqa: F401
    except ImportError:
        return False
    return True


def configured() -> bool:
    return bool(os.environ.get("ADAPTION_API_KEY")) and sdk_available()


def _client() -> Any:
    if not os.environ.get("ADAPTION_API_KEY"):
        raise AdaptionNotConfigured("ADAPTION_API_KEY is not set.")
    try:
        from adaption import Adaption
    except ImportError as exc:  # pragma: no cover - depends on optional dependency
        raise AdaptionNotConfigured("Install the optional SDK: pip install 'adaption>=0.7.0'") from exc
    return Adaption()


@dataclass
class DatasetState:
    dataset_id: str
    status: str | None
    row_count: int | None
    error: str | None


def dataset_status(dataset_id: str) -> DatasetState:
    """Read-only status check (no credits are spent by reading status)."""
    st = _client().datasets.get_status(dataset_id)
    err = getattr(st, "error_data", None)
    return DatasetState(dataset_id, getattr(st, "status", None), getattr(st, "row_count", None),
                        (getattr(err, "message", None) if err else None))


def download_dataset(dataset_id: str, out_path: Path, file_format: str = "jsonl") -> Path:
    resp = _client().datasets.download(dataset_id, file_format=file_format)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    resp.write_to_file(out_path)
    return out_path


def launch_autoscientist(dataset_id: str, *, i_authorize_credit_spend: bool = False, **kwargs: Any) -> Any:
    """Launch a PAID training run. Requires both an explicit argument and an env flag."""
    if not i_authorize_credit_spend or os.environ.get(PAID_GUARD_ENV) != "1":
        raise PaidActionBlocked(
            f"Refusing to start a paid AutoScientist run: pass i_authorize_credit_spend=True and set {PAID_GUARD_ENV}=1 after the account owner approves the credit spend."
        )
    return _client().autoscientist.create(dataset_id=dataset_id, **kwargs)


def download_checkpoint(experiment_id: str, out_tgz: Path) -> Path:
    client = _client()
    run = client.autoscientist.get(experiment_id)
    if not getattr(run, "download_available", False):
        raise RuntimeError(f"Checkpoint for {experiment_id} not available (status={getattr(run, 'status', None)}).")
    out_tgz.parent.mkdir(parents=True, exist_ok=True)
    with client.autoscientist.with_streaming_response.download(experiment_id) as response:
        response.stream_to_file(out_tgz)
    return out_tgz


def inspect_checkpoint(path: Path) -> dict[str, Any]:
    """Inspect an extracted directory or .tgz without executing anything from it."""
    names: list[str]
    cfg: dict[str, Any] | None = None
    if path.is_file():
        with path.open("rb") as fh:
            if fh.read(4) == b"\x28\xb5\x2f\xfd":
                return {"files": [], "is_lora_adapter": None, "base_model": None, "peft_type": None,
                        "error": "zstd-compressed archive (Adaption export format): extract it and point to the folder"}
        with tarfile.open(path, "r:gz") as tf:
            names = tf.getnames()
            member = next((m for m in tf.getmembers() if m.name.endswith("adapter_config.json")), None)
            if member is not None:
                f = tf.extractfile(member)
                cfg = json.loads(f.read()) if f else None
    else:
        names = [str(p.relative_to(path)) for p in path.rglob("*") if p.is_file()]
        c = next(path.rglob("adapter_config.json"), None)
        cfg = json.loads(c.read_text(encoding="utf-8")) if c else None
    return {
        "files": sorted(names),
        "is_lora_adapter": any(n.endswith("adapter_model.safetensors") for n in names),
        "base_model": (cfg or {}).get("base_model_name_or_path"),
        "peft_type": (cfg or {}).get("peft_type"),
        "lora_r": (cfg or {}).get("r"),
        "lora_alpha": (cfg or {}).get("lora_alpha"),
    }


def trained_model_output() -> ModelOutput:
    if os.environ.get("RECRUITSHIELD_REMOTE_INFERENCE") == "1":
        import importlib.util

        ready = (
            bool(os.environ.get("RECRUITSHIELD_REMOTE_API_KEY"))
            and importlib.util.find_spec("gradio_client") is not None
        )

        return ModelOutput(
            inference_mode="adaption_trained",
            available=ready,
            detail=(
                "Hugging Face ZeroGPU remote inference configured. "
                "Actual availability is verified per investigation."
                if ready else
                "Remote inference credentials or dependencies missing."
            ),
        )
    ckpt = os.environ.get("RECRUITSHIELD_ADAPTION_CHECKPOINT")
    if not ckpt:
        return ModelOutput(inference_mode="adaption_trained", available=False,
                           detail="The Adaption-trained model is not configured on this server (set RECRUITSHIELD_ADAPTION_CHECKPOINT to the extracted adapter folder).")
    p = Path(ckpt)
    if not p.exists():
        return ModelOutput(inference_mode="adaption_trained", available=False, detail=f"Checkpoint path {p} does not exist.")
    info = inspect_checkpoint(p)
    if not info.get("is_lora_adapter"):
        return ModelOutput(inference_mode="adaption_trained", available=False, detail=f"Checkpoint at {p.name} is not a usable LoRA adapter: {info.get('error', 'no adapter_model.safetensors')}.")
    import importlib.util

    missing = [m for m in ("torch", "transformers", "peft") if importlib.util.find_spec(m) is None]
    base = os.environ.get("RECRUITSHIELD_ADAPTION_BASE_MODEL") or info["base_model"]
    desc = f"Adaption AutoScientist LoRA (r={info.get('lora_r')}, alpha={info.get('lora_alpha')}) on {base}"
    if missing:
        return ModelOutput(inference_mode="adaption_trained", available=False,
                           detail=f"{desc}: checkpoint present, but inference dependencies are missing ({', '.join(missing)}). Install backend[inference].")
    return ModelOutput(inference_mode="adaption_trained", available=True,
                       detail=f"{desc}: checkpoint present and local inference configured. Each investigation reports whether the model actually ran.")
