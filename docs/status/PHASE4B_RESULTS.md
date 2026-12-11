# Phase 4B results: recovered and verified (2026-12-12)

Generated on the RTX 5050 (owner's laptop, 2026-12-11/12). Scored model-free in the cloud workspace from the preserved raw
outputs. **No GPU run was repeated and no response was regenerated.**

## Integrity of the raw outputs

| File | Records | Unique case ids | Categories | sha256 (first 16) |
|---|---|---|---|---|
| `reports/model_eval/raw_phase4b/synthetic_trained.jsonl` | 50 | 50 | unseen 20, hard negative 20, missing evidence 10 | `37f95b097891989a` |
| `reports/model_eval/raw_phase4b/synthetic_base.jsonl` | 50 | 50 | same | `172345fd79b893a8` |

All records use prompt format `training_aligned` with free decoding. This configuration was chosen on **development cases**
by the pre-registered rule (most contract-valid outputs: 12/12 vs 9/12 vs 6/12). The frozen results played no part in the
choice. Trained generation time was 47.8 min; base generation 5.0 min (46/50 base outputs were empty).

## Why the laptop scoring and demo failed: two separate defects, both fixed

1. **`ModuleNotFoundError: No module named 'recruitshield'`** came from scoring. `phase4b_run.ps1` ran `python -m …phase4_score` from `ml/`, so only `ml/` was on the import path, and the backend package is not pip-installed in the Windows `.venv`. Fixed: the scripts set `PYTHONPATH=backend;ml`, and the scorer falls back to the repository's `backend/`.
2. **`ModuleNotFoundError: No module named 'pandas'`** came from the investigations. The restored EMSCAD baseline artifact needs pandas at prediction time; pandas is missing on the laptop, and the exception failed the *whole* investigation. This explains:
   - demo cases 01, 02 and 04 (the cases with job text; status `failed` in 0.5–0.7 s; the saved records show the error);
   - development `rules_correct = 0` / `hybrid = None` (every development investigation failed; these were **failures, not measured zeros**). The re-scored development summary is in `reports/model_eval/phase4b/dev_summary_rescored.json`, and the original laptop summary is kept unchanged.

   Fixed in `591fb0b`: the baseline channel now reports itself unavailable and the investigation completes (regression test).

   **Not the cause:** request limits (413), the concurrency cap (429), fixture schemas or persistence. The saved error records name the missing module.

## Frozen RECRUIT-BENCH v1, prioritised subset (50/132 cases): PARTIAL, synthetic

Source: `reports/model_eval/phase4b/frozen_subset/comparison.{json,md}` and `cases.csv`. Invalid model outputs stay in every
denominator and count as wrong. Hybrid systems fall back to rules on invalid output. 95% Wilson intervals.

| Metric | Rules only | EMSCAD baseline | Base Gemma 3 4B PT | Trained (model only) | **Hybrid: rules + trained (deployed)** |
|---|---|---|---|---|---|
| Risk accuracy | 30/50 = 0.60 [0.46, 0.72] | n/a (binary task) | 0/50 [0, 0.07] | 49/50 = 0.98 [0.90, 1.00] | **43/50 = 0.86 [0.74, 0.93]** |
| Macro F1 (4 classes; review_required has no support) | 0.375 | n/a | 0.000 | 0.732 | 0.632 |
| Weighted F1 | 0.500 | n/a | 0.000 | 0.980 | 0.863 |
| Unseen mechanisms flagged | 0/20 | 1/20 | 0/20 | 19/20 | **13/20 [0.43, 0.82]** |
| Hard-negative false escalations | 0/20 | 0/20 | 0/20 | 0/20 | **0/20 [0, 0.16]** |
| Correct abstention on missing evidence | 10/10 | n/a | 0/10 | 10/10 | 10/10 |
| Valid structured output | n/a | n/a | 0/50 | 50/50 | n/a |
| Model quotes verbatim in the case | n/a | n/a | 0/0 | 34/139 | n/a |
| Unsupported verification claims | n/a | n/a | 0 | 0 | n/a |
| Model-driven verdict changes (correct / wrong) | n/a | n/a | n/a | n/a | **13 (13 / 0)** |
| Median model latency | n/a | n/a | 0.32 s (empty output) | 50.1 s | n/a |

Paired exact McNemar tests:
- hybrid (trained) vs rules only: 13 vs 0 discordant, p = 0.0002;
- trained vs base model: 49 vs 0 discordant, p < 0.0001.

**Unavailable comparisons:**
- EMSCAD 4-class accuracy (it is a binary posting classifier);
- counterfactual sensitivity and invariance, and full case checks (those categories were not in this subset);
- review_required precision and recall (no gold support in these categories).

**Reading:**
- The trained model alone recognises 19/20 unseen mechanisms.
- The deployed hybrid accepts 13 of these, the ones with a verbatim, mechanism-bearing quote. The safeguard declined 6 escalations where the model's quotes were not verbatim or not mechanism-bearing. Every accepted escalation was correct, and no hard negative was escalated.
- Only 34/139 model quotes are verbatim, so quote fidelity is the main remaining model weakness.

## Demo case 06: correct rejection, not a regression

- Phase 4 (old prompt): the model quoted "The amount is adjusted in your first salary, so just keep the receipt and send a photo to me.", which is mechanism-bearing, and the escalation was accepted.
- Phase 4B (training-aligned prompt): the model cited 3 verbatim spans, and **none** was mechanism-bearing (E6). The case has three sentences and only that one passes the mechanism check when quoted whole, so the model quoted the benign sentences or fragments.
- `model_fusion.py` is unchanged since Phase 2C. The safeguard was not weakened, and it is not weakened now.
- Transparency fix: the fusion notes now include the cited span text, so the next run shows exactly what was rejected.

Both genuine outputs are preserved (`reports/demo/phase4/`, `reports/demo/phase4b/`).

## Performance (Phase 4B profile, `reports/gpu/phase4b_profile.json`)

| Measure | Value |
|---|---|
| Model load (cached) | 36.2 s |
| PyTorch allocated / reserved | 3.16 / 3.21 GiB (the Phase 4 12.98 GiB over-reservation is gone) |
| Windows dedicated / shared GPU memory | 3.30–3.45 / 1.28–1.31 GiB |
| Decode speed | trained 3.24 tok/s; base 5.73 tok/s (unmerged FP32 LoRA overhead ≈ 43%) |
| GPU utilisation during decode | median 9%, power state P4 |

Low GPU utilisation points to per-token CPU or kernel-launch overhead rather than memory.

## What may and may not be claimed

- **May claim:** on a frozen, developer-authored synthetic subset, with the configuration fixed on development data beforehand, the guarded hybrid flagged 13/20 unseen mechanisms where rules flagged 0/20 and EMSCAD 1/20, with 0/20 hard-negative escalations and 13/13 correct model-driven changes.
- **May not claim:** real-world accuracy; results on the 82 unevaluated frozen cases; that the 98% platform win rate is accuracy.
- Any configuration change made after seeing these results needs a separately identified evaluation.
