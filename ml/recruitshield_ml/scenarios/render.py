"""Render a Scenario's observable evidence and context into case text.

Each slot value has several phrasings. The phrasing index is chosen from (family, slot), so the two members of a
counterfactual pair use the same wording everywhere except the sentence of the changed variable. HiddenTruth is never
rendered. Wording avoids label vocabulary (scam, fraud, legitimate, suspicious, red flag, verified-as-answer lines).
"""

from __future__ import annotations

import hashlib
import random

from .schema import Scenario

T = dict[str, list[str]]

# ---- context sentences ----------------------------------------------------------------------------------------
VIA = {
    "email": ["by email", "in an email", "over email"],
    "job_board_message": ["through the messaging feature of {board}", "in a message sent through {board}"],
    "messaging_app": ["on a messaging app", "in a chat on a messaging app"],
    "phone_call_notes": ["by phone, and the candidate took notes during the call", "in a phone call that the candidate wrote up afterwards"],
}

INTRO: T = {
    "posting": [
        "{A_role} vacancy at {co} in {city} was found on {board}; the contact named in it is {rn}.",
        "The candidate came across an advert on {board} for {a_role} at {co}, based in {city}, listing {rn} as the contact.",
        "An advert for {a_role} with {co} ({city}) was posted on {board}, and the candidate applied {via} to {rn}.",
        "While browsing {board}, the candidate saw {co} hiring {a_role} in {city}, with applications going to {rn}.",
    ],
    "first_contact": [
        "{rn} contacted the candidate {via} about {a_role} position with {co} in {city}.",
        "Out of the blue, {rn} reached out {via} to offer the candidate {a_role} role at {co}, {city}.",
        "The first message came from {rn} {via}, introducing {a_role} opening at {co} in {city}.",
        "{rn} got in touch {via}, saying {co} wanted to talk to the candidate about {a_role} job in {city}.",
    ],
    "interview_scheduling": [
        "After the candidate applied, {rn} got in touch {via} to set up an interview for the {role} role at {co}.",
        "{rn} wrote {via} to arrange an interview for the {role} position at {co} in {city}.",
        "Following an application for the {role} job at {co}, {rn} proposed interview times {via}.",
        "An interview for the {role} vacancy at {co} ({city}) was being arranged by {rn} {via}.",
    ],
    "offer": [
        "{rn} sent the candidate a written offer {via} for the {role} position at {co} in {city}.",
        "After two interviews, an offer for the {role} role at {co} arrived from {rn} {via}.",
        "The candidate received an offer {via} from {rn} for {a_role} job with {co}, {city}.",
        "{rn} confirmed {via} that {co} would like to hire the candidate as {a_role} in {city}.",
    ],
    "onboarding": [
        "The candidate accepted an offer as {a_role} at {co} in {city}, and {rn} is coordinating the first weeks {via}.",
        "Onboarding for the new {role} job at {co} is being handled by {rn}, who has been in contact {via}.",
        "With the {role} offer from {co} signed, {rn} sent start-date paperwork {via}.",
        "The candidate starts soon as {a_role} at {co} ({city}); {rn} has been sending onboarding steps {via}.",
    ],
}

SALARY: T = {
    "market": ["The salary offered is {salary}.", "The advert gives a salary of {salary}.", "The salary for the role is stated as {salary}."],
    "high": ["The salary offered is {salary}, well above what similar adverts in {city} offer.",
             "The salary quoted, {salary}, is roughly double the usual figure for this kind of job.",
             "The salary is given as {salary}, much higher than comparable roles the candidate has seen."],
}
SPEED: T = {
    "normal:early": ["The timeline described is a few weeks from application to decision.",
                     "{rn} said a decision would follow within two to three weeks."],
    "fast:early": ["{rn} said a decision could be made within 24 hours.",
                   "The interview was set for the next morning, with an answer promised the same afternoon."],
    "normal:late": ["It took several weeks to go from application to offer.",
                    "There were two interview rounds over about a month before the offer."],
    "fast:late": ["Everything moved quickly: the first conversation and the offer happened on the same day.",
                  "The offer came within a day of the first conversation."],
}
PROFILE: T = {
    "present": ["{co} has an active page on a professional networking site with regular posts.",
                "The company's page on a professional networking site shows several hundred followers and recent updates."],
    "sparse": ["{co}'s page on a professional networking site has only a handful of posts.",
               "The company's presence on professional networking sites is thin, with a small page and few followers."],
}
WRITING: T = {
    "formal": ["The messages are formal and carefully written.", "The correspondence is polite and businesslike."],
    "informal": ["The messages are short and casual, full of abbreviations.", "{rn} writes in a chatty style with emoji and lowercase text."],
}

