"""G07 — salary normalization."""

import pytest

from recruitshield.core.schemas import SalaryInput, SalaryReferenceInput
from recruitshield.salary.normalize import compare_salary, normalize_employment_type, parse_salary_text, to_monthly


@pytest.mark.parametrize(
    "text,lo,hi,cur,per",
    [
        ("8-10 LPA", 800_000, 1_000_000, "INR", "year"),
        ("₹25,000 - 30,000 per month", 25_000, 30_000, "INR", "month"),
        ("$40/hr", 40, 40, "USD", "hour"),
        ("Rs. 4.5 lakh per annum", 450_000, 450_000, "INR", "year"),
        ("USD 60k-80k annually", 60_000, 80_000, "USD", "year"),
        ("€500 weekly", 500, 500, "EUR", "week"),
    ],
)
def test_parse(text, lo, hi, cur, per):
    p = parse_salary_text(text)
    assert (p.amount_min, p.amount_max, p.currency, p.period) == (lo, hi, cur, per)


def test_parse_reports_missing_context():
    p = parse_salary_text("50000")
    assert p.currency is None and p.period is None
    assert any("Currency" in a for a in p.assumptions) and any("period" in a for a in p.assumptions)


def test_period_conversion():
    assert to_monthly(1_200_000, "year")[0] == 100_000
    m, notes = to_monthly(10, "hour")
    assert round(m, 2) == round(10 * 40 * 52 / 12, 2) and notes


def test_employment_type_normalization():
    assert normalize_employment_type("Full-Time") == "full_time"
    assert normalize_employment_type("Intern") == "internship"
    assert normalize_employment_type("gig") is None


REF = SalaryReferenceInput(low=400_000, high=700_000, currency="INR", period="year", role="Data Analyst", location="Chennai",
                           experience_min=0, experience_max=3, employment_type="full time", source_name="Fictional Survey 2026")


def test_within_and_above_range_are_context_only():
    within = compare_salary(SalaryInput(text="₹45,000 per month", role="Data Analyst", location="Chennai", experience_years=1), [REF])
    assert within.status == "within_range"
    above = compare_salary(SalaryInput(text="₹1,50,000 per month", role="Data Analyst", location="Chennai", experience_years=1), [REF])
    assert above.status == "above_range" and above.deviation_ratio > 1.5
    assert "never establish fraud" in above.note
    assert any("not evidence of fraud" in r for r in above.reasons)


def test_non_comparable_contexts_are_excluded():
    assert compare_salary(SalaryInput(text="Rs 45000 per month", role="Nurse"), [REF]).status == "not_comparable"
    assert compare_salary(SalaryInput(text="Rs 45000 per month", location="Mumbai"), [REF]).status == "not_comparable"
    assert compare_salary(SalaryInput(text="Rs 45000 per month", experience_years=10), [REF]).status == "not_comparable"
    assert compare_salary(SalaryInput(text="Rs 45000 per month", employment_type="internship"), [REF]).status == "not_comparable"


def test_currency_requires_explicit_rate():
    usd = compare_salary(SalaryInput(text="$700 per month"), [REF])
    assert usd.status == "not_comparable" and any("no exchange rate" in r for r in usd.reasons)
    conv = compare_salary(SalaryInput(text="$700 per month"), [REF.model_copy(update={"currency": "INR"})], fx_rates_to={})
    assert conv.status == "not_comparable"
    ref_usd = REF.model_copy(update={"currency": "USD", "low": 6000, "high": 9000})
    ok = compare_salary(SalaryInput(text="₹50,000 per month"), [ref_usd], fx_rates_to={"USD": 83.0})
    assert ok.status == "within_range" and any("caller-supplied rate" in a for a in ok.assumptions)


def test_no_reference_and_no_offer():
    assert compare_salary(SalaryInput(text="8 LPA"), []).status == "no_reference"
    assert compare_salary(SalaryInput(), [REF]).status == "no_offer"
    assert compare_salary(SalaryInput(amount_min=5000), [REF]).status == "not_comparable"


def test_unknown_offer_currency_is_not_comparable():
    r = compare_salary(SalaryInput(text="45,000 per month"), [REF])
    assert r.status == "not_comparable" and "currency unknown" in r.reasons[0]
