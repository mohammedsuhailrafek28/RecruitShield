# Phase 2D — Controlled Dataset Engineering

Date: 2026-12-11. No paid jobs were launched, no credits were spent, frozen benchmarks were not modified, nothing was pushed, and no GPU inference was run.

## Outcome

**Dataset V2 passes every automated gate (G01–G08). G09 (Adaption workflow) and G10 (quote, model identity, deployment) are
pending on actions that need your authorisation.** Training is therefore not yet ready to launch. The next step is the
Adaption enhancement run and a cost estimate, not training.

Passing automated checks does not show that a model trained on this data will generalise, or that every label is
semantically right. The data is synthetic and template-based, and real recruitment cases contain evidence types it does
not model.

| | |
|---|---|
| Canonical seed JSONL | `data/scenarios/v2/dataset_v2_train.jsonl`: 1,600 rows, `instruction`/`response` only (sha256 `068fb7bc…8e3c`) |
| With reviewed legacy rows | `dataset_v2_train_with_legacy.jsonl`: 1,622 rows (gitignored, because it holds Adaption-export text) |
| Classes | high_risk_indicator 480 (30%), review_required 400 (25%), no_major_indicators 400 (25%), unresolved 320 (20%) |
| Counterfactual pairs | 240 validated: 162 change the assessment, 78 change an irrelevant variable and keep it |
| Families | 1,360 (at most 2 rows per family, only for pairs) |
| Provenance | 1,600 locally generated (`adaption_generated: false`), 22 Adaption legacy rows (`adaption_generated: true`), 0 Adaption-enhanced (pending) |

## What was built

| Deliverable | Location |
|---|---|
| Declarative scenario schema | `ml/recruitshield_ml/scenarios/schema.py`, `docs/datasets/SCENARIO_SCHEMA.md` |
| Label policy | `scenarios/policy.py`, `docs/datasets/LABEL_POLICY.md` (rules R1–R4, principles P0–P5, limitations) |
| Controlled generator | `scenarios/generate.py` + `render.py`. Deterministic: same SHA-256 under different `PYTHONHASHSEED` values |
| Extended audit | `scenarios/audit_v2.py` (runs the Phase 2C audit unchanged on every row, plus the checks below) |
| Adaption enhancement brief | `docs/adaption/ENHANCEMENT_BRIEF.md`, `scenarios/enhancement.py`, upload file `adaption_enhance_upload.jsonl` (1,120 rows) |
| Category fallback prompts | `docs/adaption/invent_briefs/` (common rules plus one brief per category) |
| Reports | `reports/adaption/phase2d/`: `audit_v2.json` (audit and distribution), `counterfactual_integrity.json`, `provenance_manifest.json`, `gates.json`, `legacy_reassessment.json` |
| Checkpoint verifier | `scripts/verify_checkpoint.py` |

## Audit results (automated)

Phase 2C audit on V2: **1,600 of 1,600 accepted**. The cleaner removed no text from any row, and the Phase 2C label
mapping agrees with the policy labels on every row. These are two independent implementations.

Extended checks, all with 0 retained failures:
- schema and contract validity;
- labels recomputed from the slots;
- every quote verbatim in the input;
- every non-unresolved dimension quoted from its own evidence sentence;
- leakage vocabulary (answer words, hidden-truth words, generator ids, markup);
- benchmark sentence, 8-gram and entity-name overlap with RECRUIT-BENCH v1 and the dev cases (read only for exclusion);
- template near-duplicates across families (entity-masked 5-shingle Jaccard: median best match 0.24, max 0.43, 0 pairs ≥ 0.8; 675 distinct template sentences);
- counterfactual validity.

Shortcut analysis:

| Probe | Result | Reading |
|---|---|---|
| Classifier on text the policy calls irrelevant (grouped CV) | macro-F1 0.263 vs 0.244 with permuted labels | about chance |
| Classifier on length + format only | macro-F1 **0.398** (chance ≈ 0.25) | **limitation**: cases with more reported checks are longer |
| Irrelevant variables vs label (one row per family, permutation test) | all Cramér's V ≤ 0.11; lowest p: country 0.024, salary 0.015 (2,000 permutations) | not significant after Bonferroni (0.0042); no generating mechanism found |
| Tokens with ≥ 90% class purity | registration, card, fee, passport, scans, training, joining, access, id, their, so | the first nine are request wording (decisive by policy); "their" and "so" come from request templates (minor template signal) |

