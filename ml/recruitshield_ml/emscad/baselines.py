"""Classical baselines on EMSCAD with validation-only model selection.

Model A: word TF-IDF (1-2 grams) + Logistic Regression (class-balanced).
Model B: word (1-2) + character (3-5, word-boundary) TF-IDF + linear SVM,
         probability-calibrated (sigmoid) with group-aware internal folds.

Hyperparameters and the decision threshold are chosen on the validation split
only. The test split is scored exactly once per model after selection.
Both models are text-only so the same artifact can be served on pasted text.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, confusion_matrix, precision_recall_curve, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from .data import LABEL, REPO, REPORTS_DIR, combined_text

SEED = 2026
GRID_A = [0.25, 1.0, 4.0, 16.0]
GRID_B = [0.05, 0.2, 0.8]


def _text_frame(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"text": combined_text(df).to_numpy()})


def _logreg(C: float) -> LogisticRegression:
    """Inverse regularization C; scikit-learn >= 1.10 renamed it to alpha = 1/C (same objective)."""
    major, minor = (int(x) for x in sklearn.__version__.split(".")[:2])
    reg = {"alpha": 1.0 / C} if (major, minor) >= (1, 10) else {"C": C}
    return LogisticRegression(class_weight="balanced", max_iter=5000, solver="lbfgs", random_state=SEED, **reg)


def model_a(C: float) -> Pipeline:
    return Pipeline([
        ("features", ColumnTransformer([("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=200_000, sublinear_tf=True,
                                                                  strip_accents="unicode"), "text")])),
        ("clf", _logreg(C)),
    ])


def model_b(C: float, cv: Any) -> Pipeline:
    union = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=200_000, sublinear_tf=True, strip_accents="unicode")),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=300_000, sublinear_tf=True)),
    ])
    svm = LinearSVC(C=C, class_weight="balanced", random_state=SEED, max_iter=10_000)
    return Pipeline([
        ("features", ColumnTransformer([("text", union, "text")])),
        ("clf", CalibratedClassifierCV(svm, method="sigmoid", cv=cv)),
    ])


def metrics(y: np.ndarray, p: np.ndarray, thr: float) -> dict:
    pred = (p >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {
        "threshold": round(float(thr), 6),
        "fraud_precision": round(prec, 4), "fraud_recall": round(rec, 4), "fraud_f1": round(f1, 4),
        "pr_auc_average_precision": round(float(average_precision_score(y, p)), 4),
        "roc_auc": round(float(roc_auc_score(y, p)), 4) if len(set(y)) > 1 else None,
        "false_positive_rate": round(fp / (fp + tn), 4) if fp + tn else 0.0,
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "n": int(len(y)), "positives": int(y.sum()),
    }


def best_f1_threshold(y: np.ndarray, p: np.ndarray) -> float:
    prec, rec, thr = precision_recall_curve(y, p)
    f1 = np.where(prec[:-1] + rec[:-1] > 0, 2 * prec[:-1] * rec[:-1] / (prec[:-1] + rec[:-1] + 1e-12), 0)
    return float(thr[int(np.argmax(f1))])


def run(df: pd.DataFrame, assign: pd.DataFrame, dataset_sha256: str, out_dir: Path = REPORTS_DIR / "emscad",
        model_out: Path = REPO / "models" / "baseline", inner_folds: int = 3) -> dict:
    assert (df["job_id"].to_numpy() == assign["job_id"].to_numpy()).all()
    X = _text_frame(df)
    y = df[LABEL].to_numpy()
    tr, va, te = (assign["split"].to_numpy() == s for s in ("train", "validation", "test"))
    groups_tr = assign["group_id"].to_numpy()[tr]
    inner = list(GroupKFold(n_splits=inner_folds).split(np.zeros(tr.sum()), y[tr], groups_tr))

    results: dict[str, Any] = {"dataset_sha256": dataset_sha256, "seed": SEED, "selection": "validation PR-AUC; threshold = max F1 on validation",
                               "test_split_used_for_selection": False, "models": {}}
    fitted = {}
    for name, grid, build in (("A_tfidf_logreg", GRID_A, lambda C: model_a(C)), ("B_word_char_tfidf_calibrated_linear_svm", GRID_B, lambda C: model_b(C, inner))):
        search = []
        for C in grid:
            m = build(C).fit(X[tr], y[tr])
            pv = m.predict_proba(X[va])[:, 1]
            search.append({"C": C, "val_pr_auc": round(float(average_precision_score(y[va], pv)), 4)})
            if search[-1]["val_pr_auc"] >= max(s["val_pr_auc"] for s in search):
                best_model, best_pv, best_C = m, pv, C
        thr = best_f1_threshold(y[va], best_pv)
        pt = best_model.predict_proba(X[te])[:, 1]  # single test evaluation after selection
        results["models"][name] = {"grid_search_on_validation": search, "selected_C": best_C,
                                   "validation": metrics(y[va], best_pv, thr), "test": metrics(y[te], pt, thr)}
        fitted[name] = (best_model, thr)

    chosen = max(results["models"], key=lambda k: results["models"][k]["validation"]["pr_auc_average_precision"])
    results["deployed_model"] = chosen
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "baselines.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    _write_md(results, out_dir / "baselines.md")

    import joblib

    model_out.mkdir(parents=True, exist_ok=True)
    m, thr = fitted[chosen]
    joblib.dump(m, model_out / "model.joblib")
    (model_out / "model_card.json").write_text(json.dumps({
        "name": chosen, "dataset": "EMSCAD", "dataset_sha256": dataset_sha256, "threshold": thr, "input": "text",
        "text_fields": ["text"], "binary_fields": [], "selection": results["selection"],
        "validation": results["models"][chosen]["validation"], "test": results["models"][chosen]["test"],
    }, indent=2), encoding="utf-8")
    return results


def _write_md(r: dict, path: Path) -> None:
    lines = [f"# EMSCAD baselines\n\nDataset SHA-256: `{r['dataset_sha256']}`  \nSelection: {r['selection']}. Test split not used for selection.\n",
             "| model | split | precision | recall | F1 | PR-AUC | ROC-AUC | FPR | TN | FP | FN | TP |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, m in r["models"].items():
        for split in ("validation", "test"):
            x = m[split]
            cm = x["confusion_matrix"]
            lines.append(f"| {name} | {split} | {x['fraud_precision']} | {x['fraud_recall']} | {x['fraud_f1']} | {x['pr_auc_average_precision']} | "
                         f"{x['roc_auc']} | {x['false_positive_rate']} | {cm['tn']} | {cm['fp']} | {cm['fn']} | {cm['tp']} |")
    lines.append(f"\nDeployed to backend: **{r['deployed_model']}** (highest validation PR-AUC).")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def leakage_diagnostic(df: pd.DataFrame, assign: pd.DataFrame, out_dir: Path = REPORTS_DIR / "emscad") -> dict:
    """Grouped vs ordinary random split, same procedure (model A, C chosen on each scheme's own validation,
    threshold max-F1 on validation, test scored once). A large gap indicates the random split leaks
    near-duplicate / same-employer postings across partitions and inflates scores."""
    from sklearn.model_selection import train_test_split

    X = _text_frame(df)
    y = df[LABEL].to_numpy()
    idx = np.arange(len(df))
    tr_r, rest = train_test_split(idx, test_size=0.30, stratify=y, random_state=SEED)
    va_r, te_r = train_test_split(rest, test_size=0.50, stratify=y[rest], random_state=SEED)
    groups = assign["group_id"].to_numpy()
    train_groups = set(groups[tr_r])
    leaked_test = int(sum(groups[i] in train_groups for i in te_r))

    def fit_eval(tr: np.ndarray, va: np.ndarray, te: np.ndarray) -> dict:
        best = None
        for C in GRID_A:
            m = model_a(C).fit(X.iloc[tr], y[tr])
            pv = m.predict_proba(X.iloc[va])[:, 1]
            ap = average_precision_score(y[va], pv)
            if best is None or ap > best[0]:
                best = (ap, C, m, pv)
        assert best is not None
        _, C, m, pv = best
        thr = best_f1_threshold(y[va], pv)
        return {"selected_C": C, "validation": metrics(y[va], pv, thr), "test": metrics(y[te], m.predict_proba(X.iloc[te])[:, 1], thr)}

    sp = assign["split"].to_numpy()
    grouped = fit_eval(np.where(sp == "train")[0], np.where(sp == "validation")[0], np.where(sp == "test")[0])
    random_ = fit_eval(tr_r, va_r, te_r)
    res = {
        "model": "A_tfidf_logreg", "seed": SEED,
        "grouped": grouped, "random": random_,
        "random_test_rows_with_group_mate_in_train": leaked_test, "random_test_rows": int(len(te_r)),
        "delta_test_pr_auc_random_minus_grouped": round(random_["test"]["pr_auc_average_precision"] - grouped["test"]["pr_auc_average_precision"], 4),
        "delta_test_f1_random_minus_grouped": round(random_["test"]["fraud_f1"] - grouped["test"]["fraud_f1"], 4),
        "note": "Each scheme's test split is scored once after selection on that scheme's validation split.",
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "leakage_diagnostic.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    return res
