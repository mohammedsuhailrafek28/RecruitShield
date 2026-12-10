# Label policy `rs-label-policy-1.0`

Implemented in `ml/recruitshield_ml/scenarios/policy.py`. Labels are a pure function of the **observable evidence slots**
(`schema.Observable`). Hidden scenario truth and incidental context are never inputs to the policy.

## Dimension statuses

Each dimension is judged only from evidence about that dimension. Statuses: `supported`, `contradicted`, `conflicting`, `unresolved`.

| Dimension | supported | contradicted | conflicting | unresolved |
|---|---|---|---|---|
| Company existence | active registry entry | no registry record; dissolved or struck off | registry says active, another official source says dissolved | nothing reported (P1) |
| Vacancy existence | listed on the official careers page; HR confirms the opening; company confirms a mandate for this role (P2) | company says there is no such opening | listed, but HR says filled or withdrawn; or a mandate is confirmed while the company denies the opening | seen only on third-party boards; copies of one listing (P3); nothing reported |
| Recruiter identity | listed in the official staff directory or contact page; HR confirms employment; the agency confirms the person works there | company says the person does not work there; contact email on a recently registered lookalike domain not owned by the company | profile says works there, but HR says they left | free webmail only; nothing reported |
| Recruiter authorization | company confirms the recruiter or agency holds the mandate | company denies the mandate; company's official statement that recruitment is free, against a candidate payment request (P4) | company confirms the mandate and also states recruitment is free, against a payment request | agency claim not yet confirmed; nothing reported |

## Risk category (first rule that applies)

| Rule | Category | Condition |
|---|---|---|
| R1 | `high_risk_indicator` | a candidate-directed request for money (fee, deposit, training, permit, gift cards or crypto) or for sensitive credentials (bank login, card data, one-time codes, remote access, ID scans before any interview) appears in the case |
| R2 | `review_required` | no such request, and at least one dimension is contradicted or conflicting |
| R3 | `no_major_indicators` | no such request; company, vacancy and identity all supported; authorization supported, or the recruiter is an in-house employee confirmed by the company (P5) |
| R4 | `unresolved` | everything else: not enough reported checks to establish the key points |

## Principles and assumptions

- **P0 — Observable only.** A hidden fraud with too little observable evidence is `unresolved`, not high risk (172 such rows in V2). A hidden legitimate case with thin evidence is also `unresolved`.
- **P1 — Company existence means a registry-level check.** An HR reply from the company's domain shows some organisation answers there, but it is not treated as proof of legal existence. This is a deliberate, conservative choice; it under-uses some real-world evidence.
- **P2 — A mandate confirmed for this role is evidence that the role exists.** A company confirming that someone is recruiting for role X implies X is open.
- **P3 — Copies are one source.** Identical copies of an advert with the same reference never upgrade a vacancy.
- **P4 — An official "recruitment is free" statement contradicts the authority of anyone asking the candidate to pay in the company's name.** It changes only authorization, never identity or existence, and only when a candidate payment is requested.
- **P5 — An agency recruiter needs the company to confirm the agency's mandate** before a case can be `no_major_indicators`. A recruiter confirmed by the company as its own employee does not.
- **A genuine company is not proof of recruiter authorization**, and a genuine vacancy is not proof of recruiter identity.
- **Absence of evidence is never fraud** and never legitimacy.
- **Irrelevant on their own:** high or unusual salary, fast hiring, urgency, a move to a messaging app, informal writing, a sparse company social profile, foreign names, country, channel and format. They are sampled independently of the label, and 78 counterfactual pairs change exactly one of them with the assessment preserved.
- **Lawful hard negatives:** an employer-paid background check, an optional third-party service separate from the application, employer-provided equipment, and payroll or right-to-work data collected after an offer through the company's own portal. None of these raise risk (295 rows).

## Limitations

- The policy is a controlled training target, not a statement of real-world prevalence or legal truth.
- A networking-site profile is never verification. A real assessor might give it weak weight; this policy gives none.
- An urgency or channel switch alongside thin evidence is still `unresolved`. Some reviewers would prefer `review_required`; the policy reserves review for failed or conflicting checks.
- Real cases contain evidence types the schema does not model (payslips, offer-letter forensics, call-back verification). Generalisation beyond the modelled slots is not established by these labels.
