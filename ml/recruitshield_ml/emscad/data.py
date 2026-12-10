"""EMSCAD loading, schema harmonization and provenance manifest.

Two published layouts are accepted:
  * the University of the Aegean original (emscad_v1.csv; boolean columns as 't'/'f',
    ``company_logo`` / ``questions``),
  * the widely used Kaggle re-distribution ``fake_job_postings.csv`` (``job_id``,
    ``has_company_logo``, ``has_questions``, 0/1 labels).
Nothing is downloaded automatically: see docs/datasets/EMSCAD.md.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[3]
RAW_DIR = REPO / "data" / "raw"
PROCESSED_DIR = REPO / "data" / "processed"
REPORTS_DIR = REPO / "reports"
MANIFEST = RAW_DIR / "MANIFEST.json"

TEXT_FIELDS = ["title", "company_profile", "description", "requirements", "benefits"]
CATEGORICAL_FIELDS = ["location", "department", "salary_range", "employment_type", "required_experience",
                      "required_education", "industry", "function"]
BINARY_FIELDS = ["telecommuting", "has_company_logo", "has_questions"]
LABEL = "fraudulent"
RENAME = {"company_logo": "has_company_logo", "questions": "has_questions"}
REQUIRED = set(TEXT_FIELDS) | {LABEL}

EXPECTED_ROWS = 17_880
EXPECTED_POSITIVES = 866


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _to01(s: pd.Series) -> pd.Series:
    m = {"t": 1, "f": 0, "true": 1, "false": 0, "1": 1, "0": 0, "yes": 1, "no": 0}
    return s.astype(str).str.strip().str.lower().map(m)


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""], encoding="utf-8", on_bad_lines="error")
    df.columns = [c.strip().lower() for c in df.columns]
    df = df.rename(columns=RENAME)
    missing = REQUIRED - set(df.columns)
    if missing:
        raise ValueError(f"Not an EMSCAD-compatible file; missing columns: {sorted(missing)}")
    if "job_id" not in df.columns:
        df.insert(0, "job_id", [str(i + 1) for i in range(len(df))])
    df[LABEL] = _to01(df[LABEL])
    if df[LABEL].isna().any():
        bad = int(df[LABEL].isna().sum())
        raise ValueError(f"{bad} rows have an unparseable '{LABEL}' label")
    df[LABEL] = df[LABEL].astype(int)
    for c in BINARY_FIELDS:
        if c in df.columns:
            df[c] = _to01(df[c]).fillna(0).astype(int)
    for c in TEXT_FIELDS + CATEGORICAL_FIELDS:
        if c not in df.columns:
            df[c] = pd.NA
    return df


def combined_text(df: pd.DataFrame) -> pd.Series:
    return df[TEXT_FIELDS].fillna("").agg(" \n ".join, axis=1)


def register(src: Path, source_url: str, license_note: str, retrieved_by: str = "manual") -> dict:
    """Validate a user-supplied EMSCAD file and write a provenance manifest (no network)."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    dest = RAW_DIR / src.name
    if src.resolve() != dest.resolve():
        dest.write_bytes(src.read_bytes())
    df = load(dest)
    manifest = {
        "dataset": "EMSCAD (Employment Scam Aegean Dataset)",
        "file": dest.name,
        "sha256": sha256_file(dest),
        "bytes": dest.stat().st_size,
        "rows": int(len(df)),
        "positives": int(df[LABEL].sum()),
        "columns": list(df.columns),
        "matches_published_counts": bool(len(df) == EXPECTED_ROWS and int(df[LABEL].sum()) == EXPECTED_POSITIVES),
        "published_counts": {"rows": EXPECTED_ROWS, "fraudulent": EXPECTED_POSITIVES,
                             "reference": "Vidros et al., Future Internet 9(1):6, 2017; http://emscad.samos.aegean.gr/"},
        "source_url": source_url,
        "license_note": license_note,
        "retrieved_by": retrieved_by,
        "registered_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def locate() -> Path | None:
    if MANIFEST.exists():
        m = json.loads(MANIFEST.read_text(encoding="utf-8"))
        p = RAW_DIR / m["file"]
        if p.exists() and sha256_file(p) == m["sha256"]:
            return p
        raise RuntimeError("data/raw/MANIFEST.json hash does not match the file on disk; re-register the dataset.")
    return None


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Register a manually downloaded EMSCAD CSV (computes hashes, validates schema).")
    ap.add_argument("csv", type=Path)
    ap.add_argument("--source-url", required=True, help="Where you downloaded it from")
    ap.add_argument("--license-note", required=True, help="Licence/terms as stated at the source")
    a = ap.parse_args()
    print(json.dumps(register(a.csv, a.source_url, a.license_note), indent=2))