# ---- observable evidence --------------------------------------------------------------------------------------
EVIDENCE: T = {
    "company:registry_active": [
        "The national company registry lists {co} as active, incorporated in {year}.",
        "A search of the official business register shows {co} registered and active since {year}.",
        "{co} is registered in the government company register with active status and an office in {city}.",
        "The registry entry confirms {co} as a registered company, active and last updated in {year2}.",
    ],
    "company:registry_absent": [
        "A search of the national company registry returns no entity called {co}.",
        "There is no registry record for {co} under that name or any close spelling.",
        "The official business register has no company matching {co} in {country}.",
        "{co} could not be found in the government company register.",
    ],
    "company:registry_dissolved": [
        "The company register shows {co} as dissolved in {year2}.",
        "{co} is in the business register, but its status has been struck off since {year2}.",
        "According to the official company register, {co} was wound up in {year2}.",
        "The registry entry for {co} records the company as closed in {year2}.",
    ],
    "company:registry_conflict": [
        "The company registry lists {co} as active, but a notice in the official gazette from {year2} reports it as dissolved.",
        "One business directory shows {co} as active, while the national register marks it as struck off.",
        "The registry entry for {co} says active; a court notice from {year2} lists the same company as in liquidation.",
    ],
    "vacancy:official_careers_listed": [
        "The {role} role is listed on the careers page at {dom}/careers.",
        "The official careers page at {dom} lists the {role} opening with the same title and location.",
        "{co}'s careers page on {dom} lists the {role} vacancy, posted {n} days ago.",
        "The same {role} vacancy appears on the official careers site at {dom}.",
    ],
    "vacancy:hr_confirms_opening": [
        "{co}'s HR team, contacted through the address on {dom}, confirmed that the {role} opening exists and is still open.",
        "A reply from careers@{dom} confirms the {role} vacancy is real and currently being filled.",
        "The candidate phoned the number on {dom}; the HR desk confirmed {co} is hiring {a_role}.",
    ],
    "vacancy:company_denies_opening": [
        "{co}'s HR team, reached through the contact form on {dom}, said it has no {role} opening.",
        "A reply from careers@{dom} states that {co} is not hiring for {a_role} position.",
        "When the candidate called the number on {dom}, the HR desk said there is no such {role} vacancy.",
    ],
    "vacancy:third_party_only": [
        "The only place the {role} advert can be found is {board}.",
        "The {role} vacancy was seen on {board}; the candidate found it nowhere else.",
        "The {role} advert was posted on {board}; that is the only place the candidate has seen it.",
    ],
    "vacancy:third_party_only:copies": [
        "The {role} advert was first seen on {board}.",
        "The candidate found the {role} advert on {board}.",
    ],
    "vacancy:listing_conflict": [
        "The {role} role is listed on {dom}/careers, but a reply from {co}'s HR team says the position was filled last month.",
        "{co}'s careers page still shows the {role} opening, while its HR desk told the candidate the role was withdrawn.",
    ],
    "recruiter_identity:directory_listed": [
        "{rn} is listed in the staff directory on {dom} as a talent acquisition partner.",
        "The team page on {dom} lists {rn} in the recruiting team, with a contact address at {dom}.",
        "{rn}'s email address at {dom} matches the one published on the company's official contact page.",
    ],
    "recruiter_identity:hr_confirms_employee": [
        "{co}'s HR team confirmed in an email from {dom} that {rn} works in its recruitment team.",
        "A reply from hr@{dom} confirmed that {rn} is employed by {co} as a recruiter.",
        "The switchboard at {co} confirmed that {rn} works in the recruitment team and put the call through.",
    ],
    "recruiter_identity:company_denies_employee": [
        "{co}'s HR team replied from {dom} that nobody called {rn} works for the company.",
        "When asked, {co} said {rn} is not, and has never been, a member of its recruitment staff.",
        "A reply from hr@{dom} states that {co} has no recruiter named {rn}.",
    ],
    "recruiter_identity:lookalike_domain": [
        "{rn}'s contact email is at {lk}, while {co}'s own website uses {dom}; the {lk} domain was registered {n} days ago by an unrelated private owner.",
        "{rn}'s emails come from {lk}, a domain registered {n} days ago that is not owned by {co}, whose website is {dom}.",
        "The email address {rn} gave uses {lk}; domain records show it was set up {n} days ago by a private individual unconnected to {co} ({dom}).",
    ],
    "recruiter_identity:free_email_only": [
        "{rn}'s contact email is a free webmail address rather than a company address.",
        "The only contact details for {rn} are a free email account and a mobile number.",
        "{rn} uses a personal webmail account as the contact address for the job.",
    ],
    "recruiter_identity:agency_confirms_employee": [
        "{agency} confirmed by phone, on the number listed on its own website, that {rn} is one of its recruiters.",
        "A reply from the contact address on {agency}'s website confirmed that {rn} works there as a recruitment consultant.",
    ],
    "recruiter_identity:identity_conflict": [
        "{rn}'s profile on a professional networking site says they work at {co}, but {co}'s HR team says {rn} left the company last year.",
        "{co}'s staff directory lists {rn}, yet the HR desk told the candidate that {rn} moved to another employer some months ago.",
    ],
    "authorization:company_confirms_mandate": [
        "{co} confirmed in writing that {agency} is authorised to recruit for the {role} role on its behalf; {rn} says they work for {agency}.",
        "An email from hr@{dom} confirms that {agency} holds the mandate for this {role} vacancy, and {rn} presents themselves as a consultant at {agency}.",
    ],
    "authorization:company_confirms_mandate:inhouse": [
        "{co}'s HR team confirmed that {rn} is the recruiter assigned to the {role} role.",
        "A reply from hr@{dom} confirmed that {rn} is authorised to run hiring for the {role} position.",
    ],
    "authorization:company_denies_mandate": [
        "{co} said it has not engaged {agency}, the agency {rn} says they represent, or any outside agency for this role.",
        "A reply from hr@{dom} says {co} has never authorised {agency}, the agency {rn} claims to represent, to recruit for it.",
    ],
    "authorization:company_denies_mandate:inhouse": [
        "{co}'s HR team said {rn} has no authority to recruit for the {role} position.",
        "A reply from hr@{dom} says {rn} is not authorised to recruit for the {role} role.",
    ],
    "authorization:agency_claims_unconfirmed": [
        "{rn} says they work for {agency}, a recruitment agency hired by {co}; {co} has not yet replied to a request to confirm this.",
        "According to {rn}, {agency} has been retained by {co} to fill the role; the candidate is still waiting for {co} to confirm.",
    ],
    "company_policy:states_never_charges": [
        "{co}'s official careers page states that recruitment is free of charge for candidates at every stage.",
        "The careers site at {dom} says that {co} covers all recruitment costs and candidates pay for nothing.",
    ],
    "sources:copies_one_origin": [
        "The same advert, word for word and with the same reference number, appears on three job boards.",
        "Identical copies of the {role} advert, all carrying the same reference code, were found on several job boards.",
    ],
    "communication:messaging_app_switch": [
        "Partway through, {rn} asked to continue the conversation on a personal messaging account.",
        "{rn} soon moved the discussion to a personal messaging account.",
    ],
    "communication:urgency": [
        "{rn} asked for a reply within a few hours, saying the slot would otherwise go to someone else.",
        "The candidate was pressed to reply by the end of the day.",
    ],
}

