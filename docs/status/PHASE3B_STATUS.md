# Phase 3B — Final Dataset Assembly and Training Launch Readiness

Date: 2026-12-11. No enhancement job launched, no training credits spent, frozen benchmarks unchanged, teammate's
frontend untouched, nothing pushed.

## Decision: **GO** for uploading the final dataset and requesting the training estimate. Launch needs your explicit authorisation.

Every dataset gate passes. Before you press Launch, two items need you:
1. read the credit estimate on the dashboard;
2. record which Gemma 3 4B checkpoint (PT or Instruct) the picker uses.

## Input

| | |
|---|---|
| Export | `job_scam_detection_samples.jsonl`, SHA-256 `f97fab22c8f533a87aef49dec972c3c2616a7e69d2aac7689c07e52278ebb3a3` (verified), stored read-only at `data/adaption/enhanced/` |
| Records | 1,120, fields `case_text`, `row_ref`, `enhanced_prompt`, `enhanced_completion`, `persona_injection` |
| Matching | all 1,120 `row_ref`s are unique and exist in Dataset V2; `case_text` is byte-identical to the uploaded original in all 1,120, so every match is independently verified (no ordering used, no ambiguous matches) |
| What Adaption produced | `enhanced_prompt`: a rewrite of the case wrapped in generated task scaffolding (role, task, instructions, required output). `enhanced_completion`: a second, more formal rewrite, which in many rows is a generated assessment (verdicts, red flags, recommendations, even cover letters). `persona_injection`: expert-persona system text. **None of these were used as labels.** |

## Processing (`python -m recruitshield_ml.scenarios.build_final <export>`)

1. **Extract** case content from each field (`scenarios/adaption_extract.py`):
   - drop scaffolding sections and instruction lines;
   - **reject a field outright** if it contains a generated assessment section, conclusion language, judgement labels ("Anomaly", "Discrepancy", "Tactics", "Consistency") or our status vocabulary ("Contradiction", "verified");
   - flatten markdown.
2. **Equivalence checks** on the extracted text: decisive facts, each in its own sentence with its entity anchor; no added facts or requests; non-decisive facts kept; entity anchors kept (salary amount and period, role case-insensitive); numbers and dates; domains and emails; negation polarity per decisive fact; pending agency claims stay pending; webmail stays webmail; no claimed affiliation turned into an asserted one; no persona text; no ids or labels.
3. **Choice:** the prompt-derived text if it passes, otherwise the completion-derived text. A rewrite with word similarity ≥ 0.95 to the original is **not** counted as an enhancement; the original is kept.
4. **Re-attach labels:** labels are recomputed from the original evidence slots; quotes are re-extracted from the accepted text.
5. **Full integrity audit** (Phase 2C audit + Phase 2D extended audit + counterfactual integrity) on the merged set. Any enhanced row it rejects reverts to its original wording, and the set is re-audited.

## Results

| | Rows |
|---|---|
| Matched and decided | 1,120 / 1,120 |
| Passed extraction + equivalence | 142 (122 from `enhanced_prompt`, 20 from `enhanced_completion`) |
| Reverted by the full audit | 17 (14 Phase 2C cleaner flags on "process … offer" style sentences; 1 high risk without a grounded request span; 1 company support not affirmative in the new wording; 1 no-major contradiction) |
| **Final Adaption-enhanced rows** | **125** |
| of which substantially rephrased (similarity < 0.90) | **60** (31 heavy < 0.80, 29 moderate 0.80–0.90) |
| of which lightly edited (0.90–0.95) | 65 |
| Reverted to original wording | 995 of the 1,120 sent, plus the 480 counterfactual-pair rows never sent: 1,475 original-wording rows |

