"""Declarative recruitment scenario schema.

A scenario has three layers that never mix:
  * HiddenTruth  - what is "really" going on. Used only to choose plausible evidence. Never rendered, never used for labels.
  * Observable   - evidence slots that are rendered into the case text. Labels are derived from these alone (policy.py).
  * Context      - incidental variables (industry, country, channel, format, salary, writing style...). Sampled independently
                   of the label so that they cannot become shortcuts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields, replace
from typing import Any

# ---- observable evidence slots and their allowed values -------------------------------------------------------
SLOTS: dict[str, tuple[str, ...]] = {
    # company existence evidence
    "company": ("none", "registry_active", "registry_absent", "registry_dissolved", "registry_conflict"),
    # vacancy existence evidence
    "vacancy": ("none", "official_careers_listed", "hr_confirms_opening", "company_denies_opening", "third_party_only", "listing_conflict"),
    # recruiter identity evidence
    "recruiter_identity": ("none", "directory_listed", "hr_confirms_employee", "company_denies_employee", "lookalike_domain",
                           "free_email_only", "identity_conflict", "agency_confirms_employee"),
    # recruiter authorization evidence (mandate to recruit for this vacancy)
    "authorization": ("none", "company_confirms_mandate", "company_denies_mandate", "agency_claims_unconfirmed"),
    # an official company statement that can contradict a request made in its name
    "company_policy": ("none", "states_never_charges"),
    # financial requests (two lawful hard negatives at the end)
    "financial": ("none", "upfront_fee", "equipment_deposit", "training_fee", "visa_fee", "crypto_or_giftcard",
                  "employer_paid_check", "optional_service_separate", "employer_provides_equipment"),
    # credential and personal-data requests (two lawful hard negatives at the end)
    "credential": ("none", "bank_login", "card_details", "otp_code", "remote_access_tool", "id_scan_before_interview",
                   "payroll_via_official_portal", "id_check_via_official_portal"),
    # communication features: never decisive on their own
    "communication": ("consistent", "messaging_app_switch", "urgency"),
    # source independence: copies of one listing are one source
    "sources": ("single", "copies_one_origin"),
}

CANDIDATE_PAID = {"upfront_fee", "equipment_deposit", "training_fee", "visa_fee", "crypto_or_giftcard"}
HARMFUL_CREDENTIAL = {"bank_login", "card_details", "otp_code", "remote_access_tool", "id_scan_before_interview"}
LAWFUL_HARD_NEGATIVES = {"employer_paid_check", "optional_service_separate", "employer_provides_equipment", "payroll_via_official_portal", "id_check_via_official_portal"}

# Context variables: sampled independently of every label.
CONTEXT_VALUES: dict[str, tuple[str, ...]] = {
    "stage": ("posting", "first_contact", "interview_scheduling", "offer", "onboarding"),
    "channel": ("email", "job_board_message", "messaging_app", "phone_call_notes"),
    "format": ("case_notes", "narrative", "message_and_checks"),
    "salary": ("market", "high"),
    "writing": ("formal", "informal"),
    "company_profile": ("present", "sparse"),
    "hiring_speed": ("normal", "fast"),
}
IRRELEVANT_CONTEXT = ("salary", "writing", "company_profile", "hiring_speed", "channel", "format")


@dataclass(frozen=True)
class HiddenTruth:
    """Generator-side ground truth. NOT a training label: a hidden fraud with too little observable evidence is unresolved."""
    fraudulent: bool
    mechanism: str  # e.g. "advance_fee", "credential_harvest", "impersonation", "none"
    observability: str  # "full", "partial", "minimal"


@dataclass(frozen=True)
class Observable:
    company: str = "none"
    vacancy: str = "none"
    recruiter_identity: str = "none"
    authorization: str = "none"
    company_policy: str = "none"
    financial: str = "none"
    credential: str = "none"
    communication: str = "consistent"
    sources: str = "single"

    def with_(self, **kw: str) -> Observable:
        return replace(self, **kw)

    def diff(self, other: Observable) -> list[str]:
        return [f.name for f in fields(self) if getattr(self, f.name) != getattr(other, f.name)]


@dataclass(frozen=True)
class Entities:
    company: str
    domain: str
    lookalike_domain: str
    recruiter: str
    agency: str
    role: str
    role_source: str  # provenance of the role title (EMSCAD train job_id or "generator")
    country: str
    city: str
    currency: str
    amount: str
    board: str
    salary_text: str


@dataclass(frozen=True)
class Context:
    stage: str
    channel: str
    format: str
    salary: str
    writing: str
    company_profile: str
    hiring_speed: str = "normal"
    n_details: int = 0  # neutral job-detail sentences; set per family so case length does not track the label


@dataclass(frozen=True)
class Scenario:
    family_id: str
    variant: str  # "base" or "cf"
    hidden: HiddenTruth
    observable: Observable
    context: Context
    entities: Entities
    seed: int
    cf_of: str | None = None
    cf_changed: tuple[str, ...] = field(default_factory=tuple)

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def validate(s: Scenario) -> list[str]:
    """Return schema violations (empty list = valid)."""
    errs = []
    o = s.observable
    for k, allowed in SLOTS.items():
        if getattr(o, k) not in allowed:
            errs.append(f"{k}={getattr(o, k)} not allowed")
    for k, allowed in CONTEXT_VALUES.items():
        if getattr(s.context, k) not in allowed:
            errs.append(f"context {k}={getattr(s.context, k)} not allowed")
    st = s.context.stage
    if o.credential in ("payroll_via_official_portal", "id_check_via_official_portal") and st not in ("offer", "onboarding"):
        errs.append("post-offer data collection before an offer")
    if o.credential == "id_scan_before_interview" and st in ("offer", "onboarding"):
        errs.append("pre-interview ID request at offer stage")
    if o.authorization == "agency_claims_unconfirmed" and o.recruiter_identity in ("directory_listed", "hr_confirms_employee"):
        errs.append("in-house recruiter cannot also be an unconfirmed agency")
    if o.recruiter_identity == "lookalike_domain" and o.authorization in ("agency_claims_unconfirmed", "company_confirms_mandate", "company_denies_mandate"):
        errs.append("a company lookalike domain contradicts a claim of company employment, not an agency claim")
    if o.recruiter_identity == "agency_confirms_employee" and o.authorization == "none":
        errs.append("an agency confirmation needs the agency to be part of the case (a mandate claim, confirmation or denial)")
    if s.context.format == "message_and_checks" and s.context.channel == "phone_call_notes":
        errs.append("a quoted written message cannot come from a phone call")
    if o.company_policy == "states_never_charges" and o.company == "registry_absent":
        errs.append("an official policy statement needs a company that the case treats as having an official presence")
    return errs
