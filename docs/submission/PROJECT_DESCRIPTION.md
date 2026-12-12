# Project description

## Short (≈50 words)

RecruitShield investigates job offers and recruiter messages for recruitment fraud. It assesses company, vacancy,
recruiter identity and recruiter authorisation independently, and it counts copied sources once. It abstains when
evidence is missing. A locally run Gemma 3 4B model, fine-tuned with Adaption AutoScientist, can raise risk only by
quoting the scam mechanism verbatim.

## Medium (≈150 words)

Recruitment scams usually borrow a real company and a real vacancy to make a fake recruiter believable. RecruitShield
treats this as an investigation, not a classification. It extracts the claims in an offer and gathers evidence: from
what the user submits and reports, and, if the user opts in, from SSRF-hardened public lookups. It then assesses four
identity dimensions that never lend each other support. Copies and syndications collapse into one origin before
anything is counted, and "insufficient evidence" is an explicit outcome.

Deterministic rules decide by default. A Gemma 3 4B PT model with a LoRA adapter trained through Adaption AutoScientist
on 1,622 controlled, fictional cases runs locally on an 8 GB RTX 5050. Guardrails E1–E6 let it escalate only on a
verbatim, mechanism-bearing quote, and never lower a verdict or verify anyone.

On a selected 50-case subset of our frozen synthetic benchmark, the guarded hybrid flagged 13/20 unseen scam mechanisms,
where rules flagged 0/20, with 0/20 false escalations.

## Long (for the submission form)

**Problem.** Fraudulent recruiters reach candidates through job boards, messaging apps and e-mail, typically
impersonating a genuine employer. Posting-level classifiers judge the advert. In the most damaging scams the advert, or
the company it points to, is real.

**What RecruitShield does.** The analyst workspace shows:

- the final risk category and how it was decided;
- four verification pillars with their independent evidence origins;
- the observed mechanisms;
- contradictions, kept apart from mere uncertainty;
- unresolved questions and next verification steps;
- a printable report.

A relationship explorer shows how copied sources collapse into one origin. A decision-comparison view puts the rules,
a separate EMSCAD statistical baseline, the trained model and the final decision side by side, including any model
claims the safeguard rejected.

**Model.** We fine-tuned Gemma 3 4B PT with Adaption AutoScientist (LoRA r32/α64, 4 epochs) on 1,622 cases. They were
generated from declarative scenarios with labels derived only from observable evidence, and include 240 single-variable
counterfactual pairs. Our first Adaption Invent-a-Dataset attempt failed an audit (label leakage, ungrounded quotes) and
was rejected; that failure shaped the controlled V2 dataset. The adapter runs locally in 4-bit on an 8 GB laptop GPU.

**Results.** These are on a selected 50-case subset (unseen mechanisms, hard negatives, missing evidence) of a frozen,
synthetic, developer-authored 132-case benchmark. They are not real-world accuracy.

| | Rules only | Trained model alone | Deployed hybrid |
|---|---|---|---|
| Correct risk category | 30/50 | 49/50 | 43/50 |
| Unseen mechanisms flagged | 0/20 | 19/20 | 13/20 |
| Legitimate offers wrongly escalated | 0/20 | 0/20 | 0/20 |
| Abstention on missing evidence | 10/10 | 10/10 | 10/10 |

- All 13 model-driven verdict changes were correct; paired exact McNemar test, hybrid vs rules, p = 0.0002.
- The base model produced no valid output (0/50).
- The configuration was chosen on development cases before the frozen run.

**Limitations.**

- The benchmark and the training data are synthetic.
- 82 frozen cases are not yet model-evaluated.
- Only 34 of 139 model quotes are verbatim, which is why the safeguard declined 6 correct catches.
- Generation takes about 50 s per case on the laptop GPU.
- Adaption's reported 98% win rate is a preference metric on our own data, not detection accuracy.

**Stack.** FastAPI and SQLite backend; Next.js 16 / React 19 frontend with a Three.js landing page; PyTorch,
Transformers, PEFT and bitsandbytes for local inference; scikit-learn for the EMSCAD baseline.
