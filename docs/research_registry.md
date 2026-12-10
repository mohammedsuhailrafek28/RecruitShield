# Research registry

Tracks mechanisms, hypotheses, evidence status and sources. **No novelty claim is made.** The related-work
scan below is not exhaustive; entries marked *(from memory)* must be verified against the original
publication before they are cited in any submission.

## Mechanisms

| ID | Mechanism | Hypothesis | Implementation | Evidence so far | Status |
|---|---|---|---|---|---|
| M01 | Source-dependence-aware evidence fusion | Counting syndicated copies as independent corroboration inflates confidence; grouping by upstream origin before fusion prevents this. | `evidence/origins.py` (upstream id, canonical URL, exact/near-duplicate 5-shingles, declared dependency), noisy-OR over origin groups in `identity/decomposition.py` | Unit tests: 5 syndicated copies → 1 origin; counterfactual pair `cf-syn-01` (1 vs 4 origins). Designed fixtures only. | Implemented; not empirically evaluated on real syndication data |
| M02 | Recruitment identity decomposition | Company, vacancy, recruiter identity and recruiter authorization are separable; support does not propagate between them. | `identity/decomposition.py`, `identity/derived.py` | Unit tests + counterfactual pairs `cf-imp-01`, `cf-imp-02`. | Implemented; not empirically evaluated |
| M03 | Counterfactual evidence training | Minimal-edit pairs (fee toggle, impersonation, syndication, contradiction, hard negatives) teach models the evidence feature that matters rather than surface style. | `ml/recruitshield_ml/counterfactual/`, Adaption dataset validator with pair-integrity and group-disjoint split | Suite of 8 fictional pairs passes against the rules engine (regression check, not a benchmark). Adaption dataset pending. | Infrastructure only |
| M05 | Evidence-aware selective prediction | A system that abstains when coverage is low avoids treating missing evidence as a verdict. | `assessment/selective.py` | Unit tests: empty evidence → abstain; genuine company+vacancy with unverified recruiter → abstain. | Implemented; abstention thresholds are design choices, not calibrated |
| M04 | Sequential risk intelligence | — | — | — | Not started (optional) |
| M06 | Active verification planning | — | `recommended_steps()` is a static precursor | — | Not started (optional) |

## Experiments

| ID | Question | Data | Status | Result |
|---|---|---|---|---|
| E01 | How strong are classical text baselines on EMSCAD under leakage-resistant grouped splits? | EMSCAD | **Blocked** — dataset not acquirable from build environment | none |
| E02 | Does near-duplicate/company grouping change baseline scores versus naive random splits? | EMSCAD | Planned after E01 | none |
| E03 | Does an Adaption-trained model trained on counterfactual pairs respect identity decomposition better than the baseline? | Adaption synthetic set + independent evaluation | Blocked on dataset generation and training authorization | none |

## Datasets

| Dataset | Use | Provenance | Status |
|---|---|---|---|
| EMSCAD | Real-world baseline + independent evaluation | University of the Aegean; Vidros et al., Future Internet 9(1):6, 2017 (17,880 ads, 866 fraudulent) | Not acquired (see `datasets/EMSCAD.md`) |
| Adaption `recruitment_fraud_assessment` | Synthetic training data (1,000 requested) | Adaption Adaptive Data, fictional entities | Generating |
| RecruitShield counterfactual suite | Regression check / data template | Authored in this repo, fictional | 16 cases |

## Related work

- Vidros, Kolias, Kambourakis, Akoglu. *Automatic Detection of Online Recruitment Frauds: Characteristics, Methods, and a Public Dataset.* Future Internet 9(1):6, 2017. Verified (MDPI / RePEc listing).
- Dong, Berti-Équille, Srivastava. *Integrating Conflicting Data: The Role of Source Dependence.* PVLDB 2009. *(from memory)* — basis for treating copying sources as dependent.
- Geifman, El-Yaniv. *Selective Classification for Deep Neural Networks.* NeurIPS 2017. *(from memory)* — selective prediction / abstention framing.
- Kaushik, Hovy, Lipton. *Learning the Difference that Makes a Difference with Counterfactually-Augmented Data.* ICLR 2020. *(from memory)* — counterfactual augmentation.
- Gardner et al. *Evaluating Models' Local Decision Boundaries via Contrast Sets.* Findings of EMNLP 2020. *(from memory)* — minimal-edit evaluation sets.

## Known threats to validity

- EMSCAD is 2012–2014, mostly US postings; transfer to Indian recruitment and recruiter messages is untested.
- Authority weights and abstention thresholds are hand-set priors (ADR-0004, ADR-0005).
- Counterfactual suite was authored by the same team that wrote the rules, so passing it is expected; it guards against regressions, it does not demonstrate generalization.
- Synthetic Adaption data may encode the generator's assumptions; independent real-world evaluation must stay separate.
