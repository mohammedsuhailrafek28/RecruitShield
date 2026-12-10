"""Leakage-resistant, deterministic train/validation/test partitions.

Rows are first merged into groups (union-find) when they share:
  * identical normalized combined text,
  * near-duplicate descriptions (MinHash-LSH, verified Jaccard >= 0.8),
  * an identical non-trivial company profile (same employer/template).
Groups are then assigned to splits with StratifiedGroupKFold so that no group
spans two partitions and the fraud rate is approximately preserved.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

from ..dedup import UnionFind, near_duplicate_pairs, norm
from .data import LABEL, PROCESSED_DIR, combined_text

SEED = 2026
N_FOLDS = 20  # 3 folds test (15%), 3 folds validation (15%), 14 folds train (70%)
TEST_FOLDS, VAL_FOLDS = {0, 1, 2}, {3, 4, 5}
MIN_PROFILE_CHARS = 40


def build_groups(df: pd.DataFrame) -> tuple[np.ndarray, dict]:
    n = len(df)
    uf = UnionFind(n)
    stats = {"exact_text_links": 0, "near_duplicate_links": 0, "company_profile_links": 0}
    first: dict[str, int] = {}
    for i, t in enumerate(combined_text(df).map(norm)):
        if t in first:
            uf.union(first[t], i)
            stats["exact_text_links"] += 1
        else:
            first[t] = i
    for i, j, _ in near_duplicate_pairs(df["description"].fillna("").tolist(), threshold=0.8):
        uf.union(i, j)
        stats["near_duplicate_links"] += 1
    prof_first: dict[str, int] = {}
    for i, p in enumerate(df["company_profile"].fillna("").map(norm)):
        if len(p) < MIN_PROFILE_CHARS:
            continue
        if p in prof_first:
            uf.union(prof_first[p], i)
            stats["company_profile_links"] += 1
        else:
            prof_first[p] = i
    roots = np.array([uf.find(i) for i in range(n)])
    _, groups = np.unique(roots, return_inverse=True)
    sizes = np.bincount(groups)
    stats.update({"groups": int(np.max(groups)) + 1, "largest_group": int(np.max(sizes)), "singleton_groups": int(np.sum(sizes == 1))})
    return groups, stats


def make_splits(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    groups, gstats = build_groups(df)
    y = df[LABEL].to_numpy()
    fold = np.full(len(df), -1)
    sgkf = StratifiedGroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
    for k, (_, idx) in enumerate(sgkf.split(np.zeros(len(df)), y, groups)):
        fold[idx] = k
    split = np.where(np.isin(fold, list(TEST_FOLDS)), "test", np.where(np.isin(fold, list(VAL_FOLDS)), "validation", "train"))
    out = pd.DataFrame({"job_id": df["job_id"].to_numpy(), "group_id": groups, "split": split, LABEL: y})
    report: dict[str, Any] = {"seed": SEED, "grouping": gstats, "splits": {}}
    for s in ("train", "validation", "test"):
        part = out[out.split == s]
        report["splits"][s] = {"rows": int(len(part)), "fraudulent": int(part[LABEL].sum()),
                               "positive_rate": round(float(part[LABEL].mean()), 4), "groups": int(part.group_id.nunique())}
    report["leakage_checks"] = leakage_checks(df, out)
    return out, report


def leakage_checks(df: pd.DataFrame, assign: pd.DataFrame) -> dict:
    cross_groups = int((assign.groupby("group_id")["split"].nunique() > 1).sum())
    text = combined_text(df).map(norm)
    t2s = pd.DataFrame({"t": text, "s": assign["split"].to_numpy()}).groupby("t")["s"].nunique()
    exact_cross = int((t2s > 1).sum())
    pairs = near_duplicate_pairs(df["description"].fillna("").tolist(), threshold=0.8)
    s = assign["split"].to_numpy()
    near_cross = sum(1 for i, j, _ in pairs if s[i] != s[j])
    return {"groups_spanning_splits": cross_groups, "exact_texts_spanning_splits": exact_cross,
            "near_duplicate_pairs_spanning_splits": near_cross, "passed": cross_groups == 0 and exact_cross == 0 and near_cross == 0}


def write(assign: pd.DataFrame, report: dict, out_dir: Path = PROCESSED_DIR) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    assign.to_csv(out_dir / "emscad_splits.csv", index=False)
    (out_dir / "emscad_splits_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
