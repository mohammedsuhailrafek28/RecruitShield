"""EMSCAD data audit: missingness, duplicates, imbalance and label-quality checks."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ..dedup import near_duplicate_pairs, norm
from .data import BINARY_FIELDS, CATEGORICAL_FIELDS, LABEL, REPORTS_DIR, TEXT_FIELDS, combined_text


def audit(df: pd.DataFrame, dataset_sha256: str) -> dict:
    text = combined_text(df)
    normed = text.map(norm)
    exact_groups = normed[normed.duplicated(keep=False)].groupby(normed).groups
    exact_conflict = sum(1 for idx in exact_groups.values() if df.loc[list(idx), LABEL].nunique() > 1)
    desc = df["description"].fillna("").tolist()
    pairs = near_duplicate_pairs(desc, threshold=0.8)
    near_conflict = sum(1 for i, j, _ in pairs if df[LABEL].iat[i] != df[LABEL].iat[j])
    pos = int(df[LABEL].sum())
    fraud = df[df[LABEL] == 1]
    legit = df[df[LABEL] == 0]
    missing = {c: round(float(df[c].isna().mean()), 4) for c in TEXT_FIELDS + CATEGORICAL_FIELDS + BINARY_FIELDS if c in df.columns}
    missing_by_class = {
        c: {"fraudulent": round(float(fraud[c].isna().mean()), 4), "legitimate": round(float(legit[c].isna().mean()), 4)}
        for c in TEXT_FIELDS + ["salary_range", "department"] if c in df.columns
    }
    binary_rates = {c: {"fraudulent": round(float(fraud[c].mean()), 4), "legitimate": round(float(legit[c].mean()), 4)}
                    for c in BINARY_FIELDS if c in df.columns}
    countries = df["location"].fillna("").str.split(",").str[0].str.strip().replace("", "UNKNOWN")
    report = {
        "dataset_sha256": dataset_sha256,
        "rows": int(len(df)),
        "class_balance": {"fraudulent": pos, "legitimate": int(len(df) - pos), "positive_rate": round(pos / len(df), 4)},
        "missing_rate": missing,
        "missing_rate_by_class": missing_by_class,
        "binary_feature_rates_by_class": binary_rates,
        "duplicates": {
            "exact_duplicate_rows_combined_text": int(normed.duplicated(keep=False).sum()),
            "exact_duplicate_groups": len(exact_groups),
            "exact_groups_with_conflicting_labels": exact_conflict,
            "near_duplicate_description_pairs_jaccard_ge_0_8": len(pairs),
            "near_duplicate_pairs_with_conflicting_labels": near_conflict,
            "empty_description_rows": int((df["description"].fillna("").str.strip() == "").sum()),
        },
        "top_countries": countries.value_counts().head(10).to_dict(),
        "label_quality_notes": [
            "Labels are the dataset authors' manual annotations; no independent re-annotation was performed here.",
            "Conflicting labels among exact/near duplicates indicate label noise or template reuse and are reported above.",
            "Strong missingness asymmetries (e.g. company_profile, has_company_logo) are shortcut features that may not transfer to other platforms.",
            "Postings date from 2012-2014 and are predominantly US-based; transfer to Indian recruitment is untested.",
        ],
    }
    return report


def write(report: dict, out_dir: Path = REPORTS_DIR / "emscad") -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = [f"# EMSCAD audit\n\nDataset SHA-256: `{report['dataset_sha256']}`  \nRows: {report['rows']}\n",
             "## Class balance\n", "```json", json.dumps(report["class_balance"], indent=2), "```\n",
             "## Duplicates\n", "```json", json.dumps(report["duplicates"], indent=2), "```\n",
             "## Missingness by class\n", "| field | fraudulent | legitimate |", "|---|---|---|"]
    lines += [f"| {k} | {v['fraudulent']} | {v['legitimate']} |" for k, v in report["missing_rate_by_class"].items()]
    lines += ["\n## Label-quality notes\n"] + [f"- {n}" for n in report["label_quality_notes"]]
    (out_dir / "audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
