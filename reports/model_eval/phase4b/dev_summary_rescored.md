# Phase 4B (RE-SCORED; see note) development-set comparison (12 dev cases, categories: ['unseen_mechanism', 'hard_negative']; debugging set, NOT a benchmark result)

| | training_aligned | evidence_lines | training_aligned+schema |
|---|---|---|---|
| n | 12 | 12 | 12 |
| contract_valid | 12 | 6 | 9 |
| model_label_correct | 12 | 12 | 9 |
| rules_correct | 7 | 7 | 7 |
| hybrid_correct | 12 | 12 | 9 |
| hybrid_changed | 5 | 5 | 2 |
| hybrid_changed_now_correct | 5 | 5 | 2 |
| hybrid_changed_now_wrong | 0 | 0 | 0 |
| unseen_hybrid_correct | 6/6 | 6/6 | 3/6 |
| hard_negative_hybrid_correct | 6/6 | 6/6 | 6/6 |
| median_seconds | 53.17 | 60.242 | 48.527 |
| tokens_per_s | 3.64 | 3.34 | 3.08 |
| median_output_tokens | 202 | 198 | 147 |

Defect counts: **training_aligned** {'contract_valid': 12, 'spans_not_verbatim': 6, 'explanation_unquoted': 6}; **evidence_lines** {'contract_valid': 6, 'spans_not_verbatim': 5, 'explanation_unquoted': 5, 'invalid_status': 6, 'spans_from_evidence_lines': 1}; **training_aligned+schema** {'unterminated_json': 3, 'contract_valid': 9, 'spans_not_verbatim': 6, 'explanation_unquoted': 6}

Re-scored 2026-12-12 in the cloud workspace from the laptop's raw dev outputs (model text unchanged). The laptop scoring failed because the EMSCAD baseline raised ModuleNotFoundError (pandas), which failed every investigation; fixed in backend/recruitshield/ml/baseline.py. Debugging set, NOT a benchmark result.