On the length shortcut: padding cases toward a fixed length was tried and rejected. It lowered the length probe (0.39 → 0.34)
but made the number of neutral sentences predictive of the label (irrelevant-text probe 0.33 against chance 0.22). Adaption
rephrasing is expected to vary length; this probe should be rerun after enhancement.

## Counterfactual integrity

240 of 240 pairs are valid. Every pair:
- changes exactly one variable (observable slot or context);
- keeps entities and hidden truth identical;
- differs in exactly one sentence, with all unchanged facts worded identically;
- has labels equal to the policy for both members;
- never changes the assessment when only an irrelevant variable (context, communication, sources) changed.

The changed variables are spread over 13 kinds: vacancy 34, authorization 33, company 31, credential 24, financial 17,
identity 17, company policy 15, company profile 16, hiring speed 12, sources 11, writing 11, communication 10, salary 9.

## Manual review (reported separately from the automated checks)

Two rounds, drawn with fixed seeds: round 1 read 6 rows per category (24 rows) from an earlier generation; round 2 read 12
per category (48 rows) from the final dataset, 72 rows in total. All labels in both rounds were consistent with the policy. The review found problems the automated checks could not see, and all were fixed before the final run:

| Issue found | Fix |
|---|---|
| Rendering contradictions: "formal" and "informal" writing in one case; "only place the advert appears" next to "copies on several boards"; "no other trace of this opening" next to an HR-confirmed mandate | removed the overlapping communication value; copy-aware vacancy wording; neutral third-party wording |
| Channel and format incoherence (phone call shown as a quoted written message; "moved to a messaging app" when already on one) | schema constraint; channel-neutral wording |
| Stage incoherence (offer-stage "same day" phrasing at interview scheduling; an interview-booking fee after an offer) | stage-aware timing and fee wording |
| Recruiter appearing without introduction at the posting stage | posting intros name the contact |
| Agency confirmation sentences slipped in unverified identity claims; agency recruiters could never be verified | new identity value `agency_confirms_employee`; mandate sentences separated from identity claims |
| A company lookalike domain marked an *agency* recruiter's identity as contradicted (overreach) | combination made invalid |
| Policy gap: an agency recruiter with an unconfirmed mandate was labelled no_major_indicators | P5 added (mandate needed for agency recruiters) |

Residual cosmetic issues that were not fixed: job titles from EMSCAD do not always match the invented company's sector
(e.g. "Police Officer" at a health-services company), and the recruiter is sometimes named before being introduced.

**Caveat on method.** The generator's wording was iterated against the audit's heuristics. Some of those changes only made
true statements easier for the heuristics to recognise (for example "lists" instead of "shows"). This partly teaches the data to
the test, and is why the manual review is reported separately and should be repeated after Adaption enhancement.

## Phase 2C rule correction

The Phase 2C rule that rejects `no_major_indicators` when the input contains a demand searched the **whole text** for bare
words ("fee", "charge", "bank", "Financial", "passport"). That rejected lawful cases such as "recruitment is free of charge",
"the employer covers its cost", and job titles containing "Financial". It would have pushed every lawful hard negative out of
the no_major class. The rule now works **per sentence**, skipping only a narrow list of explicitly lawful constructions.
Dropping the word search entirely was tried first and rejected: it re-admitted rfa-0897, which contains a $200 crypto
"background check processing fee".

Effect on the original export: 197 → 200 accepted. The 3 additions (rfa-0104, rfa-0506-B, rfa-0630-B) each state that no
payment is required or that a paid service is optional. The committed Phase 2C reports are left as they were; the rerun is
recorded here.

## P1: original accepted rows

Reassessed with policy proxies (`scenarios/legacy.py`):
- 200 in, 152 valid automatically. Rejections: 31 leakage, 16 high risk without an observable demand, 3 no_major with a missing or failed check, 1 review without a failed check.
- High-risk rows capped at 24 (5% of the class target), picked one per scenario family.
- **Every** row past the cap was read: 8 of 30 were rejected by hand. Examples: identity "verified via LinkedIn"; company "supported" because "email domain is registered to a third party" (a Phase 2C heuristic misread of "registered"); character names from a comic-book franchise.
- **22 retained** (19 high risk, 3 no_major). Unreviewed rows were not used to backfill.

This means about a quarter of the rows that passed Phase 2C's automated checks were wrong on reading. Phase 2C's
acceptance counts overstate quality.

## Adaption investigation (P0)

Documented in SDK 0.21.0 `datasets.adapt`:
- prompt rephrasing (`recipe_specification.recipes.prompt_rephrase`);
- row count unchanged without expansion;
- `estimate=true` quotes;
- downloads with `enhanced_*` and `original_*` columns.

