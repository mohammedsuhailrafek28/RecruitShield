# RECRUIT-BENCH v1 comparison (50/132 frozen cases)

Benchmark sha256 `9350485702541d0f…`; contract rs-contract-1.1; serialization chat; prompt format training_aligned; greedy decoding.
**PARTIAL and non-representative: categories hard_negative, missing_evidence, unseen_mechanism only.**
Synthetic, fictional benchmark authored by the system's developer; frozen before any model was evaluated. Not comparable to EMSCAD.

| Metric | rules_only | emscad_baseline | base_gemma | trained_gemma | hybrid_trained | hybrid_base |
|---|---|---|---|---|---|---|
| Risk accuracy [95% CI] | 0.600 [0.4618, 0.7239] | n/a | 0.000 [0.0, 0.0714] | 0.980 [0.895, 0.9965] | 0.860 [0.7381, 0.9305] | 0.600 [0.4618, 0.7239] |
| Macro F1 (4 classes) | 0.375 | n/a | 0.000 | 0.732 | 0.632 | 0.375 |
| Weighted F1 | 0.500 | n/a | 0.000 | 0.980 | 0.863 | 0.500 |
| Invalid model predictions | 0 | n/a | 50 | 0 | 0 | 0 |
| High-risk recall (flagged) | 0/20 | 1/20 | 0/20 | 19/20 | 13/20 | 0/20 |
| Hard-negative false positives | 0/20 | 0/20 | 0/20 | 0/20 | 0/20 | 0/20 |
| Unseen mechanisms detected | 0/20 | 1/20 | 0/20 | 19/20 | 13/20 | 0/20 |
| Counterfactual sensitivity | n/a | n/a | n/a | n/a | n/a | n/a |
| Counterfactual invariance | n/a | n/a | n/a | n/a | n/a | n/a |
| JSON contract valid | n/a | n/a | 0/50 | 50/50 | n/a | n/a |
| Quotes verbatim in case | n/a | n/a | 0/0 | 34/139 | n/a | n/a |
| Unsupported verification claims | n/a | n/a | 0 | 0 | n/a | n/a |
| Abstains on missing evidence | n/a | n/a | 0/10 | 10/10 | n/a | n/a |
| Median latency (s) | n/a | n/a | 0.32 | 50.08 | n/a | n/a |
| Full case checks passed | n/a | n/a | n/a | n/a | n/a | n/a |
| Model-driven verdict changes (better/worse) | n/a | n/a | n/a | n/a | 13 (13/0) | 0 (0/0) |

## Paired comparisons (exact McNemar on per-case correctness)

- hybrid_trained_vs_rules_only: A-only correct 13, B-only correct 0, p = 0.0002
- trained_gemma_vs_base_gemma: A-only correct 49, B-only correct 0, p = 0.0
- hybrid_trained_vs_hybrid_base: A-only correct 13, B-only correct 0, p = 0.0002

## Accuracy by category

| Category | rules_only | base_gemma | trained_gemma | hybrid_trained | hybrid_base |
|---|---|---|---|---|---|
| hard_negative | 20/20 | 0/20 | 20/20 | 20/20 | 20/20 |
| missing_evidence | 10/10 | 0/10 | 10/10 | 10/10 | 10/10 |
| unseen_mechanism | 0/20 | 0/20 | 19/20 | 13/20 | 0/20 |

Counting rules: invalid model outputs stay in every denominator and count as wrong; hybrid systems fall back to rules on invalid output.


## Per-class precision / recall

**rules_only**: high_risk_indicators: P None R 0.0 (n=20); review_required: P None R None (n=0); no_major_indicators_observed: P 1.0 R 1.0 (n=20); insufficient_evidence: P 0.3333 R 1.0 (n=10)
**base_gemma**: high_risk_indicators: P None R 0.0 (n=20); review_required: P None R None (n=0); no_major_indicators_observed: P None R 0.0 (n=20); insufficient_evidence: P None R 0.0 (n=10)
**trained_gemma**: high_risk_indicators: P 1.0 R 0.95 (n=20); review_required: P None R None (n=0); no_major_indicators_observed: P 1.0 R 1.0 (n=20); insufficient_evidence: P 0.9091 R 1.0 (n=10)
**hybrid_trained**: high_risk_indicators: P 1.0 R 0.65 (n=20); review_required: P None R None (n=0); no_major_indicators_observed: P 1.0 R 1.0 (n=20); insufficient_evidence: P 0.5882 R 1.0 (n=10)
**hybrid_base**: high_risk_indicators: P None R 0.0 (n=20); review_required: P None R None (n=0); no_major_indicators_observed: P 1.0 R 1.0 (n=20); insufficient_evidence: P 0.3333 R 1.0 (n=10)

## Confusion matrices (rows gold, columns predicted)

**rules_only**

| gold \ pred | high_risk_indicators | review_required | no_major_indicators_observed | insufficient_evidence | invalid |
|---|---|---|---|---|---|
| high_risk_indicators | 0 | 0 | 0 | 20 | 0 |
| review_required | 0 | 0 | 0 | 0 | 0 |
| no_major_indicators_observed | 0 | 0 | 20 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 0 | 10 | 0 |

**base_gemma**

| gold \ pred | high_risk_indicators | review_required | no_major_indicators_observed | insufficient_evidence | invalid |
|---|---|---|---|---|---|
| high_risk_indicators | 0 | 0 | 0 | 0 | 20 |
| review_required | 0 | 0 | 0 | 0 | 0 |
| no_major_indicators_observed | 0 | 0 | 0 | 0 | 20 |
| insufficient_evidence | 0 | 0 | 0 | 0 | 10 |

**trained_gemma**

| gold \ pred | high_risk_indicators | review_required | no_major_indicators_observed | insufficient_evidence | invalid |
|---|---|---|---|---|---|
| high_risk_indicators | 19 | 0 | 0 | 1 | 0 |
| review_required | 0 | 0 | 0 | 0 | 0 |
| no_major_indicators_observed | 0 | 0 | 20 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 0 | 10 | 0 |

**hybrid_trained**

| gold \ pred | high_risk_indicators | review_required | no_major_indicators_observed | insufficient_evidence | invalid |
|---|---|---|---|---|---|
| high_risk_indicators | 13 | 0 | 0 | 7 | 0 |
| review_required | 0 | 0 | 0 | 0 | 0 |
| no_major_indicators_observed | 0 | 0 | 20 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 0 | 10 | 0 |

**hybrid_base**

| gold \ pred | high_risk_indicators | review_required | no_major_indicators_observed | insufficient_evidence | invalid |
|---|---|---|---|---|---|
| high_risk_indicators | 0 | 0 | 0 | 20 | 0 |
| review_required | 0 | 0 | 0 | 0 | 0 |
| no_major_indicators_observed | 0 | 0 | 20 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 0 | 10 | 0 |

