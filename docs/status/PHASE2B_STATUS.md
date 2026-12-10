# Phase 2B status — training integrity and readiness

Date: 2026-12-11. No training was launched and no credits were spent. Frozen benchmark data is unchanged
(SHA-256 `9350485702541d0f…` re-verified by every evaluation run). Baselines were not re-selected.

## P0 — Adaption target-leakage audit: DONE (tooling); EXPORT STILL NOT AVAILABLE
The export file has not been provided to this session (folder checked 2026-12-11 02:05 IST), so **no leakage counts for
the real dataset exist yet.** The audit (`recruitshield_ml.adaption_data.audit`) now rejects or flags:

| Check | Treatment |
|---|---|
| L1 ground-truth labels / expected assessments in the input | reject |
| L2 a single explicit risk category or dimension status in the input (an option list of ≥ 2 categories is allowed) | reject |
| L3 input asks to generate a fictional scenario | reject (raw) |
| L4 counterfactual pair whose inputs differ in more than one sentence | flag both members |
| L5 output spans absent from the input | reject |
| L6 synthetic evidence presented as independently retrieved/verified | flag; marked "reported, not retrieved" in the aligned artifact |

**Inference-aligned artifact** (`recruitshield_ml.adaption_data.transform <export>` → `data/adaption/inference_aligned/`):
inputs are rendered with the shared contract from observable material only. Label-revealing and generation sentences
are removed (never rewritten). For generation-style rows the case is rebuilt only from observable fields present in the
response (job text, recruiter message, evidence, salary), with label fields stripped from evidence. Outputs contain
contract-mapped risk and dimension labels, spans kept only if they occur in the new input, an explanation that may only
quote grounded text, and uncertainty. Rows that cannot be aligned (no observable case, ungrounded high risk,
unmappable labels, residual leakage) are rejected with reasons. Source hash is checked before and after.
`docs/adaption/adaption_prompt_v2.txt` is a corrected, inference-aligned generation brief (not run).

If fewer than 1,000 rows survive, `transform_report.json` states the shortfall and these unexecuted options: free
quote via `estimate.py` (`datasets.augment(estimate=True)`), `similar_rows` augmentation (quote first, and only after the
style is corrected), regeneration with the v2 brief, or `augmentation_*` on `autoscientist.create` (requires authorization).

## P0 — Model evaluation contract: DONE (harness); NO MODEL RESULTS
`recruitshield_ml.model_eval.evaluate` runs the unadapted base model (`--runner hf --base <id>`) and the trained model
(`--adapter <ckpt>`) under the identical contract, or replays recorded outputs. Metrics, per suite:
fraud precision/recall (high, and high-or-review), unseen-mechanism recall, counterfactual consistency (direction of
change vs gold), evidence grounding (span- and case-level), hard-negative escalation, unsupported escalation (no
grounded mechanism-bearing span, or any escalation on missing-evidence cases), structured-output validity, plus the
final rules+model RECRUIT-BENCH summary and how often the model changed the decision.
Suites are reported separately: `synthetic` (frozen RECRUIT-BENCH v1), `dev` (debugging only), `emscad` (grouped test
split, job-ad text only). Harness tests use scripted runners and are not results. **No base-model or trained-model
number is claimed** — no model weights were run in this phase.

Development cases: `benchmark/dev_cases_v1` (27 cases, different entities and phrasings; editable; never reported as results).

## P1 — Existing defects
| Defect | Root cause | Fix | Evidence |
|---|---|---|---|
| Copied-source failure (bench COPY-P04) | copies declared `feed:jobportal-a:9103`; the original listing had no upstream id, only its URL | a declared upstream id now links to the item whose URL names the same host label and listing number | dev regression tests incl. a negative case (different listing number not merged) |
| Repository/profile pages as careers pages | title-only heuristic | careers pages must present as such **and** show job cues (apply/openings/ATS link); ≥ 2 repository/profile cues (commits, branches, followers, …) reject | 3 regression fixtures + live capture: `gitlab.com/career` now rejected |
| Harmless quote could raise risk | grounding alone was the bar | E6 mechanism check (ADR-0010): candidate-directed, non-negated mechanism required | 6 harmless + 7 suspicious + 5 dev regressions |

Safeguards were only tightened (E1–E5 unchanged, E6 added; careers detection stricter).

### Rules-engine benchmark, post-hoc (reported separately from the pre-registered result)
| System | Overall | Copy invariance | Unseen mechanisms |
|---|---|---|---|
| rules-v0.1 (pre-registered, frozen) | 110/132 | 7/8 | 0/20 |
| rules-v0.3-phase2b (**post-hoc**; fix designed after seeing COPY-P04 fail) | 111/132 | 8/8 | 0/20 |

The v0.3 gain on copied sources is not an unbiased estimate; the remaining failure (CF-P11 variant) is unchanged.

## Development-case observations (debugging only)
Rules engine on dev cases: misses 5/6 unseen mechanisms and 3/4 counterfactual variants (code read-out, partner-shop
purchase, screen-sharing app); 6/6 hard negatives and 4/4 copied-source cases correct. The rules were deliberately not
broadened in this phase; the trained model, under E1–E6, is the intended remedy.

## Remaining blockers
1. Adaption export file (needed for the leakage counts, the aligned artifact and its row count).
2. If the aligned set is < 1,000 rows: owner decision on augmentation or regeneration (quote first).
3. Owner authorization and credit quote before any `autoscientist.create`.
4. Running the base model and the trained model through the harness (needs `backend[inference]` and the RTX 5050 machine).
5. Windows execution of `scripts\windows-validate.cmd` (computer use cannot type in terminals).
