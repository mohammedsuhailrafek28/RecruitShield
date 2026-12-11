from recruitshield_ml.model_eval.phase4_score import CLASSES, classification, mcnemar, wilson


def test_wilson_known_values():
    assert wilson(0, 10) == [0.0, 0.2775]
    assert wilson(10, 10) == [0.7225, 1.0]
    lo, hi = wilson(50, 100)
    assert abs(lo - 0.4038) < 1e-3 and abs(hi - 0.5962) < 1e-3
    assert wilson(0, 0) is None


def test_mcnemar_exact():
    assert mcnemar([True] * 5, [True] * 5)["p_value_exact"] == 1.0
    r = mcnemar([True] * 6 + [False] * 0, [False] * 6)  # 6 discordant, all one way: p = 2 * 0.5^6
    assert r["a_only_correct"] == 6 and abs(r["p_value_exact"] - 0.03125) < 1e-4


def test_invalid_predictions_count_as_wrong_and_stay_in_denominator():
    cases = [{"case_id": str(i), "category": "x", "gold": {"risk": ["review_required"]}} for i in range(4)]
    preds = {"0": "review_required", "1": None, "2": "invalid", "3": "high_risk_indicators"}
    r = classification(cases, preds)
    assert r["n"] == 4 and r["correct"] == 1 and r["invalid_predictions"] == 2
    assert r["confusion"]["review_required"]["invalid"] == 2 and set(r["per_class"]) == set(CLASSES)
