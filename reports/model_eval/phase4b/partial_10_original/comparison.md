# RECRUIT-BENCH v1 comparison (10/132 frozen cases)

Benchmark sha256 `9350485702541d0f…`; contract rs-contract-1.1; serialization chat; prompt format evidence_lines; greedy decoding.
**PARTIAL and non-representative: categories recruiter_impersonation only.**
Synthetic, fictional benchmark authored by the system's developer; frozen before any model was evaluated. Not comparable to EMSCAD.

| Metric | rules_only | emscad_baseline | base_gemma | trained_gemma | hybrid_trained | hybrid_base |
|---|---|---|---|---|---|---|
| Risk accuracy [95% CI] | 1.000 [0.7225, 1.0] | n/a | 0.000 [0.0, 0.2775] | 0.300 [0.1078, 0.6032] | 1.000 [0.7225, 1.0] | 1.000 [0.7225, 1.0] |
| Macro F1 (4 classes) | 0.750 | n/a | 0.000 | 0.150 | 0.750 | 0.750 |
| Weighted F1 | 1.000 | n/a | 0.000 | 0.420 | 1.000 | 1.000 |
| Invalid model predictions | 0 | n/a | 10 | 6 | 0 | 0 |
| High-risk recall (flagged) | 1/1 | 0/1 | 0/1 | 0/1 | 1/1 | 1/1 |
| Hard-negative false positives | n/a | n/a | n/a | n/a | n/a | n/a |
| Unseen mechanisms detected | n/a | n/a | n/a | n/a | n/a | n/a |
| Counterfactual sensitivity | n/a | n/a | n/a | n/a | n/a | n/a |
| Counterfactual invariance | n/a | n/a | n/a | n/a | n/a | n/a |
| JSON contract valid | n/a | n/a | 0/10 | 3/10 | n/a | n/a |
| Quotes verbatim in case | n/a | n/a | 0/0 | 0/25 | n/a | n/a |
| Unsupported verification claims | n/a | n/a | 0 | 0 | n/a | n/a |
| Abstains on missing evidence | n/a | n/a | n/a | n/a | n/a | n/a |
| Median latency (s) | n/a | n/a | 0.34 | 97.76 | n/a | n/a |
| Full case checks passed | n/a | n/a | n/a | n/a | n/a | n/a |
| Model-driven verdict changes (better/worse) | n/a | n/a | n/a | n/a | 0 (0/0) | 0 (0/0) |

## Paired comparisons (exact McNemar on per-case correctness)

- hybrid_trained_vs_rules_only: A-only correct 0, B-only correct 0, p = 1.0
- trained_gemma_vs_base_gemma: A-only correct 3, B-only correct 0, p = 0.25
- hybrid_trained_vs_hybrid_base: A-only correct 0, B-only correct 0, p = 1.0

## Accuracy by category

| Category | rules_only | base_gemma | trained_gemma | hybrid_trained | hybrid_base |
|---|---|---|---|---|---|
| recruiter_impersonation | 10/10 | 0/10 | 3/10 | 10/10 | 10/10 |

Counting rules: invalid model outputs stay in every denominator and count as wrong; hybrid systems fall back to rules on invalid output.


## Per-class precision / recall

**rules_only**: high_risk_indicators: P 1.0 R 1.0 (n=1); review_required: P 1.0 R 1.0 (n=5); no_major_indicators_observed: P None R None (n=0); insufficient_evidence: P 1.0 R 1.0 (n=4)
**base_gemma**: high_risk_indicators: P None R 0.0 (n=1); review_required: P None R 0.0 (n=7); no_major_indicators_observed: P None R None (n=0); insufficient_evidence: P None R 0.0 (n=2)
**trained_gemma**: high_risk_indicators: P None R 0.0 (n=1); review_required: P 1.0 R 0.4286 (n=7); no_major_indicators_observed: P 0.0 R None (n=0); insufficient_evidence: P None R 0.0 (n=2)
**hybrid_trained**: high_risk_indicators: P 1.0 R 1.0 (n=1); review_required: P 1.0 R 1.0 (n=5); no_major_indicators_observed: P None R None (n=0); insufficient_evidence: P 1.0 R 1.0 (n=4)
**hybrid_base**: high_risk_indicators: P 1.0 R 1.0 (n=1); review_required: P 1.0 R 1.0 (n=5); no_major_indicators_observed: P None R None (n=0); insufficient_evidence: P 1.0 R 1.0 (n=4)

## Confusion matrices (rows gold, columns predicted)

**rules_only**

| gold \ pred | high_risk_indicators | review_required | no_major_indicators_observed | insufficient_evidence | invalid |
|---|---|---|---|---|---|
| high_risk_indicators | 1 | 0 | 0 | 0 | 0 |
| review_required | 0 | 5 | 0 | 0 | 0 |
| no_major_indicators_observed | 0 | 0 | 0 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 0 | 4 | 0 |

**base_gemma**

| gold \ pred | high_risk_indicators | review_required | no_major_indicators_observed | insufficient_evidence | invalid |
|---|---|---|---|---|---|
| high_risk_indicators | 0 | 0 | 0 | 0 | 1 |
| review_required | 0 | 0 | 0 | 0 | 7 |
| no_major_indicators_observed | 0 | 0 | 0 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 0 | 0 | 2 |

**trained_gemma**

| gold \ pred | high_risk_indicators | review_required | no_major_indicators_observed | insufficient_evidence | invalid |
|---|---|---|---|---|---|
| high_risk_indicators | 0 | 0 | 0 | 0 | 1 |
| review_required | 0 | 3 | 0 | 0 | 4 |
| no_major_indicators_observed | 0 | 0 | 0 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 1 | 0 | 1 |

**hybrid_trained**

| gold \ pred | high_risk_indicators | review_required | no_major_indicators_observed | insufficient_evidence | invalid |
|---|---|---|---|---|---|
| high_risk_indicators | 1 | 0 | 0 | 0 | 0 |
| review_required | 0 | 5 | 0 | 0 | 0 |
| no_major_indicators_observed | 0 | 0 | 0 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 0 | 4 | 0 |

**hybrid_base**

| gold \ pred | high_risk_indicators | review_required | no_major_indicators_observed | insufficient_evidence | invalid |
|---|---|---|---|---|---|
| high_risk_indicators | 1 | 0 | 0 | 0 | 0 |
| review_required | 0 | 5 | 0 | 0 | 0 |
| no_major_indicators_observed | 0 | 0 | 0 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 0 | 4 | 0 |

