# RecruitShield — submission draft (AI BuildFest 2026, Track 01, PS01)

> DRAFT. Every number below comes from a committed report (paths given). **Trained-model results: PENDING**, no
> Adaption-trained model has been evaluated yet.

## 1. Problem

Recruitment fraud reaches candidates through job boards, messaging apps and email. The usual question, "is this posting
fake?", mixes up four separate questions: does the **company** exist, does the **vacancy** exist, is the **recruiter**
who they claim to be, and is that recruiter **authorised** to recruit for this vacancy? Many scams pair a genuine
company with an impersonating recruiter. Copied listings make one source look like several. Missing evidence is too
often read as fraud, or as legitimacy.

## 2. Solution architecture

- **Backend** (FastAPI, SQLite):
  - an investigation pipeline: claim extraction, provider lookups (opt-in and SSRF-hardened), evidence fusion, identity decomposition, contradiction detection, salary context, risk assessment with abstention, and evidence-constrained model fusion;
  - API contract in `contracts/openapi_v1.json`.
- **Frontend** (Next.js 16, React 19): one investigation page showing risk, the four dimensions, evidence, contradictions, source dependencies, salary and model status.
- **Model channels:**
  - rules: decide the category;
  - EMSCAD baseline: a separate, context-only channel;
  - Adaption-trained LoRA model: may raise the category only when its spans are grounded in the material; it never lowers an evidence-based category; capped at review under full corroboration.

## 3. Four core research mechanisms

| | Mechanism | What it does |
|---|---|---|
| M01 | Source-dependence-aware evidence fusion | Groups observations into independent origins (upstream ids, canonical URLs, near-duplicate text, declared dependencies) before combining them, so copies cannot corroborate each other |
| M02 | Recruitment identity decomposition | Four separately assessed dimensions with claim-specific authority; a genuine company never implies a genuine recruiter |
| M03 | Counterfactual evaluation | Single-variable counterfactual pairs test that a decision moves only when a relevant fact moves (benchmark categories, plus 240 training pairs) |
| M05 | Selective prediction (abstention) | "Insufficient evidence" is a first-class outcome; missing evidence is never treated as fraud or legitimacy |

## 4. Data: Dataset V1 failure → Dataset V2 correction

- **V1 (Adaption Invent-a-Dataset, 1,000 rows):** labels and generation instructions leaked into inputs, there were 703 output schemas, "verified" was used without evidence, and 652 rows quoted evidence absent from their input. Only about 200 rows survived the audit, almost all high risk. A manual read of 30 audit-passing rows rejected 8 more. **Decision: NO-GO** (`docs/status/PHASE2C_STATUS.md`).
- **V2 (controlled, 1,600 rows):**
  - declarative scenarios (hidden truth, observable evidence, context) with labels from an explicit policy over observable evidence only;
  - 240 single-variable counterfactual pairs;
  - a balanced class mix (30/25/25/20 %);
  - all automated gates passed; 72 rows read by hand;
  - shortcut probes are reported, including one weakness: text length predicts the class at macro-F1 0.40, against a chance level of 0.25 (`docs/status/PHASE2D_STATUS.md`).

## 5. Adaption usage and provenance

| Use | Status | Provenance |
|---|---|---|
| Invent-a-Dataset (V1) | done; audited; NO-GO for direct training | dataset f799cb80…, export sha256 23fd8fc7…; 22 reviewed rows retained as `adaption_generated: true` |
| Adaptive Data prompt rephrasing of 1,120 V2 rows | **launched (12 credits)**; export pending | labels re-attached locally only after fact-equivalence checks (`docs/ops/ENHANCEMENT_INGESTION_RUNBOOK.md`) |
| AutoScientist SFT/LoRA training (Gemma 3 4B) | **PENDING** (recipe recorded, not launched) | `configs/adaption/autoscientist_recipe_2026-12-11.json` |

Locally generated rows are never labelled as Adaption output.

## 6. Existing baseline results (EMSCAD, real postings; `reports/emscad/`)

- **Data:** 17,880 postings, 866 fraudulent.
- **Splits:** grouped by near-duplicate clusters and company profile (train 12,534 / validation 2,673 / test 2,673).

| Model (selected on validation) | Validation PR-AUC | Test PR-AUC | Test fraud F1 |
|---|---|---|---|
| A: TF-IDF + logistic regression | 0.681 | 0.680 | 0.683 |
| B: word + char TF-IDF + calibrated linear SVM (**deployed**, chosen by validation PR-AUC) | 0.724 | 0.654 | 0.614 |

The test split was scored once, after selection, and was not used to choose the deployed model.

## 7. Grouped versus random splits

The same model A on a random split reaches test PR-AUC 0.950 and F1 0.915. That is +0.270 PR-AUC and +0.232 F1 over the grouped split, because 2,194 of 2,682 random-split test rows have a near-duplicate or same-company "group mate" in training (`reports/emscad/leakage_diagnostic.json`). Random splits overstate generalisation on this data.

## 8. Experimental methodology

- RECRUIT-BENCH v1: 132 fictional, developer-authored cases, frozen (sha256 93504857…) before any score was inspected; separate from training data and never used for generation.
- Rules engine v0.1: 110/132 (83.3 %), and **0 of 20 on unseen mechanisms**. Post-hoc v0.3: 111/132. The post-hoc result is reported as such, not as held-out performance.
- Trained-model evaluation: the same frozen benchmark and the same inference contract (`rs-contract-1.1`, greedy decoding) for the unadapted base model and the trained adapter. **Results: PENDING.**
- Demo cases (`demo/cases/`) are separate, fictional, and illustrative only.

## 9. Security safeguards

- **Live lookups** are opt-in per investigation, with:
  - an SSRF guard covering scheme and port checks, rejection of IP literals and numeric hosts, a requirement that every resolved address is global, IP pinning with SNI, re-validated redirects (at most 5), a 1.5 MB cap, a content-type allowlist and a 15 s deadline;
  - fetched text sanitised and flagged when it looks like instructions.
- **Access restrictions:** no LinkedIn or Naukri bypass, and no CAPTCHA or authentication circumvention.
- **Secrets** come only from environment variables.
- **Model output** is grounded: spans must exist in the material, the output is checked against the contract, and timeouts fall back to the rules assessment.

## 10. Limitations

- **Trained model:** none exists yet.
- **Data:** V2 is synthetic and template-based; the policy is conservative (registry-only company existence; networking profiles never count).
- **Benchmark:** synthetic and developer-authored.
- **Scope:** the rules fail on unseen mechanisms, and the EMSCAD baseline sees only posting text.
- **Not executed:** GPU inference has not been run, and the Windows launch scripts have not been run on Windows.

## 11. Reproduction

See `docs/release/RELEASE.md` (environment, hashes, startup) and `docs/ops/ENHANCEMENT_INGESTION_RUNBOOK.md`.

- **Commands:** `scripts\setup.cmd` → `scripts\start.cmd`; tests via `scripts\check.ps1`; demo via `python demo/run_demo.py`.
- **Data rebuild:** `python -m recruitshield_ml.scenarios.generate && python -m recruitshield_ml.scenarios.audit_v2`, which is deterministic (same sha256).
