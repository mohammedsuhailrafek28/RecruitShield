from recruitshield_ml.counterfactual.evaluate import evaluate
from recruitshield_ml.counterfactual.suite import build


def test_suite_uses_fictional_entities_and_pairs():
    cases = build()
    sids = {c.scenario_id for c in cases}
    assert all(sum(c.scenario_id == s for c in cases) == 2 for s in sids)
    blob = str([c.request for c in cases]).lower()
    assert ".example" in blob and "google" not in blob and "infosys" not in blob


def test_engine_satisfies_counterfactual_expectations():
    rep = evaluate()
    failed = [r for r in rep["results"] if not r["passed"]]
    assert not failed, failed
    syn = {r["role"]: r for r in rep["results"] if r["scenario_id"] == "cf-syn-01"}
    assert syn["base"]["origins"]["vacancy_existence"] == 1
    assert syn["counterfactual"]["origins"]["vacancy_existence"] == 4
