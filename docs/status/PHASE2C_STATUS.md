# Phase 2C — Actual Dataset Audit and Training Readiness

Date: 2026-12-11. Nothing was launched on Adaption and no credits were spent. No GPU inference was run.

## Decision: NO-GO for training on the current export

Only **197** of the 1,000 rows could be turned into examples that meet the shared inference contract.
Adaption's SFT minimum is 1,000, so the set is **803 short**. It is also almost one class: 190 `high_risk_indicator`,
6 `no_major_indicators`, 1 `review_required` and 0 `unresolved`. Training on it would teach "always high risk", and adding
augmentation on top of it would only add more of the same problem. The 197 examples are kept as a checked seed set.
The way forward is to regenerate the data with the corrected prompt (`docs/adaption/adaption_prompt_v3.txt`) and run the same audit again.

## Source integrity

| | |
|---|---|
| File | `recruitment_fraud_assessment.jsonl` (Dataset ID f799cb80-38bf-480b-abd9-31074cdad92f) |
| SHA-256 before | 23fd8fc7571e3bf8d0cd003e4f2c69c8d7b922707039dcaa1e502f72e2cd6a5d |
| SHA-256 after every run | identical. The file was only read, through a read-only copy in `data/adaption/` (gitignored) |

## Reproducing the preliminary findings