Why the 978 rows rejected at ingest kept their original wording (the prompt field's reason; the completion field was also tried):

| Reason (prompt field) | Rows |
|---|---|
| Near-identical: the prompt only wrapped the original in scaffolding (similarity ≥ 0.95) | 603 |
| Generated conclusions or judgement wording in the case content | 275 |
| Decisive fact removed | 38 |
| Entity, amount, salary period or role lost or altered | 19 |
| Target-leakage words | 18 |
| Fact or request added | 12 |
| Numbers or dates changed | 7 |
| Uncertainty or verification status changed | 4 |
| Non-decisive fact removed / unrecognised structure | 1 / 1 |

For the same rows, the completion field failed mainly on: generated conclusions 574, salary period dropped or entity altered 271, decisive fact removed 67, non-decisive fact removed 28, and added facts 18.

**Unchanged or near-identical text is not counted as an enhancement.**

## Final training artifact

| | |
|---|---|
| File | `dataset_final_train.jsonl` |
| Windows path | `C:\Users\HAIL\Downloads\RecruitShield_phase1\recruitshield\data\scenarios\v2\dataset_final_train.jsonl` |
| SHA-256 | `049031fbf8fcd102870ca0489f5c3582c1f0be39b8835b95ae38438c8983bcdf` (rebuilt twice, identical) |
| Rows | 1,622 = 1,600 Dataset V2 (125 Adaption-enhanced + 1,475 original wording) + 22 reviewed Adaption Invent-a-Dataset legacy rows |
| Classes | high_risk_indicator 499 (30.8 %), no_major_indicators 403 (24.8 %), review_required 400 (24.7 %), unresolved 320 (19.7 %) |
| Schema | `{"instruction", "response"}`, one shared instruction template (`rs-contract-1.1`), every response passes `contract.validate_output` |
| Inputs | observable case material only. 0 persona 6-gram matches, 0 hidden-truth or generator words, 0 markdown residue |
| Size | at most about 4,200 characters (about 1,200 tokens) per example |

**Gates** (`reports/adaption/phase3b/audit_final.json`, `final_build.json`):
- G01–G07 pass: no leakage detected, all quotes grounded, no benchmark overlap.
- 240 of 240 counterfactual pairs valid (162 change the assessment, 78 preserve it), and no row lost.
- Template near-duplicates: 0 (masked Jaccard max 0.39).
- Shortcut probes: irrelevant-text probe 0.268 against a chance level of 0.233. The length-and-format probe stays at 0.381, a known limitation.
- The share of eligible rows enhanced is similar across classes (10–14 %).

**Provenance:** every enhanced row records `adaption_generated: true`, `adaption_step`, `adaption_field`, its similarity to the original, the export SHA-256, and the hash of the original text. Locally generated rows say `adaption_generated: false`. Legacy rows carry the Invent-a-Dataset id.

## Manual semantic review (separate from the automated checks)

Three rounds: 21, then 48, then 48 rows, always the 12 most-rephrased accepted rows per class (`reports/adaption/phase3b/manual_review.json`).

- **Round 1:** found judgement field labels (Salary Anomaly, Salary Discrepancy, Verification Discrepancies, Urgency Tactics, Advert Consistency). The filter was tightened.
- **Round 2:** found a "Contradiction:" label (our own label vocabulary) and one claimed affiliation turned into an asserted one ("representing …"). The filter and a new check were added.
- **Final round, 12 per class:** labels follow from the evidence in all 48; no added or removed facts; amounts, dates, domains, negations, claims and pending confirmations preserved.

## Training configuration (unchanged recipe)

`configs/adaption/autoscientist_recipe_2026-12-11.json`:
- Gemma 3 4B, SFT, LoRA, 4 epochs, batch size max, learning rate 5e-5;
- rank 32, alpha 64, dropout 0, all 7 projection modules;
- cosine schedule (min LR ratio 0.1, 0.5 cycles), warmup 0.03, grad norm 1, weight decay 0.01;
- 5 evaluations, train_on_inputs false, no augmentation.

There is no documented technical reason to change it. The dataset meets the SFT minimum (1,000 effective rows), and the longest example (about 1,200 tokens) is far below the model context.

## Exact next Adaption actions

1. **Dashboard:** confirm the credit balance (expected 1,638).
2. **Datasets → Upload:** upload `C:\Users\HAIL\Downloads\RecruitShield_phase1\recruitshield\data\scenarios\v2\dataset_final_train.jsonl`. Name it `recruitshield-final-v2-049031fb`.
   - Column mapping: **prompt ← `instruction`**, **completion ← `response`**. Leave context, reasoning trace, chosen and rejected unmapped.
   - Processing: raw / no adaptation (do **not** run Adapt again).
3. **Check the upload:** the row count shows 1,622, and the previews show the instruction starting "You assess recruitment cases for fraud risk…" and a JSON response.
4. **AutoScientist → New run** on that dataset. Re-enter the recipe exactly as above. Select **Gemma 3 4B**, and write down whether it says *pt* (pretrained) or *Instruct*. Set augmentation to 0 and 0.
5. **Read the estimate.** Do not launch until you have authorised the amount.
6. **After launch:** record the run id. When it finishes, download the checkpoint archive, then run `scripts\verify_checkpoint.py <archive>` and `scripts\gpu_check.ps1 -LoadModel -Adapter <dir>`. The evaluation runs on the frozen RECRUIT-BENCH v1 with the identical contract for the base model and the adapter.

## Tests

- Backend: **163 passed**.
- ML: **79 passed**. New: 11 extraction and equivalence tests, including invariants run on the real export; ingest tests updated for the near-identical rule.
- ruff and mypy clean.

## Remaining blockers

1. Your authorisation of the training estimate.
2. Recording the base model id (PT vs Instruct) from the picker.
3. After training: checkpoint verification, GPU run on your machine, and frozen-benchmark evaluation. All trained-model results remain **pending**.
