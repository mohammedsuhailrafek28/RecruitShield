# RECRUIT-BENCH v1

132 fictional recruitment-investigation cases (reserved `.example` domains, invented people and companies),
authored separately from the M03 counterfactual suite and from any training data.

| Category | Cases | What it tests |
|---|---|---|
| recruiter_impersonation | 24 | Genuine company + vacancy, recruiter not established (freemail, look-alike, name-only, unconfirmed agency, spoofed company address, fee) |
| copied_source | 24 (12 pairs) | 8 noise types of copied listings must not add corroboration (invariance); 4 control pairs with independent sources must not be merged |
| counterfactual | 24 (12 pairs) | One material change per pair; 3 pairs are "must not change" controls (salary, WhatsApp, explicit no-fee notice) |
| hard_negative | 20 | Legitimate unusual practices with full corroboration; must not be escalated |
| missing_evidence | 10 | Must abstain |
| conflicting_evidence | 10 | Authoritative disagreement must be surfaced |
| unseen_mechanism | 20 | Fraud mechanisms outside the rule vocabulary |

**Freeze policy.** `cases.jsonl` and `MANIFEST.json` (SHA-256) were committed before any system was evaluated
on them. The evaluator refuses to run if the hash differs. Fixes go into v2. Never train on these cases.

**Limitations.** One author wrote both the engine and the benchmark, so the benchmark shares the author's
assumptions; results are synthetic and are reported separately from real-world (EMSCAD) results.
Gold labels encode intended behaviour, not an external ground truth.
