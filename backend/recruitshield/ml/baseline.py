"""Loads the classical baseline produced by the ``recruitshield_ml`` package, if present.

The baseline is trained on EMSCAD (US-centric English job ads, 2012-2014). Its
score is shown as a separate, clearly labelled channel and is never used to
decide the risk category, because of the domain shift to Indian recruitment
messages and recruiter communications.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..core.schemas import ModelOutput

DEFAULT_DIR = Path(__file__).resolve().parents[3] / "models" / "baseline"


def model_dir() -> Path:
    return Path(os.environ.get("RECRUITSHIELD_BASELINE_DIR", DEFAULT_DIR))


@lru_cache(maxsize=1)
def _load() -> tuple[Any, dict[str, Any]] | None:
    d = model_dir()
    mf, meta = d / "model.joblib", d / "model_card.json"
    if not mf.exists() or not meta.exists():
        return None
    try:
        import joblib
    except ImportError:
        return None
    return joblib.load(mf), json.loads(meta.read_text(encoding="utf-8"))


def predict(job_text: str) -> ModelOutput:
    """Research-only channel. It must never be able to fail an investigation: any error (missing optional dependency such as
    pandas/scikit-learn, an unreadable or version-incompatible artifact) is reported as an unavailable channel instead.
    Phase 4B defect: on a machine with the artifact but without pandas, every investigation with job text failed."""
    try:
        return _predict(job_text)
    except Exception as exc:  # noqa: BLE001
        return ModelOutput(inference_mode="baseline_ml", available=False,
                           detail=f"Baseline unavailable on this machine ({type(exc).__name__}). Install the ML extras: pip install -e \"backend[ml]\".")


def _predict(job_text: str) -> ModelOutput:
    loaded = _load()
    if loaded is None:
        return ModelOutput(
            inference_mode="baseline_ml", available=False,
            detail="No baseline artifact found. Acquire EMSCAD and run `python -m recruitshield_ml.emscad.run_all` to train it.",
        )
    model, card = loaded
    if not job_text.strip():
        return ModelOutput(inference_mode="baseline_ml", available=True, detail="No job text supplied to score.")
    import pandas as pd

    row: dict[str, Any] = {"text": job_text}
    score = float(model.predict_proba(pd.DataFrame([row]))[0, 1])
    thr = float(card.get("threshold", 0.5))
    return ModelOutput(
        inference_mode="baseline_ml", available=True, label="fraud_like" if score >= thr else "not_fraud_like",
        score=round(score, 4), detail=f"{card.get('name')} trained on {card.get('dataset')} ({card.get('dataset_sha256', '')[:12]}…), threshold {thr:.3f} chosen on validation.",
        warnings=["Trained on EMSCAD job ads (2012-2014); not validated on Indian postings or recruiter messages.",
                  "Trained on concatenated title/profile/description/requirements/benefits; pasted text is a single field, which shifts the input distribution.",
                  "Shown for research comparison only; not used to decide the risk category."],
    )
