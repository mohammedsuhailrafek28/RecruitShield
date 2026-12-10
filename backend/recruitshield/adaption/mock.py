"""OFFLINE MOCK of an Adaption-trained model — for tests and UI development only.

Enabled only when RECRUITSHIELD_ADAPTION_MODE=mock. Its output is always
labelled ``adaption_mock_offline`` and carries a warning. It is a fixed
keyword heuristic and must never be described as trained-model inference.
"""

from __future__ import annotations

import os

from ..core.schemas import ModelOutput

MOCK_MODE = "adaption_mock_offline"
WARNING = "MOCK OUTPUT — deterministic keyword stub, not a trained model. Do not report as model inference."


def enabled() -> bool:
    return os.environ.get("RECRUITSHIELD_ADAPTION_MODE", "").lower() == "mock"


def predict(text: str) -> ModelOutput:
    t = text.lower()
    if any(k in t for k in ("fee", "deposit", "otp", "password")):
        label = "high_risk_indicator"
    elif t.strip():
        label = "review_required"
    else:
        label = "unresolved"
    return ModelOutput(inference_mode=MOCK_MODE, available=True, label=label, score=None,
                       detail="Offline mock adapter (RECRUITSHIELD_ADAPTION_MODE=mock).", warnings=[WARNING])
