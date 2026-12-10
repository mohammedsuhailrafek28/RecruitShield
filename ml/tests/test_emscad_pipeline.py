"""Pipeline mechanics on a small SYNTHETIC fixture (fictional rows, random vocabulary).

These tests exercise loading, grouping, leakage checks and baseline plumbing.
Their numbers are meaningless and are never reported as EMSCAD results.
"""

from __future__ import annotations

import json
import random

import numpy as np
import pandas as pd
import pytest

from recruitshield_ml.dedup import near_duplicate_pairs
from recruitshield_ml.emscad import baselines, splits
from recruitshield_ml.emscad.data import load

LEGIT = "analytics reporting engineering design operations finance marketing logistics support product research quality".split()
FRAUD = "earn weekly home typing deposit urgent wire easy cash guaranteed bonus instant".split()


def fixture_csv(tmp_path, original_layout: bool = False):
    rng = random.Random(7)
    rows = []
    profiles = [" ".join(rng.choice(LEGIT) for _ in range(15)) for _ in range(30)]
    for i in range(400):
        fraud = i % 8 == 0
        vocab = FRAUD + LEGIT[:3] if fraud else LEGIT
        desc = " ".join(rng.choice(vocab) for _ in range(40)) + f" ref{i}"
        rows.append({"title": rng.choice(["analyst", "engineer", "agent"]), "company_profile": "" if fraud else profiles[i % 30],
                     "description": desc, "requirements": "", "benefits": "", "location": "US, NY, New York",
                     "telecommuting": "t" if fraud else "f", "company_logo": "f" if fraud else "t", "questions": "f",
                     "fraudulent": "t" if fraud else "f"})
    # near-duplicate copies of the first 10 descriptions (one token changed)
    for i in range(10):
        r = dict(rows[i])
        r["description"] = r["description"].rsplit(" ", 1)[0] + " copy"
        rows.append(r)
    df = pd.DataFrame(rows)
    if not original_layout:
        df = df.rename(columns={"company_logo": "has_company_logo", "questions": "has_questions"})
        for c in ("telecommuting", "has_company_logo", "has_questions", "fraudulent"):
            df[c] = (df[c] == "t").astype(int)
        df.insert(0, "job_id", range(1, len(df) + 1))
    p = tmp_path / "fixture.csv"
    df.to_csv(p, index=False)
    return p


@pytest.mark.parametrize("original", [True, False])
def test_load_harmonizes_both_layouts(tmp_path, original):
    df = load(fixture_csv(tmp_path, original))
    assert {"job_id", "has_company_logo", "has_questions"} <= set(df.columns)
    assert set(df["fraudulent"].unique()) == {0, 1}


def test_load_rejects_non_emscad(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError):
        load(p)


def test_near_duplicates_detected():
    base = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau upsilon phi chi"
    pairs = near_duplicate_pairs([base, base + " psi", "completely different text " * 8])
    assert [(i, j) for i, j, _ in pairs] == [(0, 1)]


def test_grouped_splits_are_leakage_free_and_deterministic(tmp_path):
    df = load(fixture_csv(tmp_path))
    a1, r1 = splits.make_splits(df)
    a2, _ = splits.make_splits(df)
    assert (a1["split"] == a2["split"]).all()
    assert r1["leakage_checks"]["passed"]
    assert r1["grouping"]["near_duplicate_links"] >= 10
    assert r1["grouping"]["company_profile_links"] > 0
    for i in range(10):  # each copy lands with its original
        assert a1["split"].iat[i] == a1["split"].iat[400 + i]
    assert set(r1["splits"]) == {"train", "validation", "test"}


def test_baselines_select_on_validation_only(tmp_path):
    df = load(fixture_csv(tmp_path))
    assign, _ = splits.make_splits(df)
    res = baselines.run(df, assign, "fixture", out_dir=tmp_path / "rep", model_out=tmp_path / "model")
    assert res["test_split_used_for_selection"] is False
    for m in res["models"].values():
        for split in ("validation", "test"):
            x = m[split]
            assert {"fraud_precision", "fraud_recall", "fraud_f1", "pr_auc_average_precision", "false_positive_rate", "confusion_matrix"} <= set(x)
        assert m["validation"]["threshold"] == m["test"]["threshold"]  # threshold fixed from validation
    card = json.loads((tmp_path / "model" / "model_card.json").read_text())
    assert card["input"] == "text" and (tmp_path / "model" / "model.joblib").exists()


def test_metrics_math():
    y = np.array([0, 0, 1, 1])
    p = np.array([0.1, 0.6, 0.4, 0.9])
    m = baselines.metrics(y, p, 0.5)
    assert m["confusion_matrix"] == {"tn": 1, "fp": 1, "fn": 1, "tp": 1}
    assert m["fraud_precision"] == 0.5 and m["false_positive_rate"] == 0.5


def test_backend_serves_trained_artifact_with_labelled_channel(tmp_path, monkeypatch):
    from recruitshield.ml import baseline as served

    df = load(fixture_csv(tmp_path))
    assign, _ = splits.make_splits(df)
    baselines.run(df, assign, "fixture", out_dir=tmp_path / "rep", model_out=tmp_path / "model")
    monkeypatch.setenv("RECRUITSHIELD_BASELINE_DIR", str(tmp_path / "model"))
    served._load.cache_clear()
    out = served.predict("earn weekly home typing deposit urgent wire easy cash")
    served._load.cache_clear()
    assert out.available and out.inference_mode == "baseline_ml" and 0.0 <= out.score <= 1.0
    assert any("not used to decide" in w for w in out.warnings)


def test_leakage_diagnostic_runs(tmp_path):
    df = load(fixture_csv(tmp_path))
    assign, _ = splits.make_splits(df)
    d = baselines.leakage_diagnostic(df, assign, out_dir=tmp_path)
    assert {"grouped", "random", "delta_test_pr_auc_random_minus_grouped"} <= set(d)
    assert d["random_test_rows_with_group_mate_in_train"] >= 0
