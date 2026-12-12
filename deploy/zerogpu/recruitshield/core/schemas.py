"""Core data contracts for RecruitShield.

Every piece of evidence carries its provenance. Statuses are explicit enums so
that "no evidence" can never be confused with "negative evidence".
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Dimension(str, Enum):
    """M02 recruitment identity decomposition dimensions."""

    COMPANY = "company_existence"
    VACANCY = "vacancy_existence"
    RECRUITER = "recruiter_identity"
    AUTHORIZATION = "recruiter_authorization"


class Stance(str, Enum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    NEUTRAL = "neutral"  # retrieved, relevant, but neither supports nor contradicts


class SourceType(str, Enum):
    OFFICIAL_WEBSITE = "official_website"
    OFFICIAL_CAREERS = "official_careers_page"
    ATS_BOARD = "ats_board"  # Greenhouse / Lever public boards
    JOB_BOARD = "job_board"  # aggregators, portals (LinkedIn, Naukri, Indeed …)
    SEARCH_RESULT = "search_result"  # discovery only; never an evidence origin
    RDAP = "rdap"
    DNS = "dns"
    SALARY_REFERENCE = "salary_reference"
    RECRUITER_MESSAGE = "recruiter_message"  # the communication under investigation
    USER_SUBMISSION = "user_submission"  # job text pasted by the user
    USER_REPORTED = "user_reported"  # evidence the user says they found
    COMPANY_CONFIRMATION = "company_confirmation"  # reply via independently obtained official channel


class VerificationStatus(str, Enum):
    RETRIEVED = "retrieved"  # fetched live by a provider during this investigation
    USER_REPORTED = "user_reported"  # entered by the user; not independently fetched
    SELF_ASSERTED = "self_asserted"  # stated inside the material under investigation
    DERIVED = "derived"  # computed from other evidence (e.g. domain comparison)


class ProviderStatus(str, Enum):
    """Every provider call must resolve to exactly one of these."""

    SUCCESS = "success"  # retrieval worked and evidence was produced
    NO_EVIDENCE = "no_evidence"  # retrieval worked, nothing relevant found
    UNAVAILABLE = "unavailable"  # resource does not exist / not reachable (404, NXDOMAIN, timeout)
    ACCESS_RESTRICTED = "access_restricted"  # robots, auth, CAPTCHA, ToS, 401/403/429
    NOT_CONFIGURED = "not_configured"  # needs credentials / opt-in that are absent
    SKIPPED = "skipped"  # insufficient input to run (e.g. no domain supplied)
    ERROR = "error"  # unexpected failure


class TextSpan(BaseModel):
    start: int
    end: int
    text: str


class Claim(BaseModel):
    """An assertion made by the material under investigation."""

    claim_id: str
    dimension: Dimension | None = None
    kind: str  # e.g. company_name, recruiter_email, salary_offer, fee_request
    value: str
    source: SourceType
    span: TextSpan | None = None


class Evidence(BaseModel):
    evidence_id: str
    claim_id: str | None = None
    dimension: Dimension | None = None
    stance: Stance = Stance.NEUTRAL
    source_url: str | None = None
    source_type: SourceType
    provider: str
    upstream_source_id: str | None = None  # e.g. ATS job id, canonical URL, declared origin
    retrieval_timestamp: str = Field(default_factory=utcnow)
    supporting_text: str = ""
    verification_status: VerificationStatus
    depends_on: list[str] = Field(default_factory=list)  # evidence_ids this one derives from
    entity_match_confidence: float | None = None  # 0..1 confidence evidence concerns the claimed entity; None = not assessed
    attributes: dict[str, Any] = Field(default_factory=dict)  # structured facts (salary, location…)


class ProviderRun(BaseModel):
    provider: str
    status: ProviderStatus
    detail: str = ""
    started_at: str = Field(default_factory=utcnow)
    duration_ms: int = 0
    evidence_ids: list[str] = Field(default_factory=list)
    requests: list[str] = Field(default_factory=list)  # URLs contacted (transparency)


class Signal(BaseModel):
    """A content-level risk indicator found in the material."""

    kind: str
    severity: str  # high | medium | low | context
    quote: str
    span: TextSpan | None = None
    source: SourceType
    explanation: str


class OriginGroup(BaseModel):
    origin_id: str
    evidence_ids: list[str]
    reasons: list[str]  # why these were merged (same upstream id, near-duplicate text, …)
    authority: float


class DimensionAssessment(BaseModel):
    dimension: Dimension
    status: str  # supported | contradicted | conflicting | weakly_supported | insufficient_evidence
    support_weight: float
    contradiction_weight: float
    independent_supporting_origins: int
    independent_contradicting_origins: int
    raw_observations: int
    origin_groups: list[OriginGroup]
    rationale: list[str]


class Contradiction(BaseModel):
    kind: str
    description: str
    evidence_ids: list[str]
    dimension: Dimension | None = None


class SalaryAssessment(BaseModel):
    status: str  # within_range | above_range | below_range | not_comparable | no_offer | no_reference
    offer_monthly: float | None = None
    currency: str | None = None
    reference_low_monthly: float | None = None
    reference_high_monthly: float | None = None
    deviation_ratio: float | None = None
    assumptions: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    note: str = "Salary anomalies are contextual indicators only and never establish fraud on their own."


class ModelOutput(BaseModel):
    inference_mode: str  # rules | baseline_ml | adaption_trained | base_unadapted | adaption_mock_offline
    available: bool
    label: str | None = None
    score: float | None = None
    detail: str = ""
    warnings: list[str] = Field(default_factory=list)


class RiskAssessment(BaseModel):
    category: str  # high_risk_indicators | review_required | no_major_indicators_observed | insufficient_evidence
    abstained: bool
    evidence_coverage: float  # fraction of identity dimensions with a resolved status
    uncertainty: str
    rationale: list[str]
    decided_by: str = "rules"  # rules | rules+adaption_trained | rules+adaption_mock_offline
    rules_category: str | None = None  # category before any model influence
    model_influence: list[str] = Field(default_factory=list)  # applied and rejected model effects, with reasons


class ModelAdvice(BaseModel):
    """Structured output of the Adaption-trained model (or the labelled offline mock)."""

    source: str  # adaption_trained | base_unadapted | adaption_mock_offline
    parse_ok: bool
    contract_errors: list[str] = Field(default_factory=list)  # deviations from adaption/contract.py OUTPUT schema
    risk_label: str | None = None  # high_risk_indicator | review_required | unresolved
    dims: dict[str, str] = Field(default_factory=dict)
    spans: list[str] = Field(default_factory=list)
    confidence: float | None = None
    raw: str = ""


class Investigation(BaseModel):
    investigation_id: str
    created_at: str = Field(default_factory=utcnow)
    status: str = "pending"  # pending | running | completed | failed
    progress: list[dict[str, Any]] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    provider_runs: list[ProviderRun] = Field(default_factory=list)
    signals: list[Signal] = Field(default_factory=list)
    identity: list[DimensionAssessment] = Field(default_factory=list)
    contradictions: list[Contradiction] = Field(default_factory=list)
    salary: SalaryAssessment | None = None
    models: list[ModelOutput] = Field(default_factory=list)
    risk: RiskAssessment | None = None
    explanations: list[str] = Field(default_factory=list)
    recommended_steps: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    error: str | None = None


# ---------- request models ----------


class RecruiterInput(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    profile_url: str | None = None


class SalaryInput(BaseModel):
    text: str | None = None  # free text e.g. "8-10 LPA" or "$40/hr"
    amount_min: float | None = None
    amount_max: float | None = None
    currency: str | None = None
    period: str | None = None  # hour | day | week | month | year
    location: str | None = None
    role: str | None = None
    experience_years: float | None = None
    employment_type: str | None = None  # full_time | part_time | contract | internship


class SalaryReferenceInput(BaseModel):
    """A public salary data point the user (or a provider) supplies, with its source."""

    low: float
    high: float
    currency: str
    period: str
    location: str | None = None
    role: str | None = None
    experience_min: float | None = None
    experience_max: float | None = None
    employment_type: str | None = None
    source_url: str | None = None
    source_name: str | None = None


class UserEvidenceInput(BaseModel):
    dimension: Dimension
    stance: Stance
    source_url: str | None = None
    source_type: SourceType = SourceType.USER_REPORTED
    upstream_source_id: str | None = None
    supporting_text: str = ""


class InvestigationRequest(BaseModel):
    job_text: str = ""
    job_url: str | None = None
    recruiter_message: str = ""
    company_name: str | None = None
    company_domain: str | None = None
    vacancy_title: str | None = None
    vacancy_location: str | None = None
    recruiter: RecruiterInput = Field(default_factory=RecruiterInput)
    salary: SalaryInput = Field(default_factory=SalaryInput)
    salary_references: list[SalaryReferenceInput] = Field(default_factory=list)
    user_evidence: list[UserEvidenceInput] = Field(default_factory=list)
    greenhouse_board: str | None = None
    lever_company: str | None = None
    live_providers: bool = False  # network lookups are opt-in per investigation
