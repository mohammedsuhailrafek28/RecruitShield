# Novelty-to-evidence matrix

We claim no world first. This document says, mechanism by mechanism, what problem each part of RecruitShield solves, how it
is built, which established work it rests on, what **our own measurements** show, and what remains unproven. All numbers
are from committed reports. The benchmark (RECRUIT-BENCH v1, 132 cases, sha256 `93504857…`) is **synthetic and authored by
the developer**, frozen before any model was evaluated. Its results show design properties; they do not estimate real-world
fraud prevalence or accuracy.

Status: **Implemented** = in code, tested and measured · **Partial** = implemented, measurement incomplete · **Proposed** = not built.

| # | Mechanism | Problem | How we implement it | Prior work / alternatives | Our evidence | Unproven | Status |
|---|---|---|---|---|---|---|---|
| 1 | **Four independent identity dimensions** (company, vacancy, recruiter identity, recruiter authorization) | A real company and a real vacancy are routinely used to make a fake recruiter look genuine; a single "scam score" hides this | Evidence is decomposed per dimension (`assessment/fusion.py`); support never transfers between dimensions (ADR 0004) | The public EMSCAD work frames detection as classifying the job posting itself (Vidros et al., *Future Internet* 2017, 17,880 ads); we have not surveyed every later paper | Frozen bench: identity separation 24/24; impersonation never rated "no major indicators" 24/24; support-transfer violations 0 across 132 cases | Real impersonation cases with verified ground truth | Implemented |
| 2 | **Source-dependency-aware corroboration** | Ten copies of one listing are one source, not ten confirmations | Origin grouping (ADR 0003): copies and syndications collapse to one origin before counting | Truth discovery with source dependence: Dong, Berti-Équille & Srivastava, *PVLDB* 2(1), 2009, where copying between sources is detected and discounted | Source-duplication invariance 8/8; independent sources not merged 4/4 | Detecting dependence that is not textual (shared owners, paid syndication) | Implemented |
| 3 | **Uncertainty-aware abstention** | Missing evidence must not become a fraud verdict, and must not become reassurance | Selective assessment (ADR 0005): "insufficient evidence" is an explicit outcome | Selective prediction / reject option: Geifman & El-Yaniv, NeurIPS 2017 (risk–coverage trade-off) | Abstention on missing evidence 10/10; fraud verdict on missing evidence 0/10; risk accuracy on answered cases 68/69 at coverage 69/132 | Abstention calibrated on real distributions | Implemented |
| 4 | **Counterfactual sensitivity and invariance** | A system should change its verdict when, and only when, a decisive fact changes | 240 controlled counterfactual pairs in training data; paired base/variant cases in the benchmark | Counterfactually-augmented data: Kaushik, Hovy & Lipton, ICLR 2020 | Counterfactual pair consistency 11/12; must-not-change controls 3/3 (rules system) | Model-level counterfactual results (needs the GPU run) | Partial |
| 5 | **Guarded model contribution (E1–E6)** | A language model can hallucinate fraud, or "verify" a recruiter it has never checked | The model can raise risk only with a verbatim, mechanism-bearing quote (E1/E6); it can never lower an evidence-based verdict (E3) or create verification (E4) | Constrained or verified generation is common; our contribution is the domain-specific escalation policy | Live GPU demo: case 06 escalated by a grounded quote; case 01's hallucinated "money request" was blocked. Tests: E3/E4 hold even against a fully compliant injected model | How often grounded escalations are correct across a representative case mix | Implemented (policy) / Partial (measured) |
| 6 | **Specialised recruitment LM adaptation** | General models do not follow the multi-dimension contract (base Gemma: 0/16 valid outputs) | Gemma 3 4B PT + LoRA trained with Adaption AutoScientist on 1,622 fictional, controlled cases | Standard LoRA fine-tuning; Adaption's platform reports a win rate, not accuracy | Real RTX 5050 inference: trained 6/16 contract-valid vs base 0/16 (Phase 4 prompt). Root cause of the remaining failures found (prompt mismatch); fix pending GPU measurement | Effect of the fix; detection quality on unseen mechanisms | Partial |
| 7 | **Schema-guided slot decoding** (optional) | Free decoding produced invalid enum words, malformed span lists and runaway spans | Forced training skeleton; each enum is the model's own highest-probability valid value; free text is never repaired | Grammar-constrained generation, e.g. Willard & Louf 2023 (arXiv:2307.09702, Outlines) | Correctness tests (enum = model argmax; invalid stays invalid). **No GPU measurement yet** | Whether it raises validity on dev without changing labels | Partial |
| 8 | **Separation of hidden truth from observable evidence** | Training labels must reflect only what a careful assessor could see in the case | Scenario generator keeps the hidden scenario truth apart from the observable case text; labels follow observable evidence (ADR 0012) | Simulation-based dataset design | Final-dataset audit (`reports/adaption/phase3b/audit_final.json`): G01–G07 pass, including no detected leakage (G04), all quotes grounded in the case text (G05) and no benchmark overlap (G07). The leakage check is automated pattern detection, not a proof | Transfer to real messages | Implemented |
| 9 | **Leakage-resistant benchmark and grouped splits** | Near-duplicate job ads inflate scores under random splits | Company and near-duplicate grouping for EMSCAD splits; frozen, hash-checked synthetic benchmark | Standard grouped cross-validation practice | EMSCAD: a random split inflates test PR-AUC by **+0.270** and F1 by **+0.232**; 2,194 of 2,682 random-test rows have a group mate in train (E02) | Same check on other job-fraud corpora | Implemented |
| 10 | **Explicit provider status and restricted platforms** | Silent failures look like "no evidence found"; scraping LinkedIn or Naukri is prohibited | Every source returns `success / no_evidence / unavailable / access_restricted / not_configured / skipped` (ADR 0002). ENDGAME fix: a DNS resolver that cannot see public DNS is "unavailable", never NXDOMAIN evidence | n/a | Offline check: all six demo cases give the same verdict with every lookup failing (KNIGHTFALL E) | n/a | Implemented |

