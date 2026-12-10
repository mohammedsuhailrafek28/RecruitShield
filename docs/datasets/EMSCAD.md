# EMSCAD — acquisition, provenance and licensing

## What it is
Employment Scam Aegean Dataset: 17,880 real job ads (17,014 legitimate, 866 fraudulent) published 2012–2014,
manually annotated, released by the Laboratory of Information & Communication Systems Security, University of the
Aegean. Emails, phone numbers and URLs are masked as `#(EMAIL|PHONE|URL)_Keyed_SHA2#`.
Reference: Vidros, Kolias, Kambourakis, Akoglu, *Automatic Detection of Online Recruitment Frauds:
Characteristics, Methods, and a Public Dataset*, Future Internet 9(1):6, 2017.

## Acquisition status — ACQUIRED 2026-12-11 (see docs/status/PHASE2_STATUS.md). History of the earlier block:
| Source | Result |
|---|---|
| http://emscad.samos.aegean.gr/ (original) | Blocked by the build environment's network allow-list (both cloud workspace and linked-computer shell). Page content retrieved via a web reader: describes the dataset but lists no direct download link or licence text. |
| Kaggle re-distribution (`fake_job_postings.csv`) | Host blocked by the network allow-list; also requires a Kaggle login. |
| Hugging Face mirrors | Host blocked by the network allow-list. |
| Unofficial GitHub copies | Not used: provenance cannot be tied to the original release. |

No EMSCAD metrics exist in this repository. `python -m recruitshield_ml.emscad.run_all` exits with `BLOCKED`.

## Licence
The original page, as retrieved on 2026-12-10, did not state licence terms. Before use, read the terms at the
download source you use and record them with `--license-note`. Cite the paper above in any publication.

## How to complete acquisition (≈2 minutes)
1. Download either `emscad_v1.csv` (original) or `fake_job_postings.csv` (Kaggle re-distribution) in a browser.
2. Register it — this validates the schema, harmonizes both layouts and writes `data/raw/MANIFEST.json` with the
   SHA-256, size, row/label counts and whether they match the published 17,880/866:
   ```
   python -m recruitshield_ml.emscad.data <path-to-csv> --source-url "<url>" --license-note "<terms>"
   ```
3. Run `python -m recruitshield_ml.emscad.run_all`.

## Pipeline design
- **Schema**: title, company_profile, description, requirements, benefits (text); location, department,
  salary_range, employment_type, required_experience, required_education, industry, function (categorical);
  telecommuting, has_company_logo, has_questions (binary); `fraudulent` label.
- **Audit** (`reports/emscad/audit.*`): missingness overall and by class, binary-feature rates by class, exact
  duplicate groups and label conflicts, MinHash near-duplicate description pairs (Jaccard ≥ 0.8) and label
  conflicts, empty descriptions, country distribution, label-quality notes.
- **Splits** (`data/processed/emscad_splits.csv`): union-find groups over exact text duplicates, near-duplicate
  descriptions and identical company profiles (≥ 40 chars); `StratifiedGroupKFold(n_splits=20, shuffle=True,
  random_state=2026)`; 3 folds test (~15%), 3 validation (~15%), 14 train (~70%). Leakage checks (groups, exact
  texts and near-duplicate pairs spanning splits) must all be zero or training is refused.
- **Baselines** (`reports/emscad/baselines.*`): A = word TF-IDF + logistic regression; B = word+char TF-IDF +
  calibrated linear SVM (group-aware inner folds). Regularization chosen by validation PR-AUC; decision threshold
  = max-F1 on validation; test scored once. Reported: fraud precision, recall, F1, PR-AUC, ROC-AUC, false-positive
  rate, confusion matrix, for validation and test.
