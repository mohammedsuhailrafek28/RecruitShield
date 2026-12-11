| Case | Rules only | EMSCAD baseline | Base model | Trained model | Final (hybrid) | Decided by |
|---|---|---|---|---|---|---|
| 01_genuine_company_impersonating_recruiter | review_required | None | None | high_risk_indicator | review_required | rules |
| 02_copied_listings_false_corroboration | insufficient_evidence | None | None | None | insufficient_evidence | rules |
| 03_financial_request | high_risk_indicators | None | None | high_risk_indicator | high_risk_indicators | rules |
| 04_legitimate_unusual_process | no_major_indicators_observed | None | None | None | no_major_indicators_observed | rules |
| 05_insufficient_evidence | insufficient_evidence | None | None | unresolved | insufficient_evidence | rules |
| 06_model_contribution_pending | insufficient_evidence | None | None | high_risk_indicator | high_risk_indicators | rules+adaption_trained |
