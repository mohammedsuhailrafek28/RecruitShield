"""Claim extraction and content-level signals.

Claims are what the material asserts (who is hiring, for what, who the recruiter
is). Signals are content-level indicators (fee requests, credential requests).
Neither is evidence of authenticity: they are what the investigation must test.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .schemas import Claim, Dimension, InvestigationRequest, Signal, SourceType, TextSpan
from .text import registrable_domain, stable_id

FREEMAIL_DOMAINS = frozenset(
    {
        "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "ymail.com", "outlook.com",
        "hotmail.com", "live.com", "msn.com", "rediffmail.com", "proton.me", "protonmail.com",
        "icloud.com", "me.com", "aol.com", "gmx.com", "mail.com", "yandex.com", "zoho.com",
        "zohomail.in", "tutanota.com",
    }
)

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,5}\)?[\s-]?)?\d{3,5}[\s-]?\d{4,5}(?!\w)")
URL_RE = re.compile(r"\bhttps?://[^\s<>\"')]+", re.I)

_NEGATION = re.compile(r"\b(no|never|not|without|free of|zero|don't|do not|doesn't|does not|will not|won't)\b[^.!?\n]{0,40}$", re.I)


@dataclass(frozen=True)
class Rule:
    kind: str
    severity: str
    pattern: re.Pattern[str]
    explanation: str
    negatable: bool = True


RULES: tuple[Rule, ...] = (
    Rule(
        "advance_fee_request",
        "high",
        re.compile(
            r"(?:pay|deposit|transfer|remit|send)\b.{0,60}?(?:fee|deposit|charges?|amount|rs\.?\s?\d|₹\s?\d|inr\s?\d|\$\s?\d)"
            r"|(?:registration|processing|training|security|joining|verification|onboarding|kit|laptop|uniform|id card|refundable)\s+(?:fee|deposit|charges?)",
            re.I,
        ),
        "Requests for payment from candidates are a primary recruitment-fraud indicator; legitimate employers do not charge applicants to be hired.",
    ),
    Rule(
        "credential_request",
        "high",
        re.compile(r"(?:share|send|provide|tell|enter|give)\b.{0,40}?\b(?:otp|one[- ]time password|password|upi pin|atm pin|bank pin|cvv|net ?banking)\b", re.I),
        "Requests for authentication secrets are never part of a legitimate hiring process.",
    ),
    Rule(
        "early_identity_document_request",
        "medium",
        re.compile(r"(?:send|share|upload|provide)\b.{0,40}?\b(?:aadhaar|aadhar|pan card|passport|bank account (?:details|number)|bank statement)\b", re.I),
        "Identity or bank documents requested before a verified offer can enable identity theft; legitimate employers collect them during formal onboarding.",
    ),
    Rule(
        "guaranteed_selection",
        "medium",
        re.compile(r"guaranteed (?:selection|job|placement|offer)|no interview (?:required|needed)|100% (?:job|placement) guarantee|direct (?:selection|joining) without interview", re.I),
        "Guaranteed selection without assessment is atypical of legitimate recruitment.",
        negatable=False,
    ),
    Rule(
        "task_based_earning",
        "medium",
        re.compile(r"(?:like|rate|review|subscribe)\b.{0,30}?\b(?:videos?|products?|hotels?|apps?)\b.{0,40}?\b(?:earn|commission|per task|daily income)|prepaid tasks?|recharge (?:task|account)", re.I),
        "Pay-per-task 'jobs' (liking videos, rating products, prepaid tasks) are a documented scam pattern.",
        negatable=False,
    ),
    Rule(
        "off_platform_channel",
        "low",
        re.compile(r"\b(?:whatsapp|telegram|signal app)\b", re.I),
        "Moving hiring conversations to messaging apps is common in scams but also used by some legitimate recruiters; context only.",
        negatable=False,
    ),
    Rule(
        "urgency_pressure",
        "low",
        re.compile(r"within (?:24|48) hours|immediately|limited (?:seats|slots|vacancies)|last date today|urgent(?:ly)? (?:hiring|requirement)", re.I),
        "Pressure tactics reduce time for verification; weak indicator by itself.",
        negatable=False,
    ),
)


def _negated(text: str, start: int) -> bool:
    window = text[max(0, start - 60) : start]
    return bool(_NEGATION.search(window))


def detect_signals(text: str, source: SourceType) -> list[Signal]:
    signals: list[Signal] = []
    if not text:
        return signals
    for rule in RULES:
        for m in rule.pattern.finditer(text):
            if rule.negatable and _negated(text, m.start()):
                continue
            signals.append(
                Signal(
                    kind=rule.kind,
                    severity=rule.severity,
                    quote=m.group(0)[:200],
                    span=TextSpan(start=m.start(), end=m.end(), text=m.group(0)),
                    source=source,
                    explanation=rule.explanation,
                )
            )
            break  # one span per rule per document is enough for explanation
    return signals


def _span(text: str, value: str) -> TextSpan | None:
    if not text or not value:
        return None
    i = text.lower().find(value.lower())
    if i < 0:
        return None
    return TextSpan(start=i, end=i + len(value), text=text[i : i + len(value)])


_COMPANY_PATTERNS = (
    re.compile(r"\b(?:on behalf of|from|at|with|join)\s+([A-Z][\w&.\-]*(?:\s+[A-Z][\w&.\-]*){0,4})\s+(?:is hiring|has|for|as|team|pvt|private|limited|ltd|inc|llp)", re.M),
    re.compile(r"\b([A-Z][\w&.\-]*(?:\s+[A-Z][\w&.\-]*){0,3})\s+(?:is hiring|is looking for|are hiring)\b"),
)


def extract_claims(req: InvestigationRequest) -> list[Claim]:
    claims: list[Claim] = []
    job, msg = req.job_text or "", req.recruiter_message or ""

    def add(kind: str, value: str | None, dim: Dimension | None, source: SourceType, text: str = "") -> None:
        if not value:
            return
        value = value.strip()
        if not value:
            return
        if any(c.kind == kind and c.value.lower() == value.lower() for c in claims):
            return
        claims.append(
            Claim(
                claim_id=stable_id("clm", kind, value.lower()),
                dimension=dim,
                kind=kind,
                value=value,
                source=source,
                span=_span(text, value),
            )
        )

    company = req.company_name
    company_src = SourceType.USER_SUBMISSION
    if not company:
        for text, src in ((msg, SourceType.RECRUITER_MESSAGE), (job, SourceType.USER_SUBMISSION)):
            for pat in _COMPANY_PATTERNS:
                m = pat.search(text)
                if m:
                    company, company_src = m.group(1), src
                    break
            if company:
                break
    add("company_name", company, Dimension.COMPANY, company_src, msg if company_src == SourceType.RECRUITER_MESSAGE else job)
    # Keep IP literals / single-label hosts verbatim so the retrieval safety policy rejects them visibly.
    raw_host = (req.company_domain or "").strip().lower().split("//")[-1].split("/")[0].split(":")[0] if req.company_domain else None
    add("company_domain", (registrable_domain(req.company_domain) or raw_host) if req.company_domain else None, Dimension.COMPANY, SourceType.USER_SUBMISSION)
    add("vacancy_title", req.vacancy_title, Dimension.VACANCY, SourceType.USER_SUBMISSION, job)
    add("vacancy_location", req.vacancy_location, Dimension.VACANCY, SourceType.USER_SUBMISSION, job)
    add("job_url", req.job_url, Dimension.VACANCY, SourceType.USER_SUBMISSION)

    add("recruiter_name", req.recruiter.name, Dimension.RECRUITER, SourceType.RECRUITER_MESSAGE, msg)
    emails = [req.recruiter.email] if req.recruiter.email else EMAIL_RE.findall(msg)
    for e in emails[:3]:
        add("recruiter_email", e, Dimension.RECRUITER, SourceType.RECRUITER_MESSAGE, msg)
    phones = [req.recruiter.phone] if req.recruiter.phone else [p for p in PHONE_RE.findall(msg) if sum(ch.isdigit() for ch in p) >= 10]
    for p in phones[:2]:
        add("recruiter_phone", p, Dimension.RECRUITER, SourceType.RECRUITER_MESSAGE, msg)
    add("recruiter_profile_url", req.recruiter.profile_url, Dimension.RECRUITER, SourceType.RECRUITER_MESSAGE)
    # A recruiter contacting on a company's behalf implicitly claims authorization for this vacancy.
    if msg.strip() or req.recruiter.email or req.recruiter.name:
        target = req.vacancy_title or "the advertised vacancy"
        add("claimed_authorization", f"Recruiter claims to recruit for {target} at {company or 'the named company'}", Dimension.AUTHORIZATION, SourceType.RECRUITER_MESSAGE)

    if req.salary.text:
        add("salary_offer", req.salary.text, None, SourceType.USER_SUBMISSION, job + "\n" + msg)
    return claims


def email_domain(email: str) -> str | None:
    return registrable_domain(email.rsplit("@", 1)[1]) if "@" in email else None


def is_freemail(domain: str | None) -> bool:
    return bool(domain) and domain in FREEMAIL_DOMAINS
