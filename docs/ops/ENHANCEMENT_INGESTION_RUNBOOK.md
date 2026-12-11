# Adaption enhancement ingestion runbook

Status: the pipeline is ready and tested; the real export has **not** arrived. No enhanced dataset has been fabricated.
Tests and dry runs used hand-made fixtures, created only inside tests or in a throwaway copy, and never presented as Adaption output.

## When the enhancement finishes

1. In Adaption, download the adapted dataset, preferably as **JSONL** (CSV also works; Parquet needs `pip install pyarrow`). Save it as `data\adaption\enhanced\adaption_enhanced_export.jsonl`, and keep the file Adaption gave you unchanged.
2. Record its hash: `certutil -hashfile data\adaption\enhanced\adaption_enhanced_export.jsonl SHA256`
3. Build the final training file (one command, about 30–60 s):

```
.venv\Scripts\python -m recruitshield_ml.scenarios.build_final data\adaption\enhanced\adaption_enhanced_export.jsonl
```

   Exit code 0 means every gate passed and `data\scenarios\v2\dataset_final_train.jsonl` was written. Exit code 1 means no file was written; read `reports\adaption\phase3b\final_build.json`.
4. Re-run the tests, then commit the reports: `scripts\check.ps1`, then `git add reports\adaption && git commit`.
5. Read 12 enhanced rows per category by hand before training, and record the review in the status report.

## What the pipeline does (and refuses)

| Requirement | Implementation |
|---|---|
| Match every row to its original | `row_ref` first, cross-checked against `original_prompt` when present, otherwise against the entity anchors; exact `original_prompt` text when there is no `row_ref` |
| Never rely on row order | matching is by identifier only (tested with reversed and shuffled rows) |
| Reject ambiguous matches | duplicate refs with different text, ref/text disagreement, unknown refs, unverifiable refs and rows with no identifier are all rejected |
| Possible schema and column changes | JSONL, JSON (list or `{data: [...]}`), CSV, Parquet; nested fields flattened; enhanced text from `enhanced_prompt`, `prompt_enhanced`, `adapted_prompt`, `rephrased_prompt`, `enhanced_case_text`, `new_prompt`, or in-place `case_text`/`prompt` next to an `original_*` column |
| Ignore generated completion labels | completion, response and label columns are never read; labels are recomputed from the original evidence slots |
| Facts unchanged | every decisive fact keeps its own sentence with its entity anchor (bipartite matching); no new decisive fact or request; non-decisive facts kept (messaging switch, urgency, copied listings, high salary); entity anchors kept (company, recruiter, domains, agency, amount, role, salary) |
| Evidence spans only from real text | quotes are re-extracted from the enhanced text, then re-checked by the full audit |
| Metadata-injection leakage | ids (`rsv2-…`, `row_ref`, `example_id`), field and label names, braces, and the full label vocabulary are all rejected |
| 240 counterfactual pairs | pair rows are never replaced; a pair row in the download is rejected; the final build checks that 240 valid pairs remain |
| Failed enhancement | the original row is kept; the build checks that no row is lost |
| Family grouping and provenance | `family_id` kept; enhanced rows get `adaption_generated: true`, the Adaption step, and the hash of the original text |
| Full integrity audit | the Phase 2C audit plus the extended Phase 2D audit (leakage, grounding, benchmark overlap, near-duplicates, shortcut probes, counterfactual integrity) on the merged set |

**Not enforced:** neutral job-detail sentences and style sentences (company-profile size, hiring timeline wording) may be dropped by the rephrase without rejection, because they carry no label-relevant fact.

## Verification of the pipeline (cloud workspace, throwaway copy)

| Run | Result |
|---|---|
| Meaning-preserving fixture (1,120 rows, shuffled, completions with wrong labels) | 1,060 accepted (60 unchanged texts kept as originals), all gates pass, 240 pairs, 1,622 rows, no row lost, 32 s |
| Lossy fixture (second line deleted in every row) | 941 accepted; every row that lost a decisive, non-decisive or anchored fact rejected and its original kept; all gates pass |
| Checker on unmodified V2 rows | 0 false alarms in 1,600 rows |
| Deletion detection | 3,983 of 3,993 decisive-sentence deletions and 2,657 of 2,657 non-decisive-fact deletions caught |
| Injection detection | 518 of 518 appended decisive facts caught |

## If the enhancement fails or is very lossy

Train on `dataset_v2_train_with_legacy.jsonl` (1,622 rows, every gate passed in Phase 2D). In that case, state truthfully that Adaption's contribution to the data was the 22 reviewed legacy rows and the (failed) enhancement attempt. Never relabel local rows as Adaption output. Training itself still uses Adaption AutoScientist (`docs/ops/KNIGHTFALL.md`).