REQUEST_3P: T = {
    "financial:upfront_fee": [
        "{rn} asked for a registration fee of {amt} before the interview could go ahead.",
        "The candidate was told to pay {amt} as an application fee to secure a place.",
        "{rn} requested {amt} as a refundable onboarding fee, payable to a personal bank account.",
    ],
    "financial:upfront_fee:late": [
        "{rn} asked for a contract registration fee of {amt} before the start date could be confirmed.",
        "The candidate was told to pay {amt} as an onboarding fee to release the employment contract.",
        "{rn} requested {amt} as a refundable joining fee, payable to a personal bank account.",
    ],
    "financial:equipment_deposit": [
        "{rn} asked the candidate to send a deposit of {amt} for a work laptop before the start date.",
        "The candidate was asked to pay {amt} up front for equipment, to be reimbursed with the first salary.",
        "{rn} wants {amt} transferred for a uniform and safety kit before day one.",
    ],
    "financial:training_fee": [
        "The candidate was told to pay {amt} for mandatory induction training before joining.",
        "{rn} said a certification course costing {amt} must be paid for by the candidate first.",
        "{rn} asked for {amt} to enrol in the compulsory pre-joining training.",
    ],
    "financial:visa_fee": [
        "{rn} asked for {amt} to cover work-permit processing, to be paid to a personal account.",
        "The candidate was told to send {amt} for visa paperwork before the offer letter could be released.",
    ],
    "financial:crypto_or_giftcard": [
        "{rn} asked for {amt} in gift cards to pay for a background check.",
        "The candidate was asked to pay {amt} in cryptocurrency to a wallet address to unlock the contract.",
        "{rn} wants {amt} worth of prepaid vouchers, with photos of the codes sent back.",
    ],
    "financial:employer_paid_check": [
        "A background check is arranged by {co} through a screening provider, and the employer covers its cost of about {amt}.",
        "{co} pays for the pre-employment screening; the candidate only fills in a consent form.",
    ],
    "financial:optional_service_separate": [
        "The job board also advertises an optional CV-writing service from a separate company for {amt}; applying for the role itself is free.",
        "A third-party coaching service is offered alongside the advert at extra cost; the advert says it is optional and applications are judged the same either way.",
    ],
    "financial:employer_provides_equipment": [
        "{co} will courier a work laptop to the candidate before the start date, free of charge.",
        "Equipment, including a laptop and headset, is shipped by {co} before day one and paid for by the employer.",
    ],
    "credential:bank_login": [
        "{rn} asked for the candidate's online banking username and password to set up salary payments.",
        "The candidate was asked to share internet-banking login details so the payroll team could add them.",
    ],
    "credential:card_details": [
        "{rn} asked for the full card number, expiry date and three-digit security code to register the candidate for payroll.",
        "The candidate was asked to send a photo of both sides of their debit card.",
    ],
    "credential:otp_code": [
        "{rn} asked the candidate to read out the one-time code that had just arrived by text message.",
        "The candidate was asked to forward the verification code sent to their phone to complete registration.",
    ],
    "credential:remote_access_tool": [
        "{rn} asked the candidate to install a remote-access app so the IT team could configure their laptop.",
        "The candidate was told to download screen-sharing software and send the access code to {rn}.",
    ],
    "credential:id_scan_before_interview": [
        "{rn} asked for scans of the candidate's passport and national ID card before any interview had taken place.",
        "Before any interview, the candidate was asked to send photos of their ID card and a selfie holding it.",
    ],
    "credential:payroll_via_official_portal": [
        "After the signed offer, bank details for payroll were requested through the onboarding portal on {dom}.",
        "Payroll information is collected in the HR system at {dom}, which the candidate reached from the signed contract.",
    ],
    "credential:id_check_via_official_portal": [
        "After the offer was accepted, the right-to-work check was arranged through the HR portal at {dom}.",
        "Identity documents for the employment check are uploaded to the onboarding portal on {dom} after signing.",
    ],
}

