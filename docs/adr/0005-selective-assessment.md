# ADR-0005 — Selective assessment vocabulary and abstention (M05)

Status: accepted

Output categories: `high_risk_indicators`, `review_required`, `insufficient_evidence` (abstain),
`no_major_indicators_observed`. There is deliberately no "fraudulent" or "legitimate" verdict.

Order of rules: (1) high-severity content indicators present → high risk (present evidence, not missing evidence);
(2) contradicted/conflicting dimensions, medium indicators or contradictions → review required; (3) coverage
< 0.5 → abstain; (4) company and vacancy supported but recruiter identity/authorization not supported → abstain
with an explicit impersonation note; (5) otherwise no major indicators observed.

Salary anomalies only add context (ADR-0006). The baseline ML score and any Adaption output are displayed
separately and never decide the category until they are validated on in-domain data.