| Finding | Reported | Reproduced |
|---|---|---|
| Records / all lines parse | 1,000 | 1,000 (all have exactly `enhanced_prompt`, `enhanced_completion`) |
| Unique prompts / completions | 1,000 / 1,000 | 1,000 / 1,000 |
| Completions parse after stripping fences | 959 ok / 41 fail | **959 / 41** when only ```` ``` ```` and ```` ```json ```` fences are stripped. 961 / 39 when any fence language is stripped (rows 852 and 874 are fenced ```` ```jsonl ```` but hold one object). |
| Parseable but not top-level objects | 106 | 106 top-level lists (strict). After a JSONL fallback recovers 36 multi-object completions: 997 parse, 855 objects, 142 lists, 3 unparseable |
| Inconsistent schemas | yes | 703 distinct top-level key sets in 997 parsed completions; 1,330 label sets found |
| Recruiter verification used to justify vacancy/company | yes | 219 rows (heuristic: a supported company/vacancy whose only relevant spans are recruiter evidence) |
| Croatian content | reported | **Not reproduced.** 0 rows with Croatian diacritics (č ć đ š ž) or ≥3 common Croatian words, in prompts or completions. 27 prompts and 136 completions are "uncertain" for the language detector, because they are mostly JSON or IDs, not another language |

## Audit counts (source rows; categories overlap)

| Category | Rows |
|---|---|
| Target leakage: labels embedded in the prompt | 166 |
| Scenario or label generation instructions in the prompt | 225 |
| Explicit expected assessment in the input | 228 |
| Verdict framing in the input ("red flag", "this offer is a scam") | 109 |
| Prompt is a structured record rather than case material | 254 |
| Unsupported identity verification (label `supported` with no affirmative, un-negated check for that dimension in the input) | 724 |
| Unsupported fraud conclusion: categorical fraud verdict in completion | 48 |
| Missing evidence treated as fraud | 24 |
| Evidence spans absent from the input | 652 |
| In-prompt counterfactual pairs / multi-variable changes | 60 / 60 (every in-prompt pair changes more than one fact) |
| Counterfactual not reconstructable from the prompt (rebuilt from completion evidence instead) | 301 |
| Cross-row counterfactual pairs: complete / incomplete | 89 / 15 |
| Incomplete counterfactual labels | 1 |
| Synthetic provenance errors: flag false / flag missing | 82 / 273 |
| Possible real employer or brand named | 60 |
| No label set found / completion unparseable | 28 / 3 |
| Exact duplicate prompts / near-duplicate pairs (Jaccard ≥ 0.85) | 0 / 1 |
| Overlap with frozen RECRUIT-BENCH v1 (source prompts / derived examples, threshold 0.6) | 0 / 0 |

Label mapping (per dimension value, 5,320 values): 2,752 exact, 1,254 boolean true→supported, 929 boolean false→**unresolved**
(a `false` "exists" flag means "not established", not "contradicted"), 86 hedged-negative→unresolved, 32 hedged-positive→unresolved,
6 null→unresolved, 246 unmappable, 15 missing.

## Canonical dataset

Rows: **805 of 1,000 source rows produce no example**; **926 have at least one rejection** (a row can give one example and lose another).
Unique rejection reasons and their row counts are in `reports/adaption/phase2c/rejected_records.json`. The largest are:

| Rejection reason (overlapping) | Rows |
|---|---|
| Overall risk unclear (examples: risk tags without a severity 166, no overall field 99, overall fields disagree 32, not derivable 12) | 272 |
| `supported` label without an affirmative, un-negated check for that dimension (per dimension: company 219, vacancy 215, recruiter 194, authorization 184) | ≥219 |
| `supported` justified only by evidence about another dimension (authorization 213, company 195, vacancy 190, recruiter 122) | ≥213 |
| Leakage still present after cleaning (labels, meta terms, "Verification: company exists", "(Fictional)") | 200 |
| `no_major_indicators` while the input itself states a fee, credential or data demand | 172 |
| Unmappable or missing dimension label | 134 |
| Too little observable content after removing instructions and leakage | 93 |
| High risk derived from tags without a grounded mechanism | 71 |
| Real employer or brand named | 44 |
| `no_major_indicators` while the case reports a failed identity or company check | 39 |
| Variation that is not standalone ("identical to Scenario A, except…") | 14 |

What the 197 examples look like:

| | |
|---|---|
| Source rows contributing | 195 |
| Scenario families | 187 |
| Input mode | 69 prompt case, 18 split prompt variation, 110 rebuilt from completion evidence bullets (verbatim, verdict words excluded) |
| Risk source | 105 explicit field, 90 derived from a severe risk tag with a grounded mechanism, 2 all-four-supported with no tags |
| Risk category | high_risk_indicator 190, no_major_indicators 6, review_required 1, unresolved 0 |
| company / vacancy / recruiter identity / authorization | supported 49 / 11 / 3 / 3; contradicted 7 / 10 / 9 / 81; conflicting 0 / 3 / 1 / 0; unresolved 140 / 172 / 183 / 112 |
| Counterfactual pairs kept | 2 with both sides, 122 with one side |

Every example passes `contract.validate_output`. Every span is a verbatim substring of its input. No label was flipped: any value
that could not be mapped by the explicit table was rejected. The input is wrapped as "facts and checks as reported in the case;
not independently retrieved", so synthetic checks are never presented as live verification.

Spot checks of random examples during the run found and fixed: brand names, leftover persona sentences, JSON label blocks,
"Note: synthetic scenario derived from … indicators", answer-bearing IDs, "red flag" framing, company `supported` from just a name,
"Verification: company exists" lines, and `no_major_indicators` labels on cases with lookalike domains and fee demands.
Known limitation: the brand list cannot catch every real company (for example "Dominion Energy" was seen during review).

## Recipe and upload

`configs/adaption/autoscientist_recipe_2026-12-11.json` records the UI recipe and maps it onto SDK 0.21.0 `Hyperparams`.
All fields map except "Evaluations: 5", which has no SDK field. `lora_alpha` 64 is allowed (the SDK requires 1× or 2× rank).
The model id shown in the UI (`google/gemma-3-4b-pt`) differs from the docs' "Gemma 3 (4B Instruct)" and must be confirmed with `autoscientist.list_models()`.
A corrected JSONL can be uploaded (`datasets.upload_file(..., processing_mode="raw", column_mapping={"prompt": "instruction", "completion": "response"})`)
and trained with the same hyperparameters. Whether the UI can re-attach a saved recipe to a new dataset was not verified, so re-entering the values is the safe path.
No estimate quote was produced: it needs `ADAPTION_API_KEY`, which this session does not have.

## Required additional scenarios

Target: regenerate about **1,400 rows** with prompt v3, so that ≥1,000 remain after the same audit (the current pass rate on a corrected format is unknown; the v3 format row in the tests passes unchanged).

| Class / theme | Target rows |
|---|---|
| high_risk_indicator: fees and deposits, equipment, training, visa, crypto and gift-card payments, bank/card/ID credential requests, device-control requests | 420 |
| review_required: contradicted or conflicting checks with no demand (impersonated recruiter at a real company, agency without mandate, lookalike domain only, conflicting sources) | 350 |
| no_major_indicators: fully supported cases, including hard negatives (high pay, fast hiring, messaging-app contact with a verified recruiter, employer-paid checks, optional services clearly separate from hiring) | 350 |
| unresolved: thin material (single message, no checks reported) | 280 |
| Of these, counterfactual pairs where exactly one sentence changes (both rows standalone) | about 350 rows (175 pairs) |

Use the 197 checked examples only as a seed or reference, never as evaluation data. RECRUIT-BENCH v1 stays frozen and is not used for generation.

## Next Adaption UI actions (in order; none spends credits until step 5)

1. Do **not** launch the configured AutoScientist run on dataset f799cb80…
2. Start a new Invent-a-Dataset job and paste `docs/adaption/adaption_prompt_v3.txt`, asking for about 1,400 rows. *This step may consume credits, so it needs your explicit go-ahead.*
3. Export the result as JSONL and run `python -m recruitshield_ml.adaption_data.real_export <export.jsonl>`, then `python -m recruitshield_ml.adaption_data.phase2c_reports`. Proceed only if `canonical.examples` ≥ 1,000 and every risk class has at least 15%.
4. Upload `data/adaption/canonical/canonical_train.jsonl` as a new dataset, mapping prompt → `instruction` and completion → `response`. Confirm the exact Gemma 3 4B model id in the model picker or with `list_models()`.
5. Re-enter the recipe from `configs/adaption/autoscientist_recipe_2026-12-11.json` on the new dataset, read the estimate, and launch only after explicit authorization.

## Local deployment preparation (RTX 5050, not executed)

See `docs/deployment/RTX5050_INFERENCE.md`. The loader now chooses `Gemma3ForConditionalGeneration` for multimodal Gemma 3 configs.
`scripts/gpu_env_check.py` records versions, compute capability and VRAM, and can run one contract prompt. Its output is the only thing that can show GPU inference works.

## Tests

Backend 150 passed; ML 47 passed (19 new tests for the real-export transform, using excerpts from the actual export plus one v3-format row); ruff and mypy clean.
