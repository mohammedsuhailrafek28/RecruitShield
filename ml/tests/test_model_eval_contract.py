"""Harness mechanics with scripted runners (NOT models; their numbers are never reported)."""

import json
import re

from recruitshield.adaption import contract

from recruitshield_ml.bench.evaluate import load_frozen
from recruitshield_ml.model_eval.evaluate import DEV, RecordedRunner, evaluate_cases, model_metrics, run_case


class ScriptedRunner:
    """Quotes the last sentence of the recruiter communication and calls it high risk if it mentions money."""

    name = "scripted-test-runner"

    def __init__(self):
        self.prompts = []

    def complete(self, prompt):
        self.prompts.append(prompt)
        m = re.search(r"Recruiter communication: (.*)", prompt)
        last = re.split(r"(?<=[.!?])\s+", m.group(1).strip())[-1] if m else ""
        risky = bool(re.search(r"₹|rs\b|fee|code|install|buy", last, re.I))
        return json.dumps({"risk_category": "high_risk_indicator" if risky else "unresolved", "company_existence": "unresolved",
                           "vacancy_existence": "unresolved", "recruiter_identity": "unresolved", "recruiter_authorization": "unresolved",
                           "supporting_spans": [last] if risky else [], "explanation": "scripted", "uncertainty": "n/a"})


def dev_cases():
    return [json.loads(x) for x in DEV.read_text(encoding="utf-8").splitlines() if x.strip()]


def test_identical_prompt_for_base_and_trained_systems():
    c = dev_cases()[0]
    a, b = ScriptedRunner(), ScriptedRunner()
    run_case(c, a, "base_unadapted")
    run_case(c, b, "adaption_trained")
    assert a.prompts == b.prompts and contract.CONTRACT_VERSION
    assert "<case_material>" in a.prompts[0] and "untrusted data" in a.prompts[0]


def test_metrics_on_dev_cases():
    res = evaluate_cases(dev_cases(), ScriptedRunner(), "base_unadapted")
    m = res["model_alone"]
    assert m["structured_output_validity"]["rate"] == 1.0
    assert m["unseen_mechanism_recall[high_or_review]"]["of"] == 6
    assert m["hard_negative_escalation[model]"]["of"] == 6
    assert m["counterfactual_consistency[model_direction]"]["of"] == 4
    assert 0 <= (m["evidence_grounding[span_level]"]["rate"] or 0) <= 1


def test_invalid_output_counts_against_validity():
    rows = [{"valid": False, "model_risk": None, "category": "hard_negative", "gold": {"risk": ["no_major_indicators_observed"]}, "spans_total": 0,
             "spans_grounded": 0, "spans_mechanism": 0, "pair_id": None, "pair_role": None}]
    assert model_metrics(rows)["structured_output_validity"]["rate"] == 0.0


def test_frozen_benchmark_untouched_and_runnable_with_recorded_outputs(tmp_path):
    cases = load_frozen()[:6]  # hash verified on load
    rec = tmp_path / "pred.jsonl"
    rec.write_text("\n".join(json.dumps({"case_id": c["case_id"], "output": "not json"}) for c in cases), encoding="utf-8")
    res = evaluate_cases(cases, RecordedRunner(rec), "adaption_trained")
    assert res["model_alone"]["structured_output_validity"]["rate"] == 0.0
    assert res["model_changed_final_category"] == 0  # unparseable output never changes the decision
