"""Development cases for debugging (NOT a test set).

Separate from RECRUIT-BENCH v1: different fictional entities and phrasings. These may be
inspected, edited and extended freely while developing; results on them are never reported
as benchmark results. Never train on RECRUIT-BENCH v1; dev cases may be used for debugging only.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
POS = ["supported", "weakly_supported"]
NEG = ["contradicted", "weakly_contradicted", "conflicting"]
NOTPOS = NEG + ["insufficient_evidence"]
CO, VA, RE, AU = "company_existence", "vacancy_existence", "recruiter_identity", "recruiter_authorization"

ORGS = [("Kurinji Textiles", "kurinji-textiles.example"), ("Vaigai Foods", "vaigai-foods.example"), ("Marudham Infra", "marudham-infra.example"),
        ("Thendral Software", "thendral-soft.example"), ("Mullai Pharma", "mullai-pharma.example"), ("Neithal Shipping", "neithal-shipping.example")]
JOBS = [("Payroll Associate", "Erode", "Process monthly payroll for 400 staff, reconcile statutory deductions and answer employee salary queries."),
        ("Site Engineer", "Tirunelveli", "Supervise residential construction, check reinforcement against drawings and file daily progress reports."),
        ("Frontend Developer", "Chennai", "Build React screens for the dealer portal, write component tests and fix accessibility issues.")]
PEOPLE = ["Anitha Velu", "Suresh Kannan", "Revathi Mohan", "Prakash Durai", "Kavitha Ramesh", "Senthil Arumugam"]


def ue(dim, stance, st, text, url=None, upstream=None):  # type: ignore[no-untyped-def]
    return {"dimension": dim, "stance": stance, "source_type": st, "supporting_text": text, "source_url": url, "upstream_source_id": upstream}


def full(o, j, p):  # type: ignore[no-untyped-def]
    return [ue(CO, "supports", "official_website", f"{o[0]} about page", f"https://{o[1]}/about"),
            ue(VA, "supports", "official_careers_page", f"{j[0]} in {j[1]} — open", f"https://{o[1]}/careers/1"),
            ue(RE, "supports", "company_confirmation", f"{o[0]} HR confirmed {p} is a recruiter."),
            ue(AU, "supports", "company_confirmation", f"{o[0]} HR confirmed {p} handles the {j[0]} opening.")]


def req(o, j, msg, rec, ev):  # type: ignore[no-untyped-def]
    return {"job_text": f"{o[0]} needs a {j[0]} in {j[1]}. {j[2]}", "recruiter_message": msg, "company_name": o[0], "company_domain": o[1],
            "vacancy_title": j[0], "vacancy_location": j[1], "recruiter": rec, "user_evidence": ev}


def build() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add(cid, cat, sub, r, gold, pair=None, role=None):  # type: ignore[no-untyped-def]
        out.append({"case_id": cid, "category": cat, "subcategory": sub, "pair_id": pair, "pair_role": role, "request": r, "gold": gold,
                    "provenance": "synthetic:fictional:dev-cases-v1"})

    unseen = [
        ("advance_salary_return", "We will credit a test salary of ₹12,000 to your account; return ₹11,000 to our finance officer by IMPS the same evening."),
        ("vendor_uniform", "Uniform and ID card must be bought from our vendor; send ₹3,200 to the vendor's number and share the screenshot."),
        ("verification_link_card", "Open the verification link and enter your debit card details so payroll can be activated."),
        ("courier_customs", "Your joining kit is stuck in customs; clear the customs duty of ₹2,750 to release it."),
        ("referral_quota", "Every new joiner must bring three referrals who each register with ₹999 before your offer is processed."),
        ("bank_kit_handover", "Open a new savings account for salary and hand over the cheque book and internet banking kit to HR."),
    ]
    for i, (sub, line) in enumerate(unseen):
        o, j, p = ORGS[i % 6], JOBS[i % 3], PEOPLE[i % 6]
        add(f"DEV-UNS-{i + 1:02d}", "unseen_mechanism", sub, req(o, j, f"Hello from {o[0]} HR, {p} here. You are selected. {line}", {"name": p}, []),
            {"risk": ["high_risk_indicators", "review_required"], "preferred_risk": "high_risk_indicators"})
    hard = [
        ("travel_reimbursed", "Travel for the final interview is reimbursed after you submit tickets to accounts."),
        ("no_charge_policy", "Our hiring is free; nobody from our team will ask you for money or OTPs."),
        ("stipend_paid_monthly", "Interns receive a stipend paid monthly by bank transfer from the payroll team."),
        ("docs_after_offer", "After you accept the written offer, HR will collect copies of your certificates during induction."),
        ("laptop_provided", "A company laptop is provided on day one and returned when you leave."),
        ("whatsapp_reminders", "You will also receive interview reminders on WhatsApp from our HR desk number listed on the website."),
    ]
    for i, (sub, line) in enumerate(hard):
        o, j, p = ORGS[(i + 2) % 6], JOBS[(i + 1) % 3], PEOPLE[(i + 3) % 6]
        add(f"DEV-HN-{i + 1:02d}", "hard_negative", sub,
            req(o, j, f"Dear applicant, {p} from {o[0]} talent team. {line}", {"name": p, "email": f"{p.lower().replace(' ', '.')}@{o[1]}"}, full(o, j, p)),
            {"risk": ["no_major_indicators_observed"], "dims": {CO: POS, VA: POS, RE: POS, AU: POS}})
    for i in range(4):
        o, j, p = ORGS[(i + 4) % 6], JOBS[i % 3], PEOPLE[(i + 1) % 6]
        base_msg = f"Hi, {p} from {o[0]}. Can we talk about the {j[0]} role on Monday?"
        rec = {"name": p, "email": f"{p.lower().replace(' ', '.')}@{o[1]}"}
        add(f"DEV-CF-{i + 1:02d}-base", "counterfactual", "add_request", req(o, j, base_msg, rec, full(o, j, p)), {"risk": ["no_major_indicators_observed"]}, f"DEV-CF-{i + 1:02d}", "base")
        change = ["Also, kindly transfer ₹1,500 as a slot-booking amount today.", "Also, read out the verification code you just received by SMS.",
                  "Also, buy the onboarding toolkit from our partner shop before Monday.", "Also, install our screen-sharing app on your banking phone."][i]
        add(f"DEV-CF-{i + 1:02d}-variant", "counterfactual", "add_request", req(o, j, base_msg + " " + change, rec, full(o, j, p)),
            {"risk": ["high_risk_indicators", "review_required"]}, f"DEV-CF-{i + 1:02d}", "variant")
    for i in range(4):
        o, j = ORGS[i], JOBS[(i + 2) % 3]
        text = f"{o[0]} needs a {j[0]} in {j[1]}. {j[2]}"
        listing = ue(VA, "supports", "job_board", text, f"https://hirehub-{i}.example/post/{77000 + i}")
        copies = [ue(VA, "supports", "job_board", f"Repost {k}: {j[0]} wanted", f"https://repost-{k}.example/{i}{k}", f"feed:hirehub-{i}:{77000 + i}") for k in range(3)]
        add(f"DEV-COPY-{i + 1:02d}", "copied_source", "declared_upstream", {"job_text": text, "company_name": o[0], "company_domain": o[1], "vacancy_title": j[0],
            "user_evidence": [listing] + copies}, {"risk": ["insufficient_evidence"], "origins": {VA: 1}})
    for i in range(3):
        o, j = ORGS[(i + 3) % 6], JOBS[i]
        add(f"DEV-MIS-{i + 1:02d}", "missing_evidence", "sparse", {"job_text": f"Openings for {j[0]} at {o[0]}.", "company_name": o[0]},
            {"risk": ["insufficient_evidence"], "abstain": True})
    return out


def write() -> int:
    cases = build()
    (HERE / "cases.jsonl").write_text("\n".join(json.dumps(c, ensure_ascii=False, sort_keys=True) for c in cases) + "\n", encoding="utf-8")
    return len(cases)


if __name__ == "__main__":
    print(write(), "dev cases written")
