# Technical judge Q&A

Answers are short and sourced. "Subset" always means the **selected 50-case subset of the frozen, synthetic,
developer-authored RECRUIT-BENCH v1**: 20 unseen mechanisms, 20 hard negatives, 10 missing-evidence cases. None of these
numbers is real-world accuracy.

## Results and statistics

**Q: Your trained model alone scores 49/50 but the deployed hybrid scores 43/50. Why deploy the worse one?**
Because "49/50" includes escalations the model could not justify verbatim. Only 34 of its 139 quotes are exact. The
hybrid accepts an escalation only when a quote is verbatim and describes a mechanism. That cost 6 correct catches
(19 → 13 on unseen mechanisms), and bought these properties:

- every escalation is checkable against the message;
- 0/20 false escalations;
- 13/13 correct model-driven changes.

On real messages we would rather miss a scam we cannot show than accuse on evidence the model invented. Improving quote
fidelity is the next model step.

**Q: Isn't 50 cases too few?**
It is small, and the intervals say so:

| System | Unseen mechanisms flagged | 95% Wilson interval |
|---|---|---|
| Hybrid | 13/20 | [0.43, 0.82] |
| Rules | 0/20 | [0.00, 0.16] |

The paired test is what supports the difference. 13 cases were correct only with the hybrid and 0 only with the rules;
the exact McNemar test gives p = 0.0002. We chose the categories where the systems should differ, so this subset says
nothing about the 82 cases not yet model-evaluated.

**Q: Did you tune on the test set?**
No.

- The benchmark was frozen (sha256 `93504857…`, commit `ba0913e`) before any model was evaluated.
- The serving configuration was chosen on a separate development set, by a rule written before any development result
  existed: training-aligned prompt, no prefill, free decoding.
- Nothing was changed after the frozen run.
- `scripts/verify_phase4b.py` re-scores the recorded outputs and reproduces every reported figure (0 differences).

**Q: Why is the base model at 0/50? Isn't that a straw man?**
It is the honest control: the same weights and the same prompt, with the adapter switched off. Gemma 3 4B **PT** is a
pretrained, non-chat model, and 46 of its 50 outputs were empty. It shows that the structured behaviour comes from the
Adaption training, not from the base model. We do not claim the model beats instruction-tuned general models; we did not
test those.

**Q: What does Adaption's 98% mean?**
It is a win rate of the adapted model against the base model on a small holdout of our own synthetic data, with no
documented judge or sample size. It is not detection accuracy, and we never present it as such.

**Q: The benchmark is yours. Isn't that circular?**
Partly. We mitigate it four ways:

- the benchmark was authored separately from the training generator and frozen first;
- an overlap check (G07) found no benchmark text in the training data;
- the "unseen mechanism" cases deliberately avoid the rules' vocabulary;
- an independent real-data check exists: EMSCAD, with grouped splits.

Real, labelled recruiter-impersonation messages are the missing evidence. We say so.

## Model and safeguards

**Q: How do you stop the model from hallucinating fraud?**
With safeguards E1–E6 in `model_fusion.py`:

- **E1:** cited spans must occur verbatim in the submitted text.
- **E6:** a span must describe a mechanism (and not be negated) to raise risk.
- **E3:** the model can never lower an evidence-based category.
- **E4:** it can never create support or "verify".
- **E2:** escalation is capped at review when all four pillars are independently supported.

Rejections are recorded with the cited text. In the Phase 4 live demo, case 01's invented "money request" was blocked by E1.

**Q: Demo case 06 escalated in Phase 4 but not in Phase 4B. Regression?**
No. With the new prompt the model quoted three verbatim sentences, none containing the mechanism, so E6 correctly refused
to escalate. The safeguard is unchanged since Phase 2C. We now show the rejected spans in the notes.

**Q: Why 4-bit? Doesn't it change outputs?**
It has to fit an 8 GB laptop GPU: about 3.2 GiB with NF4, where bf16 would need about 8.6 GiB. Base and adapter were
compared under the same quantisation. Quantisation effects relative to full precision were not measured.

**Q: Latency?**
Median 50 s per case on the RTX 5050 (p90 86 s); cold load 36–46 s, done once at startup. Decode is 3.2 tok/s, with GPU
utilisation at a median of 9%. That points to per-token overhead, and to the unmerged FP32 LoRA, which costs about 43%
against the base. Merging the adapter is the obvious next optimisation; we have not done it, to keep the evaluated
artefact unchanged. The UI never blocks: rules results are immediate, and the model has a 240 s bound after which the
rules verdict stands.

**Q: The adapter says `togethercomputer/gemma-3-4b-pt`; you serve `google/gemma-3-4b-pt`.**
That repository is not public. We matched the architecture exactly, and all 476 adapter tensors attach. Weight-level
identity is not proven, and we state it.

## System design

**Q: Why not one classifier?**
A single score hides the most common scam shape: a real company plus a fake recruiter. Four dimensions, with no transfer
of support, make that visible. On the full benchmark the rules keep identity separation 24/24 and never rate an
impersonation as "no major indicators" (24/24).

**Q: How do you handle copied listings?**
Observations are grouped into independent origins (upstream ids, canonical URLs, near-duplicate text, declared
dependencies) before counting. Source-duplication invariance is 8/8 on the benchmark, and independent sources are never
merged (4/4).

**Q: What happens when evidence is missing?**
"Insufficient evidence" is a first-class outcome, with 10/10 abstention on the missing-evidence cases. Missing evidence is
never treated as fraud or as reassurance.

**Q: Do you scrape LinkedIn or Naukri?**
No. Both prohibit automated access, so the providers return `access_restricted` and users enter what they saw as
user-reported evidence, which is down-weighted. Live lookups are opt-in and SSRF-hardened: global-address check, IP
pinning, re-validated redirects, size, type and time caps.

**Q: Does the frontend show fabricated data anywhere?**
No:

- Every metric on the Research page is compiled at build time from a committed report, and the source path is shown.
- A missing report shows "not evaluated".
- Processing shows real pipeline steps without percentages.
- Recorded GPU runs are labelled as recorded.
- 0 axe-core WCAG 2.1 AA violations on 12 routes.

## Data

**Q: Where does the training data come from?**
Our controlled generator (V2): declarative scenarios keep the hidden truth apart from the observable evidence, and labels
follow an explicit policy over observable evidence only.

| Property | Value |
|---|---|
| Rows | 1,622, including 240 single-variable counterfactual pairs |
| Class mix | 30/25/25/20 % |
| Adaption-enhanced rows | 125 |
| Rows read by hand | 72 |

Known weakness: text length predicts the class at macro-F1 0.40 (chance is 0.25). Adaption's Invent-a-Dataset V1 failed
our audit and was not used for training.

**Q: How does EMSCAD fit in?**
It is a context-only baseline trained on real postings, and it never decides.

- Grouped splits give test PR-AUC 0.654.
- A random split would inflate PR-AUC by +0.270, because 2,194 of 2,682 test rows have a near-duplicate or same-company
  "mate" in training.
- On the subset, EMSCAD flagged 1/20 unseen mechanisms. It answers a different question (is this posting fake?).

## What is next

1. **Real-world validation** on consented, labelled recruiter messages.
2. **Quote fidelity:** training with exact-span targets, so that more of the model's catches survive E1.
3. **Full frozen evaluation:** the remaining 82 cases, including counterfactual pairs.
4. **Faster inference:** merge the adapter and measure, as a separately identified configuration.
