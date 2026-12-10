# ADR-0009 — Evidence-constrained integration of the trained model

Status: accepted (Phase 2). Supersedes the "display only" part of ADR-0005.

The Adaption-trained model must influence the final assessment, but it must not invent evidence. Policy
(`assessment/model_fusion.py`):
- E1 grounding: model risk judgements count only with ≥ 1 cited span found verbatim in the submitted material.
- E2 escalation: grounded `high_risk_indicator` raises abstain/no-major/review to `high_risk_indicators`
  (capped at `review_required` when all four identity dimensions are independently supported); grounded
  `review_required` raises abstain/no-major to `review_required`.
- E3 no de-escalation below an evidence-derived category.
- E4 no support without evidence: model claims that recruiter/authorization (or any dimension) are
  verified are ignored unless that dimension already has supporting evidence.
- E5 abstention preserved when the model is unresolved or ungrounded.
Every applied or rejected effect is logged in `risk.model_influence`; `risk.rules_category` keeps the
rules-only answer so the model's contribution is measurable (RECRUIT-BENCH rules vs rules+model).

Motivation: on RECRUIT-BENCH v1 the rules engine flags 0/20 unseen fraud mechanisms, which is the gap the
trained model is meant to close.