**Not documented:** that facts, labels, ids, counterfactual relations or provenance are preserved. The blueprint controls
completions, not rephrasing. So label-preserving transformation is **not** a platform capability. RecruitShield enforces it
locally instead:
- only the case text is uploaded;
- pairs stay local;
- labels are recomputed from unchanged slots;
- each rephrased row must keep every decisive fact in its own sentence with its entity anchor, add no new fact or request, and pass the full audit again.

Checker validation:

| Test | Result |
|---|---|
| False alarms on unmodified text | 0 of 1,600 |
| Decisive-sentence deletions caught | 3,983 of 3,993 |
| Injected decisive facts caught | 518 of 518 |

If rephrasing turns out lossy, the category-specific Invent-a-Dataset briefs are the fallback. No Adaption output was
produced in this phase, and nothing locally generated is labelled as Adaption output.

## Training acceptance gates

| Gate | Status | Evidence |
|---|---|---|
| G01 ≥ 1,000 usable (target 1,600) | PASS | 1,600 (1,622 with legacy) |
| G02 every class ≥ 15% | PASS | 20–30% each (19.7–30.8% with legacy) |
| G03 canonical schema | PASS | `contract.validate_output` on every row |
| G04 no detected leakage | PASS | leakage vocabulary, cleaner removal, hidden-truth words: 0 |
| G05 quotes grounded | PASS | every span verbatim in its input |
| G06 validated single-variable pairs | PASS | 240 (≥ 200 required) |
| G07 no frozen-benchmark overlap | PASS | sentence, 8-gram and entity-name checks: 0 |
| G08 original export and provenance preserved | PASS | sha256 `23fd8fc7…6a5d` unchanged; `provenance_manifest.json` |
| G09 meaningful Adaption preparation | **PENDING** | workflow, upload file and ingest audit ready; the adapt run needs authorisation |
| G10 quote, model identity, deployment verified | **PENDING** | no API key for an estimate; model id (gemma-3-4b-pt vs the docs' 4B Instruct) unconfirmed; `verify_checkpoint.py` ready; GPU not executed |

## Next Adaption UI actions (in order)

1. Do **not** launch the configured AutoScientist run on dataset f799cb80…
2. Upload `data/scenarios/v2/adaption_enhance_upload.jsonl` as a new dataset. Map `case_text` → prompt and leave `row_ref` unmapped.
3. In Adapt:
   - recipes: prompt rephrase **on**, deduplication **off**, reasoning traces **off**;
   - no Expand, Translate or Localize;
   - length "concise";
   - optionally paste the blueprint from `ENHANCEMENT_BRIEF.md`.

   Request the **estimate only** first and record the quote. Launching the adapt run spends credits and needs your explicit go-ahead.
4. After a run: download as JSONL, then run `python -m recruitshield_ml.scenarios.enhancement ingest <file>` and `audit_v2 --in data/scenarios/v2/adaption_enhanced_candidates.jsonl`. Accepted rows replace their originals one for one. Rerun the shortcut probes and a manual review.
5. Upload the final training file (`instruction` → prompt, `response` → completion). Confirm the exact Gemma 3 4B model id in the AutoScientist model picker, re-enter the recipe from `configs/adaption/autoscientist_recipe_2026-12-11.json`, read the training estimate, and launch only after explicit authorisation.

## Deployment readiness (P1)

Implementation is ready; nothing has been executed. Status of each step:

| Step | Status |
|---|---|
| Install stack: PyTorch cu128, transformers ≥ 4.50, peft, bitsandbytes (`docs/deployment/RTX5050_INFERENCE.md`) | documented, not run |
| GPU environment check (`scripts/gpu_env_check.py`) | ready, not run |
| Checkpoint verification against the recipe (`scripts/verify_checkpoint.py`) | ready; tested only on hand-made fake configs, not a real checkpoint |
| Base-model identity | unverified until a checkpoint's `adapter_config.json` exists |

`scripts/verify_checkpoint.py` reads the exported adapter's `adapter_config.json` and tokenizer files. It compares base model, rank, alpha, dropout and target modules with the recipe, and reports whether the vision tower is targeted and whether a chat template exists.

## Tests

- Backend: 150 passed.
- ML: 63 passed, 16 of them new for Phase 2D (policy rules, schema constraints, determinism, counterfactual structure, enhancement accept/reject on hand-written fixtures, legacy reassessment).
- ruff and mypy clean.