# first-person versions for the message format (spoken by the recruiter)
REQUEST_1P: dict[str, list[str]] = {
    "financial:upfront_fee": ["To book your interview slot, pay the registration fee of {amt} today."],
    "financial:upfront_fee:late": ["To release your contract, pay the registration fee of {amt} today."],
    "financial:equipment_deposit": ["Kindly transfer a deposit of {amt} for your work laptop so we can ship it before you start."],
    "financial:training_fee": ["Before joining you need to pay {amt} for the induction training, after that you are all set."],
    "financial:visa_fee": ["Kindly send {amt} for the work-permit paperwork to the account below."],
    "financial:crypto_or_giftcard": ["Buy {amt} in gift cards for the background check and send me photos of the codes."],
    "financial:employer_paid_check": ["We will run the usual background check through our screening partner, at our cost (about {amt})."],
    "financial:employer_provides_equipment": ["Your work laptop will be couriered before your start date, at our cost."],
    "financial:optional_service_separate": ["Applying is free; the CV service you may have seen on the board is run by another company and is entirely optional."],
    "credential:bank_login": ["Send me your online banking username and password so payroll can add you."],
    "credential:card_details": ["Kindly send the card number, expiry date and the 3 digits on the back for payroll registration."],
    "credential:otp_code": ["You will get a code by SMS in a minute, send it to me straight away."],
    "credential:remote_access_tool": ["Install the remote-access app and give me the access code so IT can set up your laptop."],
    "credential:id_scan_before_interview": ["Before we schedule anything, send scans of your passport and ID card."],
    "credential:payroll_via_official_portal": ["Now that the contract is signed, add your bank details for payroll in the onboarding portal on {dom}."],
    "credential:id_check_via_official_portal": ["As the offer is accepted, upload your right-to-work documents in the HR portal at {dom}."],
}

