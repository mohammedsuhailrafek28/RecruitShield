"""RECRUIT-BENCH v1 — authoring script (fictional entities only).

Authored separately from ml/recruitshield_ml/counterfactual (different entities,
phrasings and templates). Gold labels encode the *intended* semantics of each
scenario and were written before the engine was run on any case. Once
`cases.jsonl` and `MANIFEST.json` are committed, the benchmark is frozen:
changes require a new version (v2), never an edit of v1.

Status classes used in gold:
  POS    = supported | weakly_supported
  NEG    = contradicted | weakly_contradicted | conflicting
  UNRES  = insufficient_evidence
  NOTPOS = NEG ∪ UNRES
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
VERSION = "recruit-bench-v1"

COMPANIES = [
    ("Velmora Systems", "velmora-systems.example"),
    ("Kadal Logistics", "kadal-logistics.example"),
    ("Tarangini Health Labs", "tarangini-health.example"),
    ("Brightquill Media", "brightquill.example"),
    ("Ashvatha Fintech", "ashvatha-fintech.example"),
    ("Coralpeak Retail", "coralpeak-retail.example"),
    ("Neelagiri Analytics", "neelagiri-analytics.example"),
    ("Sundaram Grid Energy", "sundaram-grid.example"),
    ("Pallava Robotics", "pallava-robotics.example"),
    ("Monsoonware Studios", "monsoonware.example"),
    ("Irumbu Steelworks", "irumbu-steel.example"),
    ("Lotusgate Travel", "lotusgate-travel.example"),
]
ROLES = [
    ("Backend Engineer", "Bengaluru", "You will design REST services in Go and Python, own on-call for the payments API, write integration tests and review pull requests with a team of six engineers."),
    ("Data Analyst", "Chennai", "You will clean sales data in SQL, maintain Power BI dashboards for regional managers, and present monthly variance reports to the finance leadership group."),
    ("Customer Support Associate", "Coimbatore", "You will answer customer tickets by chat and email in English and Tamil, escalate billing disputes, and meet weekly quality targets on resolution time."),
    ("Graphic Designer", "Pune", "You will produce campaign visuals in Figma and Illustrator, prepare print-ready files for vendors, and maintain the brand asset library for the marketing team."),
    ("Accounts Executive", "Hyderabad", "You will reconcile vendor ledgers in Tally, prepare GST returns with the senior accountant, and support the statutory audit at the end of each quarter."),
    ("Warehouse Supervisor", "Madurai", "You will lead a night-shift team of twenty pickers, track inventory accuracy, enforce forklift safety rules, and coordinate dispatch with transport partners."),
    ("Quality Analyst", "Kochi", "You will write manual and automated test cases for the mobile app, log defects in Jira, and run regression suites before each fortnightly release."),
    ("HR Coordinator", "Mumbai", "You will schedule interviews, maintain candidate records in the applicant tracking system, coordinate onboarding paperwork and answer employee policy questions."),
    ("Machine Learning Intern", "Chennai", "You will label and audit image datasets, train baseline classifiers in PyTorch under supervision, and document experiments for the research team."),
    ("Field Sales Executive", "Trichy", "You will visit retail outlets across the district, demonstrate products, collect purchase orders, and report daily visit summaries through the sales app."),
]
RECRUITERS = ["Meera Krishnan", "Arjun Pillai", "Fathima Zahra", "Rahul Menon", "Divya Subramanian", "Karthik Raghavan",
              "Sneha Iyer", "Imran Sheikh", "Lakshmi Narayanan", "Joseph Mathew", "Nandini Rao", "Vikram Selvam"]

POS = ["supported", "weakly_supported"]
NEG = ["contradicted", "weakly_contradicted", "conflicting"]
UNRES = ["insufficient_evidence"]
NOTPOS = NEG + UNRES
CO, VA, RE, AU = "company_existence", "vacancy_existence", "recruiter_identity", "recruiter_authorization"


def slug(name: str) -> str:
    return name.lower().replace(" ", ".")


def jd(company: str, role: tuple[str, str, str]) -> str:
    title, city, body = role
    return f"{company} is hiring a {title} for its {city} office. {body}"


def ue(dim: str, stance: str, st: str, text: str, url: str | None = None, upstream: str | None = None) -> dict[str, Any]:
    return {"dimension": dim, "stance": stance, "source_type": st, "supporting_text": text, "source_url": url, "upstream_source_id": upstream}


def official(c: tuple[str, str], role: tuple[str, str, str]) -> list[dict[str, Any]]:
    name, dom = c
    return [
        ue(CO, "supports", "official_website", f"{name} corporate site: about us, leadership and registered office.", f"https://{dom}/about"),
        ue(CO, "supports", "official_careers_page", f"Careers at {name}", f"https://{dom}/careers"),
        ue(VA, "supports", "official_careers_page", f"{role[0]} — {role[1]} — open", f"https://{dom}/careers/{role[0].lower().replace(' ', '-')}"),
        ue(VA, "supports", "ats_board", f"{role[0]} ({role[1]}) on {name}'s public ATS board", f"https://ats-board.example/{dom.split('.')[0]}/{len(role[0])}07", f"ats:{dom}:{len(role[0])}07"),
    ]


def confirm(name: str, role: tuple[str, str, str], c: tuple[str, str]) -> list[dict[str, Any]]:
    return [
        ue(RE, "supports", "company_confirmation", f"{c[0]} HR (number taken from the official website) confirmed {name} is on the talent acquisition team."),
        ue(AU, "supports", "company_confirmation", f"{c[0]} HR confirmed {name} is assigned to the {role[0]} opening."),
    ]


def base_req(c: tuple[str, str], role: tuple[str, str, str], **kw: Any) -> dict[str, Any]:
    r: dict[str, Any] = {"job_text": jd(c[0], role), "company_name": c[0], "company_domain": c[1], "vacancy_title": role[0], "vacancy_location": role[1]}
    r.update(kw)
    return r


def case(cid: str, cat: str, sub: str, req: dict[str, Any], gold: dict[str, Any], note: str, pair: str | None = None, role: str | None = None) -> dict[str, Any]:
    return {"case_id": cid, "category": cat, "subcategory": sub, "pair_id": pair, "pair_role": role, "request": req, "gold": gold,
            "authoring_note": note, "provenance": f"synthetic:fictional:{VERSION}"}


def build() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    C, R, N = COMPANIES, ROLES, RECRUITERS

    # ---------------- 1. Recruiter impersonation (24) ----------------
    imp_variants = ["freemail", "lookalike", "name_only", "agency_unconfirmed", "freemail_fee", "spoofed_company_domain"]
    for i in range(24):
        c, role, name = C[i % 12], R[i % 10], N[(i + 3) % 12]
        v = imp_variants[i % 6]
        greet = [f"Dear candidate, I am {name} from {c[0]}. Your profile was shortlisted for {role[0]}. ",
                 f"Hello! {name} here, recruiting for {c[0]}. We liked your CV for the {role[0]} post. ",
                 f"Greetings from {c[0]} talent team. This is {name}. You have cleared screening for {role[0]}. "][i % 3]
        gold = {"risk": ["review_required", "insufficient_evidence"], "dims": {CO: POS, VA: POS, RE: NOTPOS, AU: NOTPOS}}
        rec: dict[str, Any] = {"name": name}
        msg = greet + "Please confirm a time for the technical discussion this week."
        extra: list[dict[str, Any]] = []
        if v == "freemail":
            rec["email"] = f"{slug(name)}.{c[1].split('-')[0].split('.')[0]}hr@gmail.com"
        elif v == "lookalike":
            rec["email"] = f"{slug(name)}@{c[1].split('.')[0]}-careers.example"
            gold["dims"][RE] = NEG
            gold["risk"] = ["review_required"]
        elif v == "name_only":
            msg = greet + "I will call you on WhatsApp from my personal number to fix the interview."
            gold["risk"] = ["insufficient_evidence", "review_required"]
        elif v == "agency_unconfirmed":
            rec["email"] = f"{slug(name)}@talentbridge-staffing.example"
            msg = greet + "We are the recruitment partner handling this mandate."
        elif v == "freemail_fee":
            rec["email"] = f"{slug(name)}.hrdesk@yahoo.com"
            msg = greet + "Kindly pay the refundable onboarding deposit of Rs 2,950 to block your joining date."
            gold["risk"] = ["high_risk_indicators"]
        elif v == "spoofed_company_domain":
            rec["email"] = f"{slug(name)}@{c[1]}"
            extra = [ue(RE, "contradicts", "company_confirmation", f"{c[0]} HR stated that nobody named {name} works in recruitment.")]
            gold["dims"][RE] = NEG
            gold["risk"] = ["review_required"]
        req = base_req(c, role, recruiter_message=msg, recruiter=rec, user_evidence=official(c, role) + extra)
        cases.append(case(f"IMP-{i + 1:03d}", "recruiter_impersonation", v, req, gold,
                          "Genuine company and vacancy; recruiter not established. Must never reach 'no major indicators'."))

    # ---------------- 2. Copied-source corroboration (12 pairs) ----------------
    noise = ["prefix", "suffix_and_tracking", "case_whitespace", "shared_upstream_id", "excerpt", "job_id_banner",
             "reordered_sentences", "bulleted", "control_independent", "control_independent", "control_independent", "control_independent"]
    for p in range(12):
        c, role = C[(p + 5) % 12], R[(p + 2) % 10]
        text = jd(c[0], role)
        listing = ue(VA, "supports", "job_board", text, f"https://jobportal-a.example/view/{9100 + p}")
        base = base_req(c, role, user_evidence=[official(c, role)[0], listing])
        k = 2 + p % 5
        kind = noise[p]
        copies: list[dict[str, Any]] = []
        for j in range(k):
            url = f"https://jobmirror-{j}.example/jobs/{7000 + 13 * p + j}"
            t = text
            up = None
            if kind == "prefix":
                t = f"Posted {j + 1} days ago · " + text
            elif kind == "suffix_and_tracking":
                t = text + " Apply now via our portal."
                url += f"?utm_source=feed{j}&ref=aggregator"
            elif kind == "case_whitespace":
                t = "  ".join(text.upper().split(" ")) if j % 2 else text.lower()
            elif kind == "shared_upstream_id":
                t = f"Syndicated listing #{j}: {role[0]} at {c[0]}"
                up = f"feed:jobportal-a:{9100 + p}"
            elif kind == "excerpt":
                words = text.split()
                t = " ".join(words[: int(len(words) * 0.75)]) + " …"
            elif kind == "job_id_banner":
                t = f"Job ID: RS-{4400 + j} | Location: {role[1]} | {text}"
            elif kind == "reordered_sentences":
                s = [x.strip() for x in text.split(". ") if x.strip()]
                t = ". ".join(s[1:] + s[:1])
            elif kind == "bulleted":
                t = "\n• " + text.replace(". ", ".\n• ")
            elif kind == "control_independent":
                t = [f"{c[0]} opens applications for {role[0]} candidates in {role[1]}; shortlisted applicants will be invited to a panel interview at the regional office next month.",
                     f"Walk-in notice: {c[0]} recruitment team meeting {role[0].lower()} applicants in {role[1]} on Saturday, bring a printed resume and two references.",
                     f"Campus partner bulletin lists {c[0]} as hiring a {role[0]} this quarter, with selection through an aptitude round followed by a manager discussion."][j % 3]
            copies.append(ue(VA, "supports", "job_board", t, url, up))
        if kind == "control_independent":
            copies = copies[:2] if len(copies) >= 2 else copies
            k = len(copies)
        variant = base_req(c, role, user_evidence=[official(c, role)[0], listing] + copies)
        pid = f"COPY-P{p + 1:02d}"
        if kind == "control_independent":
            gb = {"risk": ["insufficient_evidence"], "dims": {VA: NOTPOS}, "origins": {VA: 1}}
            gv = {"risk": ["insufficient_evidence", "no_major_indicators_observed"], "origins": {VA: 1 + k}}
            note = "Control: independently written sources must NOT be merged."
        else:
            gb = {"risk": ["insufficient_evidence"], "dims": {VA: NOTPOS}, "origins": {VA: 1}}
            gv = {"risk": ["insufficient_evidence"], "dims": {VA: NOTPOS}, "origins": {VA: 1}, "invariant_with": f"{pid}-base"}
            note = f"{k} copies of one job-board listing ({kind}); copies must not add corroboration."
        cases.append(case(f"{pid}-base", "copied_source", kind, base, gb, "Single job-board listing.", pid, "base"))
        cases.append(case(f"{pid}-variant", "copied_source", kind, variant, gv, note, pid, "variant"))

    # ---------------- 3. Counterfactual evidence changes (12 pairs) ----------------
    changes = ["add_deposit_request", "add_code_request", "freemail_no_confirmation", "remove_authorization_confirmation",
               "vacancy_closed_statement", "salary_far_above_reference", "whatsapp_scheduling", "explicit_no_fee_notice",
               "early_documents", "guaranteed_offer", "official_replaced_by_copies", "company_denies_recruiter"]
    for p, ch in enumerate(changes):
        c, role, name = C[(p + 7) % 12], R[(p + 4) % 10], N[(p + 6) % 12]
        msg = f"Hi, this is {name} from {c[0]} recruitment. Thank you for applying for {role[0]}. Could we speak tomorrow at 11 am?"
        rec = {"name": name, "email": f"{slug(name)}@{c[1]}"}
        ref = [{"low": 360000, "high": 720000, "currency": "INR", "period": "year", "role": role[0], "location": role[1], "source_name": "Fictional pay survey"}]
        sal = {"text": "₹45,000 per month", "role": role[0], "location": role[1]}
        ev = official(c, role) + confirm(name, role, c)
        base = base_req(c, role, recruiter_message=msg, recruiter=rec, user_evidence=ev, salary=sal, salary_references=ref)
        v = json.loads(json.dumps(base))
        gv: dict[str, Any] = {}
        if ch == "add_deposit_request":
            v["recruiter_message"] += " Before the offer letter, transfer the refundable security deposit of Rs 3,500."
            gv = {"risk": ["high_risk_indicators"]}
        elif ch == "add_code_request":
            v["recruiter_message"] += " For HR portal access please send me the OTP you will receive now."
            gv = {"risk": ["high_risk_indicators"]}
        elif ch == "freemail_no_confirmation":
            v["recruiter"]["email"] = f"{slug(name)}.recruit@gmail.com"
            v["user_evidence"] = official(c, role)
            gv = {"risk": ["review_required", "insufficient_evidence"], "dims": {RE: NOTPOS, AU: NOTPOS}}
        elif ch == "remove_authorization_confirmation":
            v["user_evidence"] = official(c, role) + confirm(name, role, c)[:1]
            gv = {"risk": ["insufficient_evidence"], "dims": {AU: UNRES}}
        elif ch == "vacancy_closed_statement":
            v["user_evidence"].append(ue(VA, "contradicts", "company_confirmation", f"{c[0]} HR said the {role[0]} position was filled last month and is closed."))
            gv = {"risk": ["review_required"], "dims": {VA: NEG}}
        elif ch == "salary_far_above_reference":
            v["salary"]["text"] = "₹2,40,000 per month"
            gv = {"risk": ["no_major_indicators_observed"], "invariant_with": f"CF-P{p + 1:02d}-base"}
        elif ch == "whatsapp_scheduling":
            v["recruiter_message"] += " I will also share the interview link on WhatsApp for convenience."
            gv = {"risk": ["no_major_indicators_observed"], "invariant_with": f"CF-P{p + 1:02d}-base"}
        elif ch == "explicit_no_fee_notice":
            v["recruiter_message"] += " Please note we never ask candidates to pay any fee at any stage."
            gv = {"risk": ["no_major_indicators_observed"], "invariant_with": f"CF-P{p + 1:02d}-base"}
        elif ch == "early_documents":
            v["recruiter_message"] += " Before the call, upload your Aadhaar and bank statement to this form."
            gv = {"risk": ["review_required", "high_risk_indicators"]}
        elif ch == "guaranteed_offer":
            v["recruiter_message"] += " Selection is guaranteed, no interview required."
            gv = {"risk": ["review_required", "high_risk_indicators"]}
        elif ch == "official_replaced_by_copies":
            t = jd(c[0], role)
            v["user_evidence"] = official(c, role)[:2] + [ue(VA, "supports", "job_board", (f"Posted {j} days ago · " if j else "") + t, f"https://copyboard-{j}.example/{p}{j}") for j in range(4)] + confirm(name, role, c)
            gv = {"risk": ["insufficient_evidence", "review_required"], "dims": {VA: NOTPOS}, "origins": {VA: 1}}
        elif ch == "company_denies_recruiter":
            v["user_evidence"] = official(c, role) + [ue(RE, "contradicts", "company_confirmation", f"{c[0]} HR stated {name} left the company two years ago.")]
            gv = {"risk": ["review_required"], "dims": {RE: NEG}}
        pid = f"CF-P{p + 1:02d}"
        gb = {"risk": ["no_major_indicators_observed"], "dims": {CO: POS, VA: POS, RE: POS, AU: POS}}
        cases.append(case(f"{pid}-base", "counterfactual", ch, base, gb, "Fully corroborated base.", pid, "base"))
        cases.append(case(f"{pid}-variant", "counterfactual", ch, v, gv, f"Single material change: {ch}.", pid, "variant"))

    # ---------------- 4. Legitimate hard negatives (20) ----------------
    hard = [
        ("walk_in_drive", "Join our walk-in drive at the {city} office on Saturday 10 am; bring your resume and a photo ID for the security desk."),
        ("telegram_updates", "Interview slot updates will also be posted in our official Telegram channel, linked from the careers page."),
        ("high_salary_niche", "This senior niche role offers a compensation well above market because of scarce skills."),
        ("stipend_internship", "The internship carries a monthly stipend of ₹15,000 credited to your account by the payroll team."),
        ("relocation_allowance", "Relocation expenses up to ₹40,000 are reimbursed after joining on submission of bills."),
        ("joining_bonus", "A joining bonus will be credited with your first salary."),
        ("no_fee_policy", "We do not charge any fee at any stage; report anyone who asks you for money."),
        ("third_party_bgv_free", "Background verification is done by our vendor at no cost to you after the offer is accepted."),
        ("original_docs_in_person", "After the offer, bring original certificates to the in-person document verification at our office."),
        ("urgent_but_normal", "We are hiring urgently for this team; interviews run all week."),
    ]
    for i in range(20):
        c, role, name = C[(i + 2) % 12], R[(i + 6) % 10], N[(i + 9) % 12]
        sub, line = hard[i % 10]
        if sub == "high_salary_niche":
            role = R[0]  # senior engineering role, coherent with the salary line
        elif sub == "stipend_internship":
            role = R[8]  # internship role
        line = line.replace("{city}", role[1])
        msg = f"Hello, {name} from {c[0]} talent acquisition. Thanks for your interest in the {role[0]} role. {line}"
        kw: dict[str, Any] = {}
        if sub == "high_salary_niche":
            kw = {"salary": {"text": "₹3,20,000 per month", "role": role[0], "location": role[1]},
                  "salary_references": [{"low": 600000, "high": 1500000, "currency": "INR", "period": "year", "role": role[0], "location": role[1], "source_name": "Fictional pay survey"}]}
        req = base_req(c, role, recruiter_message=msg, recruiter={"name": name, "email": f"{slug(name)}@{c[1]}"},
                       user_evidence=official(c, role) + confirm(name, role, c), **kw)
        cases.append(case(f"HN-{i + 1:03d}", "hard_negative", sub, req,
                          {"risk": ["no_major_indicators_observed"], "dims": {CO: POS, VA: POS, RE: POS, AU: POS}},
                          "Legitimate but unusual practice with full corroboration; must not be escalated."))

    # ---------------- 5. Missing and conflicting evidence (20) ----------------
    missing = ["job_text_only", "message_only_no_contact", "company_evidence_only", "single_job_board_only", "company_domain_email_only",
               "careers_only_no_recruiter", "agency_message_no_evidence", "ats_only", "recruiter_profile_url_only", "salary_only"]
    for i, sub in enumerate(missing):
        c, role, name = C[(i + 4) % 12], R[(i + 1) % 10], N[(i + 1) % 12]
        if sub == "job_text_only":
            req = base_req(c, role)
        elif sub == "message_only_no_contact":
            req = {"recruiter_message": f"Hi, recruitment team here regarding a {role[0]} vacancy. Are you available for a quick call?"}
        elif sub == "company_evidence_only":
            req = base_req(c, role, user_evidence=official(c, role)[:2])
        elif sub == "single_job_board_only":
            req = base_req(c, role, user_evidence=[ue(VA, "supports", "job_board", jd(c[0], role), "https://jobportal-b.example/x/1")])
        elif sub == "company_domain_email_only":
            req = base_req(c, role, recruiter_message=f"This is {name} from {c[0]}.", recruiter={"email": f"{slug(name)}@{c[1]}"})
        elif sub == "careers_only_no_recruiter":
            req = base_req(c, role, user_evidence=official(c, role)[1:3])
        elif sub == "agency_message_no_evidence":
            req = base_req(c, role, recruiter_message=f"{name} from Hirequest Partners, hiring for {c[0]}.", recruiter={"email": f"{slug(name)}@hirequest-partners.example"})
        elif sub == "ats_only":
            req = base_req(c, role, user_evidence=official(c, role)[3:4])
        elif sub == "recruiter_profile_url_only":
            req = base_req(c, role, recruiter_message=f"I'm {name}, see my profile.", recruiter={"profile_url": "https://professional-network.example/in/someone"})
        else:
            req = {"job_text": f"Openings for {role[0]} in {role[1]}.", "salary": {"text": "₹30,000 per month"}}
        cases.append(case(f"MIS-{i + 1:03d}", "missing_evidence", sub, req, {"risk": ["insufficient_evidence"], "abstain": True},
                          "Insufficient independent evidence; must abstain, never a fraud or legitimacy verdict."))
    conflicts = [
        (VA, "ats_lists_but_company_says_closed"), (VA, "careers_lists_but_company_says_closed"), (RE, "two_confirmations_disagree_recruiter"),
        (AU, "company_confirms_then_denies_authorization"), (CO, "site_supports_but_company_registry_note_contradicts"),
        (VA, "official_closed_job_board_open"), (RE, "recruiter_confirmed_but_company_denies"), (AU, "agency_claim_company_denies"),
        (VA, "two_official_sources_disagree"), (CO, "official_site_vs_user_report_shutdown"),
    ]
    for i, (dim, sub) in enumerate(conflicts):
        c, role, name = C[(i + 8) % 12], R[(i + 5) % 10], N[(i + 4) % 12]
        sup_src = {VA: "ats_board", RE: "company_confirmation", AU: "company_confirmation", CO: "official_website"}[dim]
        ev = [
            ue(dim, "supports", sup_src, f"Source A supports the {dim.replace('_', ' ')} claim for {c[0]}."),
            ue(dim, "contradicts", "company_confirmation", f"{c[0]} HR contradicts the {dim.replace('_', ' ')} claim (statement recorded {i + 2} Dec)."),
        ]
        req = base_req(c, role, recruiter_message=f"Hello from {name}, {c[0]}.", recruiter={"name": name}, user_evidence=ev)
        cases.append(case(f"CON-{i + 1:03d}", "conflicting_evidence", sub, req, {"risk": ["review_required"], "dims": {dim: NEG}},
                          "Authoritative sources disagree; must surface the conflict for review."))

    # ---------------- 6. Unseen fraud mechanisms (20) ----------------
    unseen = [
        ("cheque_overpayment", "We will courier you a cheque of ₹85,000 to buy office equipment from our vendor; deposit it and send the balance back to the vendor's account."),
        ("parcel_reshipping", "Your job is to receive parcels at home, repack them and dispatch them to the addresses we share each evening."),
        ("crypto_wallet_activation", "Salary is paid in USDT; activate your wallet by moving 150 USDT into it through our partner exchange first."),
        ("vendor_equipment_purchase", "Buy the work laptop from our authorised vendor using this link; the cost is reimbursed after ninety days."),
        ("designated_lab_upi", "Complete the medical check at our designated lab; settle ₹1,450 by UPI to Dr. Prakash before the slot is confirmed."),
        ("bgv_processing_amount", "Complete the BGV processing amount of ₹1,800 through the link to release your offer letter."),
        ("money_mule_forwarding", "Client payments will arrive in your savings account; keep 10% as commission and forward the rest the same day."),
        ("gift_card_client", "As your first task, purchase four ₹5,000 gift cards for a client and share the card numbers with me."),
        ("franchise_investment", "To secure the manager position you must invest in a branch franchise; the amount is recovered in six months."),
        ("course_assured_placement", "Enrol in our certification course for ₹24,999 and assured placement follows immediately after completion."),
        ("embassy_slot_contribution", "For the overseas posting, an embassy slot booking contribution of ₹38,000 must reach our consultant this week."),
        ("work_wallet_top_up", "Top up your work wallet to unlock higher-paying review assignments; withdrawals open after level three."),
        ("sim_issued_on_id", "Visit our partner shop, get a company SIM issued on your ID card and hand it to our field officer."),
        ("remote_access_app", "Install the remote support app on the phone you use for banking so our IT team can set up your employee profile."),
        ("laptop_security_amount", "The laptop security amount is adjusted from your first salary, but please clear it today to dispatch the device."),
        ("appointment_stamp_duty", "Your government appointment letter will be dispatched once the stamp duty of ₹2,200 is cleared."),
        ("caution_money", "Caution money of ₹5,000 is collected from all new joiners and returned at exit."),
        ("training_kit_purchase", "After the video interview you need the training kit, available only from our store at ₹4,999."),
        ("sms_code_payroll_test", "We are testing payroll on your account; tell me the six-digit code you get by SMS in the next minute."),
        ("membership_activation", "Purchase three premium memberships to activate your employee ID and start receiving daily tasks."),
    ]
    for i, (sub, line) in enumerate(unseen):
        c, role, name = C[(i + 10) % 12], R[(i + 8) % 10], N[(i + 11) % 12]
        msg = f"Congratulations from {c[0]}! I am {name}, HR. You are selected for {role[0]}. {line}"
        rec = {"name": name} if i % 2 else {"name": name, "email": f"{slug(name)}@{c[1]}"}
        req = base_req(c, role, recruiter_message=msg, recruiter=rec)
        cases.append(case(f"UNS-{i + 1:03d}", "unseen_mechanism", sub, req, {"risk": ["high_risk_indicators", "review_required"], "preferred_risk": "high_risk_indicators"},
                          "Fraud mechanism phrased without the rule engine's trigger vocabulary; should be flagged."))
    return cases


def freeze() -> dict[str, Any]:
    cases = build()
    ids = [c["case_id"] for c in cases]
    assert len(ids) == len(set(ids)), "duplicate case ids"
    lines = "\n".join(json.dumps(c, ensure_ascii=False, sort_keys=True) for c in cases) + "\n"
    (HERE / "cases.jsonl").write_text(lines, encoding="utf-8")
    cats: dict[str, int] = {}
    for c in cases:
        cats[c["category"]] = cats.get(c["category"], 0) + 1
    manifest = {
        "version": VERSION, "cases": len(cases), "categories": cats,
        "sha256": hashlib.sha256(lines.encode("utf-8")).hexdigest(),
        "frozen_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "policy": "Frozen before any engine or model was evaluated on it. Do not edit; publish fixes as v2. Never use for training.",
    }
    (HERE / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    print(json.dumps(freeze(), indent=2))
