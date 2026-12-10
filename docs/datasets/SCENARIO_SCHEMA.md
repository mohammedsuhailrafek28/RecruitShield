# Declarative recruitment scenario schema (Phase 2D)

Code: `ml/recruitshield_ml/scenarios/schema.py`. A scenario has three layers that never mix.

| Layer | Contents | Rendered into model input? | Used for labels? |
|---|---|---|---|
| `HiddenTruth` | fraudulent or not, mechanism (advance fee, credential harvest, impersonation), observability (full, partial, minimal) | **never** | **never** |
| `Observable` | evidence slots (below) | yes, one sentence per non-empty slot | yes, only this layer |
| `Context` | stage, channel, format, salary, writing, company profile, hiring speed, number of neutral details | yes | never (sampled independently of the label) |

## Evidence slots

| Slot (brief requirement) | Values |
|---|---|
| `company` (company existence) | none, registry_active, registry_absent, registry_dissolved, registry_conflict |
| `vacancy` (vacancy existence) | none, official_careers_listed, hr_confirms_opening, company_denies_opening, third_party_only, listing_conflict |
| `recruiter_identity` | none, directory_listed, hr_confirms_employee, company_denies_employee, lookalike_domain, free_email_only, identity_conflict, agency_confirms_employee |
| `authorization` | none, company_confirms_mandate, company_denies_mandate, agency_claims_unconfirmed |
| `company_policy` | none, states_never_charges |
| `financial` (financial requests) | none, upfront_fee, equipment_deposit, training_fee, visa_fee, crypto_or_giftcard; lawful: employer_paid_check, optional_service_separate, employer_provides_equipment |
| `credential` (credential and personal-data requests) | none, bank_login, card_details, otp_code, remote_access_tool, id_scan_before_interview; lawful: payroll_via_official_portal, id_check_via_official_portal |
| `communication` (communication inconsistencies; never decisive) | consistent, messaging_app_switch, urgency |
| `sources` (source independence) | single, copies_one_origin |

The remaining brief items are covered as follows:
- **Conflicting evidence:** the `*_conflict` values.
- **Missing evidence:** `none`, plus hidden-truth observability.
- **Legitimate hard negatives:** the lawful values above.
- **Recruitment stage and context:** `Context`.

## Consistency constraints (`schema.validate`)

- Post-offer portal data collection requires the offer or onboarding stage; a pre-interview ID request is invalid at those stages.
- An in-house recruiter cannot also be an unconfirmed agency recruiter.
- An agency confirmation requires the agency to be part of the case.
- A company lookalike domain only contradicts a claim of company employment, so it cannot be combined with an agency claim.
- A quoted written message cannot come from a phone call.
- An official policy statement needs a company with an official presence.

## Entities and wording

- **Entities:** every family gets an invented company stem (syllable-generated and checked against a real-brand watchlist), a `.example` domain, a lookalike domain, an agency, a recruiter name drawn from a multinational list, one of 12 countries with local currency and amounts, and a job title from the EMSCAD **training** partition. That gives 426 distinct titles, with job ids recorded in the provenance manifest.
- **Wording:** `render.py` holds 2–4 phrasings per value and three document formats (case notes, narrative, message plus checks). Fact order is fixed per family, and 0–3 neutral job details are drawn independently of the label. The phrasing index depends on (family, slot), so the two members of a counterfactual pair differ in exactly one sentence.