DETAILS = [
    "The job description mentions a three-month probation period.",
    "The role is hybrid, with two office days a week.",
    "Benefits listed include health cover and paid leave.",
    "The advert asks for at least two years of relevant experience.",
    "The interview is described as a short video call followed by a practical task.",
    "The team is said to be growing after winning a new contract.",
    "Working hours are given as a standard five-day week with some evening shifts.",
    "The listing says applicants must be able to start within a month.",
    "A short cover letter is requested along with the CV.",
    "The candidate had applied to several similar roles in the same week.",
]
NEUTRAL_MSG = [
    "Send me two times that suit you for a quick call.", "Let me know before Friday if you have any questions.",
    "We were impressed by your background.", "The team will share more details soon.", "Looking forward to hearing from you.",
    "Questions about the role are welcome at any time.", "I can also share the full job description if useful.",
]
GREETING = {"formal": ["Dear candidate,", "Hello,", "Good afternoon,"], "informal": ["hi there!", "hey :)", "hello dear"]}
HEADERS_CHECKS = ["What the candidate found when checking:", "Checks the candidate made afterwards:", "Information gathered by the candidate:"]


def _pick(family: str, key: str, options: list[str]) -> str:
    h = int(hashlib.sha256(f"{family}|{key}".encode()).hexdigest(), 16)
    return options[h % len(options)]


def _fmt(tpl: str, s: Scenario) -> str:
    e = s.entities
    via = _pick(s.family_id, "via", VIA[s.context.channel]).format(board=e.board)
    h = int(hashlib.sha256(s.family_id.encode()).hexdigest(), 16)
    art = "an" if e.role[:1].lower() in "aeiou" else "a"
    return tpl.format(a_role=f"{art} {e.role}", A_role=f"{art.capitalize()} {e.role}", co=e.company, dom=e.domain, lk=e.lookalike_domain, rn=e.recruiter, agency=e.agency, role=e.role,
                      city=e.city, country=e.country, amt=e.amount, board=e.board, salary=e.salary_text, via=via,
                      year=1996 + h % 26, year2=2019 + h % 6, n=3 + h % 40)


