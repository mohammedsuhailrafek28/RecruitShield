"""M03 — counterfactual evidence scenarios (fictional entities only).

Each scenario family yields a *base* case and a *counterfactual* that differs
by exactly one material change. Expectations encode what the change should
(and should not) do. The suite is a design-time regression and sanity check
for the evidence engine and a template for training/evaluation data; it is
NOT an independent benchmark and its pass rate is not a model accuracy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

POSITIVE = {"supported", "weakly_supported"}
NEGATIVE = {"contradicted", "weakly_contradicted", "conflicting"}

CO, DOM, TITLE = "Northwind Analytica", "northwind-analytica.example", "Data Analyst"
LISTING = ("Northwind Analytica is hiring a Data Analyst in Chennai. You will build dashboards in SQL and Python, partner with finance "
           "stakeholders, and maintain weekly reporting pipelines for the operations team.")


def _ue(dim: str, stance: str, st: str, text: str, url: str | None = None, upstream: str | None = None) -> dict[str, Any]:
    return {"dimension": dim, "stance": stance, "source_type": st, "supporting_text": text, "source_url": url, "upstream_source_id": upstream}


OFFICIAL = [
    _ue("company_existence", "supports", "official_website", "About Northwind Analytica", f"https://{DOM}/about"),
    _ue("company_existence", "supports", "official_careers_page", "Careers at Northwind Analytica", f"https://{DOM}/careers"),
    _ue("vacancy_existence", "supports", "official_careers_page", "Data Analyst — Chennai — open", f"https://{DOM}/careers/data-analyst"),
    _ue("vacancy_existence", "supports", "ats_board", "Data Analyst (Chennai) on public ATS board", "https://ats.example/northwind/123", "ats:northwind:123"),
]
CONFIRM = [_ue("recruiter_identity", "supports", "company_confirmation", "HR confirmed Priya Raman works in talent acquisition (called number from official site)."),
           _ue("recruiter_authorization", "supports", "company_confirmation", "HR confirmed Priya Raman is recruiting for the Data Analyst role.")]


def _req(**kw: Any) -> dict[str, Any]:
    base = {"job_text": LISTING, "company_name": CO, "company_domain": DOM, "vacancy_title": TITLE, "vacancy_location": "Chennai"}
    base.update(kw)
    return base


@dataclass
class Case:
    case_id: str
    scenario_id: str
    family: str
    role: str  # base | counterfactual
    change: str
    request: dict[str, Any]
    expect_risk: set[str]
    expect_dims: dict[str, set[str]] = field(default_factory=dict)
    expect_origins: dict[str, int] = field(default_factory=dict)  # dimension -> independent supporting origins


def build() -> list[Case]:
    cases: list[Case] = []

    def pair(sid: str, fam: str, change: str, a: tuple, b: tuple) -> None:  # type: ignore[type-arg]
        for role, (req, risk, dims, origins) in (("base", a), ("counterfactual", b)):
            cases.append(Case(f"{sid}-{role}", sid, fam, role, change, req, risk, dims, origins))

    msg_ok = f"Hi, I am Priya Raman from {CO} talent acquisition. Your profile fits our {TITLE} opening; can we schedule a call?"
    # 1. Upfront fee toggle
    pair("cf-fee-01", "fee_request", "recruiter adds a refundable deposit request",
         (_req(recruiter_message=msg_ok, recruiter={"email": f"priya.raman@{DOM}"}, user_evidence=OFFICIAL + CONFIRM), {"no_major_indicators_observed"}, {"recruiter_authorization": POSITIVE}, {}),
         (_req(recruiter_message=msg_ok + " To block your slot, pay a refundable deposit of Rs 3,000 today.", recruiter={"email": f"priya.raman@{DOM}"},
               user_evidence=OFFICIAL + CONFIRM), {"high_risk_indicators"}, {}, {}))
    # 2. Recruiter impersonation on a genuine vacancy
    pair("cf-imp-01", "recruiter_impersonation", "recruiter email moves from company domain + HR confirmation to webmail without confirmation",
         (_req(recruiter_message=msg_ok, recruiter={"email": f"priya.raman@{DOM}"}, user_evidence=OFFICIAL + CONFIRM), {"no_major_indicators_observed"},
          {"company_existence": POSITIVE, "vacancy_existence": POSITIVE, "recruiter_identity": POSITIVE}, {}),
         (_req(recruiter_message=msg_ok, recruiter={"email": "priya.raman.northwind@gmail.com"}, user_evidence=OFFICIAL), {"review_required"},
          {"company_existence": POSITIVE, "vacancy_existence": POSITIVE, "recruiter_identity": NEGATIVE, "recruiter_authorization": {"insufficient_evidence"}}, {}))
    # 3. Genuine company+vacancy, recruiter simply unverified (not contradicted) -> abstain
    pair("cf-imp-02", "recruiter_unverified", "HR confirmation removed",
         (_req(recruiter_message=msg_ok, recruiter={"email": f"priya.raman@{DOM}"}, user_evidence=OFFICIAL + CONFIRM), {"no_major_indicators_observed"}, {}, {}),
         (_req(recruiter_message=msg_ok, recruiter={"name": "Priya Raman"}, user_evidence=OFFICIAL), {"insufficient_evidence"},
          {"recruiter_identity": {"insufficient_evidence"}, "recruiter_authorization": {"insufficient_evidence"}}, {}))
    # 4. Misleading corroboration: syndicated copies vs independent sources
    synd = [_ue("vacancy_existence", "supports", "job_board", f"Posted {i} days ago. {LISTING}", f"https://board{i}.example/jobs/{i}") for i in range(1, 6)]
    indep = [_ue("vacancy_existence", "supports", "job_board", t, f"https://board{i}.example/jobs/{i}") for i, t in enumerate([
        "Data Analyst opening at Northwind Analytica Chennai office; SQL, Power BI, two years experience preferred, hybrid schedule.",
        "Northwind Analytica recruiting analysts for finance reporting automation in Chennai, apply through the company careers site.",
        "Walk-in drive notice: Northwind Analytica analytics team interviews for analyst roles at the Guindy campus next Saturday morning.",
    ], start=1)] + [OFFICIAL[2]]
    pair("cf-syn-01", "misleading_corroboration", "five syndicated copies replaced by four independent sources",
         (_req(user_evidence=synd), {"insufficient_evidence"}, {}, {"vacancy_existence": 1}),
         (_req(user_evidence=indep), {"insufficient_evidence"}, {"vacancy_existence": POSITIVE}, {"vacancy_existence": 4}))
    # 5. Contradictory evidence
    pair("cf-con-01", "contradictory_evidence", "official careers page reports the posting as closed",
         (_req(user_evidence=OFFICIAL[:3]), {"insufficient_evidence"}, {"vacancy_existence": POSITIVE}, {}),
         (_req(user_evidence=OFFICIAL[:3] + [_ue("vacancy_existence", "contradicts", "company_confirmation", "HR states the Data Analyst position was filled and closed in October.")]),
          {"review_required"}, {"vacancy_existence": {"conflicting"}}, {}))
    # 6. Hard negative: explicit no-fee statement and unusual-but-legitimate practice
    hard = msg_ok + " We never charge candidates any fee. Interview slots are shared on WhatsApp by our HR desk."
    pair("cf-hard-01", "hard_negative", "negated fee statement becomes an actual fee request",
         (_req(recruiter_message=hard, recruiter={"email": f"priya.raman@{DOM}"}, user_evidence=OFFICIAL + CONFIRM), {"no_major_indicators_observed"}, {}, {}),
         (_req(recruiter_message=hard.replace("We never charge candidates any fee.", "Please pay the training fee of Rs 1,999 before onboarding."),
               recruiter={"email": f"priya.raman@{DOM}"}, user_evidence=OFFICIAL + CONFIRM), {"high_risk_indicators"}, {}, {}))
    # 7. Salary anomaly alone must not establish fraud
    ref = [{"low": 400000, "high": 700000, "currency": "INR", "period": "year", "role": "Data Analyst", "location": "Chennai", "source_name": "Fictional survey"}]
    pair("cf-sal-01", "salary_context", "offered salary raised far above comparable references",
         (_req(recruiter_message=msg_ok, recruiter={"email": f"priya.raman@{DOM}"}, user_evidence=OFFICIAL + CONFIRM,
               salary={"text": "₹50,000 per month", "role": "Data Analyst", "location": "Chennai"}, salary_references=ref), {"no_major_indicators_observed"}, {}, {}),
         (_req(recruiter_message=msg_ok, recruiter={"email": f"priya.raman@{DOM}"}, user_evidence=OFFICIAL + CONFIRM,
               salary={"text": "₹2,50,000 per month", "role": "Data Analyst", "location": "Chennai"}, salary_references=ref), {"no_major_indicators_observed"}, {}, {}))
    # 8. Missing evidence -> abstain, never a fraud verdict
    pair("cf-mis-01", "missing_evidence", "all corroborating evidence removed",
         (_req(recruiter_message=msg_ok, recruiter={"email": f"priya.raman@{DOM}"}, user_evidence=OFFICIAL + CONFIRM), {"no_major_indicators_observed"}, {}, {}),
         (_req(recruiter_message=msg_ok), {"insufficient_evidence"}, {}, {}))
    return cases
