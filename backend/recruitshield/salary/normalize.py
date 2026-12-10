"""Salary parsing, normalization and contextual comparison.

All comparisons are made in monthly terms within one currency. Cross-currency
comparison requires caller-supplied exchange rates; none are bundled because
stale rates would silently corrupt comparisons. Every assumption made during
normalization is reported. A salary anomaly is a context indicator only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..core.schemas import SalaryAssessment, SalaryInput, SalaryReferenceInput
from ..core.text import normalize_text

PERIODS = ("hour", "day", "week", "month", "year")

_CURRENCY = (
    (re.compile(r"₹|\brs\.?|\binr\b|rupees?|\blpa\b|lakhs?|\blacs?\b|crores?|\bcr\b", re.I), "INR"),
    (re.compile(r"\$|\busd\b|dollars?", re.I), "USD"),
    (re.compile(r"€|\beur\b|euros?", re.I), "EUR"),
    (re.compile(r"£|\bgbp\b|pounds?", re.I), "GBP"),
)
_PERIOD = (
    (re.compile(r"per\s*hour|/\s*h(?:ou)?r\b|hourly|\bph\b", re.I), "hour"),
    (re.compile(r"per\s*day|/\s*day|daily", re.I), "day"),
    (re.compile(r"per\s*week|/\s*w(?:ee)?k|weekly", re.I), "week"),
    (re.compile(r"per\s*month|/\s*mo(?:nth)?\b|monthly|\bp\.?\s?m\.?\b|\bpm\b", re.I), "month"),
    (re.compile(r"per\s*(?:annum|year)|/\s*y(?:ea)?r|annual(?:ly)?|yearly|\bp\.?\s?a\.?\b|\bctc\b|\blpa\b", re.I), "year"),
)
_NUM = re.compile(r"(\d+(?:[.,]\d+)*)\s*(k|lakhs?|lacs?|l\b|lpa|crores?|cr\b|m\b|mn\b)?", re.I)
_MULT = {"k": 1e3, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "l": 1e5, "lpa": 1e5, "crore": 1e7, "crores": 1e7, "cr": 1e7, "m": 1e6, "mn": 1e6}

EMPLOYMENT_TYPES = {
    "full_time": {"full time", "full-time", "fulltime", "permanent", "full_time"},
    "part_time": {"part time", "part-time", "parttime", "part_time"},
    "contract": {"contract", "contractor", "freelance", "temporary", "temp"},
    "internship": {"intern", "internship", "trainee", "apprentice"},
}


@dataclass
class ParsedSalary:
    amount_min: float | None
    amount_max: float | None
    currency: str | None
    period: str | None
    assumptions: list[str] = field(default_factory=list)


def _to_float(tok: str) -> float:
    tok = tok.replace(",", "")
    return float(tok)


def parse_salary_text(text: str) -> ParsedSalary:
    assumptions: list[str] = []
    currency = next((c for pat, c in _CURRENCY if pat.search(text)), None)
    period = next((p for pat, p in _PERIOD if pat.search(text)), None)
    nums: list[float] = []
    for m in _NUM.finditer(text):
        try:
            v = _to_float(m.group(1))
        except ValueError:
            continue
        suffix = (m.group(2) or "").lower()
        if suffix:
            v *= _MULT.get(suffix, 1.0)
            if suffix in {"lpa"} and period is None:
                period = "year"
        nums.append(v)
    # A range like "8-10 LPA": the multiplier is written once, after the upper bound.
    if len(nums) >= 2 and nums[1] >= 1e5 and nums[0] < 1e3:
        m_list = list(_NUM.finditer(text))
        suffix = (m_list[1].group(2) or "").lower()
        nums[0] *= _MULT.get(suffix, 1.0)
        assumptions.append(f"Applied '{suffix}' multiplier to both ends of the range.")
    if not nums:
        return ParsedSalary(None, None, currency, period, ["No numeric amount found in salary text."])
    lo, hi = (min(nums[:2]), max(nums[:2])) if len(nums) >= 2 else (nums[0], nums[0])
    if currency is None:
        assumptions.append("Currency not stated in salary text.")
    if period is None:
        assumptions.append("Pay period not stated in salary text.")
    return ParsedSalary(lo, hi, currency, period, assumptions)


def to_monthly(amount: float, period: str, hours_per_week: float = 40.0, days_per_week: float = 5.0) -> tuple[float, list[str]]:
    notes: list[str] = []
    if period == "hour":
        notes.append(f"Hourly pay converted assuming {hours_per_week:g} h/week, 52 weeks/year.")
        return amount * hours_per_week * 52 / 12, notes
    if period == "day":
        notes.append(f"Daily pay converted assuming {days_per_week:g} days/week, 52 weeks/year.")
        return amount * days_per_week * 52 / 12, notes
    if period == "week":
        return amount * 52 / 12, notes
    if period == "month":
        return amount, notes
    if period == "year":
        return amount / 12, notes
    raise ValueError(f"unknown period {period!r}")


def normalize_employment_type(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip().lower()
    for canon, variants in EMPLOYMENT_TYPES.items():
        if v in variants or v.replace("_", " ") in variants:
            return canon
    return None


def _overlap(a: str | None, b: str | None) -> bool | None:
    if not a or not b:
        return None
    ta, tb = set(normalize_text(a).split()), set(normalize_text(b).split())
    return bool(ta & tb)


def compare_salary(
    offer: SalaryInput,
    references: list[SalaryReferenceInput],
    fx_rates_to: dict[str, float] | None = None,
) -> SalaryAssessment:
    """Compare an offer to comparable public references.

    ``fx_rates_to`` maps currency code -> multiplier into the offer currency,
    supplied by the caller with a stated date; when absent, mismatched
    currencies make the reference non-comparable.
    """
    assumptions: list[str] = []
    reasons: list[str] = []
    lo, hi, cur, per = offer.amount_min, offer.amount_max, offer.currency, offer.period
    if offer.text and (lo is None or cur is None or per is None):
        p = parse_salary_text(offer.text)
        lo = lo if lo is not None else p.amount_min
        hi = hi if hi is not None else p.amount_max
        cur = cur or p.currency
        per = per or p.period
        assumptions += p.assumptions
    if lo is None:
        return SalaryAssessment(status="no_offer", reasons=["No salary amount supplied."], assumptions=assumptions)
    hi = hi if hi is not None else lo
    if per is None:
        return SalaryAssessment(status="not_comparable", reasons=["Offer pay period unknown; cannot normalize."], assumptions=assumptions)
    cur = (cur or "").upper() or None
    lo_m, n1 = to_monthly(lo, per)
    hi_m, _ = to_monthly(hi, per)
    assumptions += n1
    mid = (lo_m + hi_m) / 2
    if not references:
        return SalaryAssessment(status="no_reference", offer_monthly=round(mid, 2), currency=cur, assumptions=assumptions,
                                reasons=["No public salary reference supplied; no comparison made."])
    if cur is None:
        return SalaryAssessment(status="not_comparable", offer_monthly=round(mid, 2), assumptions=assumptions,
                                reasons=["Offer currency unknown; cannot compare to references."])

    emp = normalize_employment_type(offer.employment_type)
    usable: list[tuple[float, float, str]] = []
    for r in references:
        label = r.source_name or r.source_url or "reference"
        rc = r.currency.upper()
        rate = 1.0
        if rc != cur:
            if not fx_rates_to or rc not in fx_rates_to:
                reasons.append(f"{label}: currency {rc} differs from offer {cur} and no exchange rate supplied.")
                continue
            rate = fx_rates_to[rc]
            assumptions.append(f"{label}: converted {rc}->{cur} at caller-supplied rate {rate}.")
        if _overlap(offer.role, r.role) is False:
            reasons.append(f"{label}: role '{r.role}' not comparable to '{offer.role}'.")
            continue
        if _overlap(offer.location, r.location) is False:
            reasons.append(f"{label}: location '{r.location}' not comparable to '{offer.location}'.")
            continue
        remp = normalize_employment_type(r.employment_type)
        if emp and remp and emp != remp:
            reasons.append(f"{label}: employment type {remp} differs from {emp}.")
            continue
        if offer.experience_years is not None and (r.experience_min is not None or r.experience_max is not None):
            emin = r.experience_min if r.experience_min is not None else 0
            emax = r.experience_max if r.experience_max is not None else 99
            if not (emin - 1 <= offer.experience_years <= emax + 1):
                reasons.append(f"{label}: experience band {emin}-{emax}y excludes {offer.experience_years}y.")
                continue
        if r.period not in PERIODS:
            reasons.append(f"{label}: unknown period {r.period}.")
            continue
        rl, n = to_monthly(r.low * rate, r.period)
        rh, _ = to_monthly(r.high * rate, r.period)
        assumptions += n
        usable.append((rl, rh, label))
        for field_name, val in (("role", r.role), ("location", r.location)):
            if not val:
                assumptions.append(f"{label}: {field_name} unspecified; assumed comparable.")
    if not usable:
        return SalaryAssessment(status="not_comparable", offer_monthly=round(mid, 2), currency=cur, assumptions=assumptions, reasons=reasons)

    ref_lo = min(u[0] for u in usable)
    ref_hi = max(u[1] for u in usable)
    if mid > ref_hi:
        status, dev = "above_range", mid / ref_hi
    elif mid < ref_lo:
        status, dev = "below_range", mid / ref_lo
    else:
        status, dev = "within_range", 1.0
    reasons.append(f"Compared against {len(usable)} comparable reference(s): {', '.join(u[2] for u in usable)}.")
    if status == "above_range" and dev >= 1.5:
        reasons.append("Offer is markedly above comparable references; this warrants verification but is not evidence of fraud.")
    return SalaryAssessment(
        status=status,
        offer_monthly=round(mid, 2),
        currency=cur,
        reference_low_monthly=round(ref_lo, 2),
        reference_high_monthly=round(ref_hi, 2),
        deviation_ratio=round(dev, 3),
        assumptions=sorted(set(assumptions)),
        reasons=reasons,
    )