def evidence_sentences(s: Scenario) -> list[tuple[str, str]]:
    """(slot_key, sentence) for every rendered observable fact, in the family's fixed order."""
    o, c = s.observable, s.context
    out: list[tuple[str, str]] = []
    for slot in ("company", "vacancy", "recruiter_identity", "authorization", "company_policy", "sources", "communication"):
        key = f"{slot}:{getattr(o, slot)}"
        if slot == "vacancy" and o.vacancy == "third_party_only" and o.sources == "copies_one_origin":
            key += ":copies"  # do not claim "the only place" when copies are reported elsewhere
        if slot == "authorization" and o.recruiter_identity in ("directory_listed", "hr_confirms_employee", "identity_conflict") \
                and f"{key}:inhouse" in EVIDENCE:
            key += ":inhouse"
        if key in EVIDENCE:
            out.append((slot, _fmt(_pick(s.family_id, slot, EVIDENCE[key]), s)))
    for slot in ("salary", "hiring_speed", "company_profile", "writing"):
        bank = {"salary": SALARY, "hiring_speed": SPEED, "company_profile": PROFILE, "writing": WRITING}[slot]
        if slot == "writing" and c.format == "message_and_checks":
            continue  # the message itself carries the style
        value = getattr(c, slot)
        if slot == "hiring_speed":
            value += ":late" if c.stage in ("offer", "onboarding") else ":early"
        out.append((slot, _fmt(_pick(s.family_id, slot, bank[value]), s)))
    drng = random.Random(f"{s.family_id}|details")
    for i, d in enumerate(drng.sample(DETAILS, s.context.n_details)):
        out.append((f"detail{i}", d))
    rng = random.Random(f"{s.family_id}|order")  # same order for every member of a family
    order = {k: rng.random() for k in ("company", "vacancy", "recruiter_identity", "authorization", "company_policy", "sources",
                                       "communication", "salary", "hiring_speed", "company_profile", "writing",
                                       "detail0", "detail1", "detail2", "detail3", "detail4", "detail5")}
    out.sort(key=lambda kv: order[kv[0]])
    return out


def request_sentences(s: Scenario, first_person: bool) -> list[tuple[str, str]]:
    out = []
    for slot in ("financial", "credential"):
        key = f"{slot}:{getattr(s.observable, slot)}"
        if key in REQUEST_3P:
            if s.context.stage in ("offer", "onboarding") and f"{key}:late" in REQUEST_3P:
                key += ":late"
            bank = REQUEST_1P[key] if first_person else REQUEST_3P[key]
            out.append((slot, _fmt(_pick(s.family_id, slot, bank), s)))
    return out


def render(s: Scenario) -> tuple[str, dict[str, str]]:
    """Return (case text, {slot: sentence}) where every sentence appears verbatim in the text."""
    intro = _fmt(_pick(s.family_id, "intro", INTRO[s.context.stage]), s)
    facts = evidence_sentences(s)
    fmt = s.context.format
    if fmt == "message_and_checks":
        reqs = request_sentences(s, first_person=True)
        g = _pick(s.family_id, "greet", GREETING[s.context.writing])
        nrng = random.Random(f"{s.family_id}|msg")
        neutral = nrng.sample(NEUTRAL_MSG, nrng.randint(1, 2))
        pos = nrng.randint(0, len(neutral))
        body = " ".join([g] + neutral[:pos] + [r for _, r in reqs] + neutral[pos:])
        text = intro + "\n\nMessage from " + s.entities.recruiter + ":\n\"" + body + "\"\n\n" + \
            _pick(s.family_id, "hdr", HEADERS_CHECKS) + "\n" + "\n".join(f"- {f}" for _, f in facts)
        spans = {k: v for k, v in facts} | {k: v for k, v in reqs}
    else:
        reqs = request_sentences(s, first_person=False)
        rng = random.Random(f"{s.family_id}|req")
        items = facts[:]
        for r in reqs:  # requests go at a family-fixed position among the facts
            items.insert(rng.randint(0, len(items)), r)
        if fmt == "case_notes":
            text = intro + "\n" + "\n".join(f"- {t}" for _, t in items)
        else:
            half = max(1, len(items) // 2)
            text = intro + " " + " ".join(t for _, t in items[:half]) + "\n\n" + " ".join(t for _, t in items[half:])
        spans = dict(items)
    for v in spans.values():
        assert v in text, v
    return text.strip(), spans