## What we would claim to judges

1. A recruitment-fraud **investigation** design that assesses identity dimensions independently and treats copied sources as one source. This is measured on a frozen benchmark.
2. A fine-tuned 4B model that runs locally and **can change a verdict only with evidence it quotes from the case**. Demonstrated live: one grounded escalation, one blocked hallucination.
3. Honest measurement: grouped-vs-random split inflation on EMSCAD, invalid model outputs counted as errors, and partial results labelled partial.

## What we would not claim

- Real-world detection accuracy for the hybrid system or the model. The benchmark is synthetic.
- That the 98% Adaption win rate is accuracy. It is a preference metric on held-out rows of our own data.
- That the model detects unseen fraud mechanisms. The rules engine detects 0/20 and EMSCAD 1/20; the trained model's result is not yet measured.

## References (verified)

- Vidros, S., Kolias, C., Kambourakis, G., Akoglu, L. (2017). Automatic Detection of Online Recruitment Frauds: Characteristics, Methods, and a Public Dataset. *Future Internet* 9(1):6. doi:10.3390/fi9010006
- Dong, X. L., Berti-Équille, L., Srivastava, D. (2009). Integrating Conflicting Data: The Role of Source Dependence. *PVLDB* 2(1):550–561.
- Geifman, Y., El-Yaniv, R. (2017). Selective Classification for Deep Neural Networks. NeurIPS 2017. arXiv:1705.08500
- Kaushik, D., Hovy, E., Lipton, Z. C. (2020). Learning the Difference that Makes a Difference with Counterfactually-Augmented Data. ICLR 2020. arXiv:1909.12434
- Willard, B. T., Louf, R. (2023). Efficient Guided Generation for Large Language Models. arXiv:2307.09702
