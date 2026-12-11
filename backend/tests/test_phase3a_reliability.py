"""Phase 3A: model-channel truthfulness, inference timeout, contract validation of model output."""

import time

from recruitshield.adaption.inference import parse_model_output
from recruitshield.assessment import pipeline
from recruitshield.assessment.pipeline import run_investigation
from recruitshield.core.schemas import InvestigationRequest, ModelAdvice

REQ = InvestigationRequest(recruiter_message="Pay a refundable deposit of Rs 2,000 to confirm your interview slot.")


class _Advisor:
    def __init__(self, source: str, delay: float = 0.0, text: str = '{"risk_category": "review_required"}') -> None:
        self.source, self.delay, self.text = source, delay, text

    def advise(self, req, summary):  # noqa: ANN001, ANN201
        time.sleep(self.delay)
        return parse_model_output(self.text, self.source)


def _channel(inv, mode):  # noqa: ANN001, ANN201
    return [m for m in inv.models if m.inference_mode == mode]


def test_unadapted_base_model_is_never_labelled_adaption_trained():
    inv = run_investigation(REQ, investigation_id="t1", advisor=_Advisor("base_unadapted"))
    assert _channel(inv, "base_unadapted") and not _channel(inv, "adaption_trained")
    assert "NOT Adaption-trained" in _channel(inv, "base_unadapted")[0].detail


def test_model_timeout_keeps_rules_assessment(monkeypatch):
    monkeypatch.setattr(pipeline, "MODEL_TIMEOUT_S", 0.2)
    inv = run_investigation(REQ, investigation_id="t2", advisor=_Advisor("adaption_trained", delay=1.0))
    ch = _channel(inv, "adaption_trained")[0]
    assert inv.status == "completed" and not ch.available and "timed out" in ch.detail
    assert inv.risk.category == inv.risk.rules_category  # no model influence after a timeout


def test_contract_deviation_is_reported_not_hidden():
    adv = parse_model_output('{"risk_category": "high_risk_indicator", "company_existence": "verified"}', "adaption_trained")
    assert adv.parse_ok and adv.contract_errors
    inv = run_investigation(REQ, investigation_id="t3", advisor=_Advisor("adaption_trained", text=adv.raw))
    assert any("deviates from the inference contract" in w for w in _channel(inv, "adaption_trained")[0].warnings)


def test_unparseable_output_is_unavailable():
    inv = run_investigation(REQ, investigation_id="t4", advisor=_Advisor("adaption_trained", text="I think this is a scam."))
    ch = _channel(inv, "adaption_trained")[0]
    assert not ch.available and inv.status == "completed"
    assert isinstance(ModelAdvice(source="x", parse_ok=False).contract_errors, list)
