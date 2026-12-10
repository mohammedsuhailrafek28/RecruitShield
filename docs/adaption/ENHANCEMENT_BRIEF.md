# Adaption enhancement brief (Dataset V2)

Goal: use Adaption's Adaptive Data pipeline to diversify the **wording** of locally controlled cases. Labels, scenario
families, counterfactual relations and provenance stay under local control.

## What the platform documents (verified in adaption SDK 0.21.0, `datasets.adapt`)

- Adaptation "improves the rows already in the dataset without changing how many there are". `estimate=true` returns a cost quote without starting a run.
- Recipe toggles: `prompt_rephrase` ("Rephrase prompts for variety and clarity"), `deduplication`, `reasoning_traces`.
- `brand_controls.blueprint` is "injected as a system prompt for every generated completion". It is documented for completions, **not** for prompt rephrasing.
- `column_mapping`: `prompt` (required in prompt mode), `completion` and `context` optional.
- Downloads carry `enhanced_prompt` / `enhanced_completion`. The `datasets.invent` docstring says `original_*` columns are null only for invented data, which implies adapted data keeps `original_prompt`.

## What is NOT documented, and how it is handled

| Property | Documented? | Handling |
|---|---|---|
| Observable evidence semantics preserved | no | `enhancement.check_enhanced`: every decisive fact must keep its own sentence with its entity anchor; no new decisive fact or request; anchors kept |
| Canonical labels preserved | no | labels never uploaded; recomputed from unchanged evidence slots; generated completions discarded |
| Scenario-family ids | no (extra columns may or may not pass through) | rows joined back on `original_prompt` (documented); `row_ref` uploaded but unmapped |
| Counterfactual relationships | no | pair rows are **not uploaded**; 480 pair rows stay locally worded |
| Synthetic provenance | no | provenance recorded locally (`adaption_generated: true`, `adaption_step`, hash of the original text) |
| Row count | yes, unchanged without expansion | do not enable `expand`, `translate` or `localize` |

## Upload

- **File:** `data/scenarios/v2/adaption_enhance_upload.jsonl`, 1,120 single rows (counterfactual pairs excluded). SHA-256 is in `adaption_enhance_upload.meta.json`.
- **Columns:** `case_text` (map as **prompt**) and `row_ref` (do **not** map).
- **Settings:**
  - training type `instruction_dataset`;
  - recipes: `prompt_rephrase` **on**, `deduplication` **off** (the controlled families are deliberately similar), `reasoning_traces` **off**;
  - no expand, translate or localize;
  - brand length `concise`.
- **Optional blueprint** (affects completions only; harmless):
  > Rewrite only the wording. Keep every fact, name, domain, amount, date and number exactly. Do not add or remove any check,
  > request or claim. Do not add opinions, warnings, or words such as scam, fraud, legitimate or suspicious.

## After download

```
python -m recruitshield_ml.scenarios.enhancement ingest <adaption_download.jsonl>
python -m recruitshield_ml.scenarios.audit_v2 --in data/scenarios/v2/adaption_enhanced_candidates.jsonl
```

Accepted rows replace their originals one for one. They are labelled `adaption_generated: true` and are never presented as
locally written. Rejected rows keep the original wording.

## Validation of the checker itself (on the unmodified V2 data)

| Test | Result |
|---|---|
| Unmodified original passed through the checker | 0 problems on 1,600 of 1,600 |
| One decisive sentence deleted | caught 3,983 of 3,993 (10 misses: a company-denial sentence that another denial can stand in for) |
| One decisive fact or request appended | caught 518 of 518 |

## Fallback if rephrasing proves lossy

Use the category-specific Invent-a-Dataset briefs in `docs/adaption/invent_briefs/`. Every returned row goes through
`real_export.py` (Phase 2C audit), the legacy-policy proxies (`legacy.py`) and a manual sample review before inclusion.
