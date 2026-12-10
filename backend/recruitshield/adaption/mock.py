"""OFFLINE MOCK of an Adaption-trained model — for tests and UI development only.

Enabled only when RECRUITSHIELD_ADAPTION_MODE=mock. Its output is always
labelled ``adaption_mock_offline`` and carries a warning. It is a fixed
keyword heuristic and must never be described as trained-model inference.
It exercises the same evidence-constrained integration path as the real model.
"""

from __future__ import annotations

import os
import re

from ..core.schemas import InvestigationRequest, ModelAdvice, ModelOutput

MOCK_MODE = "adaption_mock_offline"
WARNING = "MOCK OUTPUT — deterministic keyword stub, not a trained model. Do not report as model inference."
_KEYS = re.compile(r"[^.!?\n]*\b(fee|deposit|otp|password|cheque|gift card|wallet)\b[^.!?\n]*", re.I)


def enabled() -> bool:
    return os.environ.get("RECRUITSHIELD_ADAPTION_MODE", "").lower() == "mock"


class MockAdvisor:
    source = MOCK_MODE

    def advise(self, req: InvestigationRequest, evidence_summary: str) -> ModelAdvice:
        text = f"{req.job_text}\n{req.recruiter_message}"
        m = _KEYS.search(text)
        if m:
            return ModelAdvice(source=MOCK_MODE, parse_ok=True, risk_label="high_risk_indicator", spans=[m.group(0).strip()], raw="mock")
        return ModelAdvice(source=MOCK_MODE, parse_ok=True, risk_label="review_required" if text.strip() else "unresolved", raw="mock")


def predict(text: str) -> ModelOutput:
    adv = MockAdvisor().advise(InvestigationRequest(job_text=text), "")
    return as_output(adv)


def as_output(adv: ModelAdvice) -> ModelOutput:
    return ModelOutput(inference_mode=MOCK_MODE, available=True, label=adv.risk_label, score=None,
                       detail="Offline mock adapter (RECRUITSHIELD_ADAPTION_MODE=mock).", warnings=[WARNING])
