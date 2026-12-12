# How RecruitShield uses Adaption

Adaption was used at three points: data generation (rejected after audit), data enhancement (accepted in part) and model
training (the deployed adapter). Each use is recorded with ids and hashes. Locally generated rows are never labelled as
Adaption output.

## 1. Invent-a-Dataset (V1): used, audited, rejected for training

| | |
|---|---|
| What | 1,000 generated recruitment cases |
| Provenance | dataset `f799cb80…`, export sha256 `23fd8fc7…` |
| Audit result | **NO-GO** (`docs/status/PHASE2C_STATUS.md`) |

The audit found four problems:

- labels and generation instructions leaked into the inputs;
- 703 different output schemas;
- "verified" claims made without evidence;
- 652 rows quoting evidence that was absent from their own input.

Only about 200 rows survived, almost all high-risk. A manual read of 30 audit-passing rows rejected 8 more.

**What we learned:** a model trained on this data would learn to invent evidence, the exact behaviour our safeguards
forbid. That drove the controlled V2 design. 22 reviewed V1 rows are kept, flagged `adaption_generated: true`.

## 2. Adaptive Data prompt rephrasing on V2: used, accepted in part

| | |
|---|---|
| What | Rephrasing of 1,120 V2 prompts, to diversify wording without changing labels |
| Cost | 12 credits |
| Provenance | export sha256 `f97fab22…`; `reports/adaption/phase3b/` |
| Result | 125 enhanced rows accepted after the same audits (grounding, leakage, label consistency) |

## 3. AutoScientist training: the deployed model

| | |
|---|---|
| Dataset uploaded | `recruitshield-final-v2-049031fb`: id `043ad70a-a9f0-40c9-8d05-c36c559609b6`, 1,622 rows, sha256 `049031fb…`, raw mode (`reports/adaption/phase3c/upload_result.json`) |
| Base | Gemma 3 4B **PT** (pretrained, no chat template) |
| Model | `adaption_gemma_3_4b_pt_recruitshield_final_v2_0_38df1a96` |
| Export | sha256 `cadca82a…`; PEFT LoRA adapter, not merged |
| Adapter | r 32, α 64, dropout 0.05, 7 projection types × 34 layers, 4 epochs, peak LR 1e-4 |
| Best iteration | AutoScientist's best iteration, which differs from our launch inputs (r 16, 1 epoch) |
| Verification | all 476 tensors attached on load (`configs/adaption/model_provenance_38df1a96.json`) |
| Platform evaluation | win rate base 2% vs adapted 98% (reported gain 97.7%) |

**How to read the platform evaluation.** It is a **preference metric on a small holdout of our own synthetic data**,
with no documented judge or sample size. It shows the model learned our output contract. It is **not** fraud-detection
accuracy (`docs/adaption/AUTOSCIENTIST_EVALUATION.md`).

**How the model is served.** Locally, with no cloud inference:

- `transformers` + `peft` with bitsandbytes NF4 4-bit on an RTX 5050 8 GB;
- a training-aligned prompt with chat serialisation, loaded once;
- about 3.2 GiB of GPU memory, cold load 36–46 s, generation median 50 s per case.

The adapter names `togethercomputer/gemma-3-4b-pt` as its base. We serve `google/gemma-3-4b-pt` after an exact
architecture match. Weight-level identity is not proven.

## What the Adaption model contributes (independent measurement)

The measurement is on a selected **50-case subset of the frozen, synthetic, developer-authored RECRUIT-BENCH v1**:
unseen mechanisms, hard negatives and missing evidence. It is **not real-world accuracy**.

- **Same weights, adapter on vs off,** with identical prompt, 4-bit quantisation and greedy decoding. Invalid outputs
  count as wrong.
  - Base model: 0/50 valid outputs, 0/50 correct.
  - Adapter: 50/50 valid outputs, 49/50 correct.
- **Deployed with the rules, behind safeguards E1–E6.**
  - Rules alone: 30/50 correct; hybrid: 43/50.
  - Unseen mechanisms flagged: 0/20 with rules, 13/20 with the hybrid (19/20 for the adapter alone).
  - 0/20 legitimate offers wrongly escalated; 10/10 abstentions on missing evidence.
  - 13 model-driven verdict changes, all correct; paired exact McNemar test, hybrid vs rules, p = 0.0002.
- The serving configuration (prompt format, decoding) was chosen on **development** cases by a rule written before any
  development result existed. The frozen results played no part.

## Responsible use in this project

- **Credentials:** the Adaption API key lives only in environment variables. It is never committed and never reaches
  the browser.
- **Spending:** paid jobs are gated (`RECRUITSHIELD_ALLOW_PAID_ADAPTION_JOBS`). No credits were spent after training.
- **Outstanding:** the AutoScientist **run id** has not been recorded; the export does not contain it. It can be recorded
  read-only, with no credits, by running `scripts/adaption_run_info.py` on the laptop with the API key set. The output
  goes to `reports/adaption/phase4/run_info.json`.
