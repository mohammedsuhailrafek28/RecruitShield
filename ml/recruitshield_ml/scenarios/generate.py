"""Controlled dataset generator (Phase 2D).

    python -m recruitshield_ml.scenarios.generate [--out data/scenarios/v2] [--seed 2026]

Pipeline: hidden truth -> observable evidence (conditioned on hidden truth and how much of it is observable) ->
policy labels (from observable only) -> rendering -> contract-shaped training row. Counterfactual partners change exactly
one variable of a base scenario. Every row is LOCALLY GENERATED (provenance.generator = "recruitshield-controlled-generator");
nothing here is Adaption output.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from .policy import POLICY_VERSION, Assessment, assess
from .render import render
from .schema import (
    CANDIDATE_PAID,
    CONTEXT_VALUES,
    HARMFUL_CREDENTIAL,
    Context,
    Entities,
    HiddenTruth,
    Observable,
    Scenario,
    validate,
)

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))
from recruitshield.adaption import contract  # noqa: E402

TARGETS = {"high_risk_indicator": 480, "review_required": 400, "no_major_indicators": 400, "unresolved": 320}
N_PAIRS = 240
EVIDENCE_NOTE = "Case material (facts and checks as reported in the case; not independently retrieved by the assessor):"

COUNTRIES = [  # country, cities, currency formatter, market salary range, legal suffix
    ("India", ["Pune", "Chennai", "Hyderabad", "Kochi", "Jaipur", "Indore"], "₹{:,}", (300000, 1800000), "Pvt Ltd", "a year"),
    ("United Kingdom", ["Leeds", "Bristol", "Glasgow", "Cardiff", "Nottingham"], "£{:,}", (22000, 70000), "Ltd", "a year"),
    ("United States", ["Columbus", "Tucson", "Raleigh", "Omaha", "Spokane"], "${:,}", (38000, 140000), "LLC", "a year"),
    ("Germany", ["Leipzig", "Bremen", "Dortmund", "Freiburg"], "€{:,}", (38000, 90000), "GmbH", "a year"),
    ("Nigeria", ["Ibadan", "Enugu", "Port Harcourt", "Kano"], "₦{:,}", (2400000, 15000000), "Ltd", "a year"),
    ("Philippines", ["Cebu City", "Davao", "Iloilo", "Baguio"], "₱{:,}", (240000, 1200000), "Inc", "a year"),
    ("United Arab Emirates", ["Sharjah", "Ajman", "Al Ain"], "AED {:,}", (6000, 30000), "FZ LLC", "a month"),
    ("Singapore", ["Singapore"], "S${:,}", (3200, 12000), "Pte Ltd", "a month"),
    ("Canada", ["Halifax", "Winnipeg", "Victoria", "Saskatoon"], "C${:,}", (45000, 120000), "Inc", "a year"),
    ("Brazil", ["Curitiba", "Recife", "Campinas", "Fortaleza"], "R${:,}", (3500, 18000), "Ltda", "a month"),
    ("Kenya", ["Mombasa", "Kisumu", "Nakuru"], "KES {:,}", (60000, 400000), "Ltd", "a month"),
    ("Poland", ["Gdansk", "Poznan", "Lodz", "Wroclaw"], "{:,} zl", (5000, 20000), "SA", "a month"),
]
REQUEST_AMOUNT = {"India": (500, 15000), "United Kingdom": (40, 450), "United States": (50, 600), "Germany": (50, 500),
                  "Nigeria": (15000, 250000), "Philippines": (1500, 25000), "United Arab Emirates": (200, 2500), "Singapore": (60, 700),
                  "Canada": (60, 600), "Brazil": (150, 2500), "Kenya": (2000, 40000), "Poland": (150, 2000)}

FIRST = ["Aarav", "Meera", "Kofi", "Ngozi", "Liam", "Sofia", "Mateus", "Ana", "Jakub", "Zofia", "Hiro", "Mei", "Omar", "Layla", "Tomasz",
         "Priya", "Daniel", "Grace", "Chidi", "Amara", "Lucas", "Isabel", "Rafael", "Elena", "Wanjiru", "Otieno", "Siti", "Arjun",
         "Nora", "Felix", "Hannah", "Kwame", "Fatima", "Joel", "Marta", "Ravi", "Lena", "Diego", "Carmen", "Anil", "Yusuf", "Ines",
         "Bilal", "Rosa", "Theo", "Ifeoma", "Tariq", "Jun", "Camille", "Andile"]
LAST = ["Sharma", "Okafor", "Mensah", "Novak", "Kowalski", "Silva", "Santos", "Tanaka", "Haddad", "Iyer", "Brennan", "Weber",
        "Kariuki", "Mwangi", "Adeyemi", "Fernandes", "Lindqvist", "Reyes", "Abubakar", "Nair", "Fischer", "Chukwu", "Moreau",
        "Petrov", "Ong", "Rahman", "Costa", "Ogunleye", "Wieczorek", "Gallagher", "Osei", "Kamau", "Pereira", "Dubois", "Hassan",
        "Krishnan", "Vargas", "Lopes", "Achieng", "Bauer"]
ONSET = ["b", "br", "c", "cr", "d", "dr", "f", "g", "gr", "h", "k", "l", "m", "n", "p", "pr", "q", "r", "s", "st", "t", "tr", "v", "z", "th", "sh"]
VOWEL = ["a", "e", "i", "o", "u", "ae", "io", "ou", "ia"]
CODA = ["l", "n", "r", "s", "x", "m", "nd", "rt", "lt", "v", "ck", ""]
SECTOR = ["Logistics", "Health Services", "Software", "Retail", "Engineering", "Hospitality", "Finance", "Foods", "Energy", "Media",
          "Education", "Manufacturing", "Consulting", "Analytics", "Facilities", "Pharma", "Telecom", "Travel"]
AGENCY_WORD = ["Talent", "Staffing", "Search", "Recruitment", "People", "Careers"]
BOARDS = ["a general job board", "a regional jobs website", "a classifieds site", "a freelance marketplace", "an online jobs portal",
          "a graduate jobs site", "a community noticeboard site"]


def _word(rng: random.Random, syll: int) -> str:
    return "".join(rng.choice(ONSET) + rng.choice(VOWEL) for _ in range(syll - 1)) + rng.choice(ONSET) + rng.choice(VOWEL) + rng.choice(CODA)


# ---- EMSCAD training-partition titles (validation/test partitions are never read) ---------------------------------
def emscad_train_titles(min_count: int = 3) -> list[tuple[str, str]]:
    import csv

    from recruitshield_ml.adaption_data.real_export import _INSTRUCTION, _META, _TASK_FRAME, EMPLOYER_WATCHLIST, SEVERE_TAG

    splits = ROOT / "data" / "processed" / "emscad_splits.csv"
    raw = ROOT / "data" / "raw" / "fake_job_postings.csv"
    if not (splits.exists() and raw.exists()):
        return []
    train = {r["job_id"] for r in csv.DictReader(splits.open(encoding="utf-8")) if r["split"] == "train"}
    by_title: dict[str, list[str]] = {}
    csv.field_size_limit(10**8)
    for r in csv.DictReader(raw.open(encoding="utf-8")):
        if r["job_id"] in train:
            t = re.sub(r"\s+", " ", r["title"]).strip()
            by_title.setdefault(t, []).append(r["job_id"])
    out = []
    for t, ids in sorted(by_title.items()):
        if len(ids) < min_count or not re.fullmatch(r"[A-Za-z][A-Za-z /&-]{2,38}", t) or len(t.split()) > 4:
            continue
        low = t.lower()
        if any(w in low for w in EMPLOYER_WATCHLIST) or _META.search(t) or _INSTRUCTION.match(t) or _TASK_FRAME.search(t) or SEVERE_TAG.search(t) or \
                re.search(r"\b(?:intern|internship|assessment|scenario|process|review|field)\b", low):
            continue
        out.append((t, ids[0]))
    return out


FALLBACK_TITLES = [("Warehouse Associate", "generator"), ("Data Analyst", "generator"), ("Customer Support Agent", "generator")]


def _real_name_hit(stem: str) -> bool:
    from recruitshield_ml.adaption_data.real_export import EMPLOYER_WATCHLIST

    low = stem.lower()
    return any(w in low or low in w for w in EMPLOYER_WATCHLIST if len(w) >= 4)


def make_entities(rng: random.Random, titles: list[tuple[str, str]], used: set[str]) -> Entities:
    country, cities, cur, (lo, hi), suffix, per = rng.choice(COUNTRIES)
    while True:
        stem = _word(rng, rng.choice([2, 2, 3])).capitalize()
        if stem.lower() not in used and len(stem) >= 5 and not _real_name_hit(stem):
            used.add(stem.lower())
            break
    company = f"{stem} {rng.choice(SECTOR)} {suffix}"
    dom = f"{stem.lower()}{rng.choice(['', '-group', 'hq', '-co'])}.example"
    look = rng.choice([f"{stem.lower()}-careers.example", f"{stem.lower()}-hr.example", f"{stem.lower()}jobs.example", f"{stem.lower()}-recruit.example"])
    agency = f"{_word(rng, 2).capitalize()} {rng.choice(AGENCY_WORD)}"
    role, role_src = rng.choice(titles or FALLBACK_TITLES)
    salary = rng.randrange(lo, hi, max(1, (hi - lo) // 50))
    a_lo, a_hi = REQUEST_AMOUNT[country]
    amount = cur.format(int(round(rng.randint(a_lo, a_hi), -1 if a_hi < 5000 else -2)))
    return Entities(company=company, domain=dom, lookalike_domain=look, recruiter=f"{rng.choice(FIRST)} {rng.choice(LAST)}",
                    agency=agency, role=role, role_source=role_src, country=country, city=rng.choice(cities), currency=cur.split("{")[0],
                    amount=amount, board=rng.choice(BOARDS), salary_text=f"{cur.format(salary)} {per}")


def make_context(rng: random.Random) -> Context:
    # incidental variables are drawn uniformly and independently of hidden truth and evidence
    ctx = Context(**{k: rng.choice(v) for k, v in CONTEXT_VALUES.items()})  # type: ignore[arg-type]
    if ctx.format == "message_and_checks" and ctx.channel == "phone_call_notes":
        ctx = replace(ctx, channel=rng.choice(["email", "job_board_message", "messaging_app"]))
    return ctx


def sample_observable(rng: random.Random, h: HiddenTruth, ctx: Context) -> Observable:
    """Plausible evidence for the hidden truth; observability decides how much of it the case actually shows."""
    c = rng.choice
    if h.fraudulent:
        o = Observable(
            company=c(["registry_active"] * 4 + ["registry_absent", "registry_dissolved", "registry_conflict", "none"]),
            vacancy=c(["none", "third_party_only", "third_party_only", "company_denies_opening", "official_careers_listed", "listing_conflict"]),
            recruiter_identity=c(["lookalike_domain", "free_email_only", "company_denies_employee", "none", "identity_conflict"]),
            authorization=c(["none", "none", "company_denies_mandate", "agency_claims_unconfirmed"]),
            company_policy=c(["none", "none", "states_never_charges"]),
            financial={"advance_fee": c(sorted(CANDIDATE_PAID)), "credential_harvest": "none", "impersonation": c(["none", "none", "upfront_fee"])}[h.mechanism],
            credential={"advance_fee": "none", "credential_harvest": c(sorted(HARMFUL_CREDENTIAL)), "impersonation": c(["none", "none", "id_scan_before_interview"])}[h.mechanism],
            communication=c(["consistent", "messaging_app_switch", "urgency"]),
            sources=c(["single", "copies_one_origin"]),
        )
    else:
        o = Observable(
            company=c(["registry_active"] * 5 + ["none", "registry_conflict"]),
            vacancy=c(["official_careers_listed", "official_careers_listed", "hr_confirms_opening", "none", "third_party_only", "listing_conflict"]),
            recruiter_identity=c(["directory_listed", "hr_confirms_employee", "directory_listed", "none", "free_email_only", "identity_conflict",
                                  "agency_confirms_employee", "agency_confirms_employee"]),
            authorization=c(["none", "company_confirms_mandate", "company_confirms_mandate", "agency_claims_unconfirmed"]),
            company_policy=c(["none", "none", "states_never_charges"]),
            financial=c(["none", "none", "none", "employer_paid_check", "optional_service_separate", "employer_provides_equipment"]),
            credential=c(["none", "none", "payroll_via_official_portal", "id_check_via_official_portal"]),
            communication=c(["consistent", "messaging_app_switch", "urgency"]),
            sources=c(["single", "copies_one_origin"]),
        )
    if h.observability != "full":  # hide some checks: missing evidence must stay unresolved, never become fraud or legitimacy
        hide = ["company", "vacancy", "recruiter_identity", "authorization"]
        k = 2 if h.observability == "partial" else 4
        for slot in rng.sample(hide, k):
            o = o.with_(**{slot: "none"})
        if h.observability == "minimal" and rng.random() < 0.6:
            o = o.with_(financial="none" if o.financial in CANDIDATE_PAID else o.financial,
                        credential="none" if o.credential in HARMFUL_CREDENTIAL else o.credential)
    return repair(o, ctx)


def repair(o: Observable, ctx: Context) -> Observable:
    """Make combinations consistent with the schema (stage, in-house vs agency, copied listings)."""
    if o.credential in ("payroll_via_official_portal", "id_check_via_official_portal") and ctx.stage not in ("offer", "onboarding"):
        o = o.with_(credential="none")
    if o.credential == "id_scan_before_interview" and ctx.stage in ("offer", "onboarding"):
        o = o.with_(credential="otp_code")
    if o.authorization == "agency_claims_unconfirmed" and o.recruiter_identity in ("directory_listed", "hr_confirms_employee"):
        o = o.with_(authorization="none")
    if o.company_policy == "states_never_charges" and o.company == "registry_absent":
        o = o.with_(company_policy="none")
    if o.recruiter_identity == "agency_confirms_employee" and o.authorization == "none":
        o = o.with_(authorization="agency_claims_unconfirmed")
    if o.recruiter_identity == "lookalike_domain" and o.authorization in ("agency_claims_unconfirmed", "company_confirms_mandate", "company_denies_mandate"):
        o = o.with_(authorization="none")
    return o


def sample_hidden(rng: random.Random) -> HiddenTruth:
    fraud = rng.random() < 0.5
    return HiddenTruth(fraud, rng.choice(["advance_fee", "credential_harvest", "impersonation"]) if fraud else "none",
                       rng.choice(["full", "full", "partial", "minimal"]))


# ---- training row ----------------------------------------------------------------------------------------------
DIM_NAME = {"company_existence": "company existence", "vacancy_existence": "vacancy existence",
            "recruiter_identity": "recruiter identity", "recruiter_authorization": "recruiter authorization"}
RULE_TEXT = {
    "R1_candidate_directed_payment_or_credential_request": "The case shows a request for money or sensitive credentials directed at the candidate",
    "R2_failed_or_conflicting_check_without_request": "A check reported in the case failed or conflicts, although no payment or credential request appears",
    "R3_company_vacancy_identity_supported_no_request": "The company, the vacancy and the recruiter are each supported by a reported check, and no payment or credential request appears",
    "R4_insufficient_observable_evidence": "The case does not contain enough reported checks to establish the key points, and no payment or credential request appears",
}


def build_row(s: Scenario, a: Assessment) -> dict[str, Any]:
    text, slot_sent = render(s)
    spans = [slot_sent[k] for k in a.decisive_slots if k in slot_sent]
    dims = {"company_existence": a.company_existence, "vacancy_existence": a.vacancy_existence,
            "recruiter_identity": a.recruiter_identity, "recruiter_authorization": a.recruiter_authorization}
    open_dims = [DIM_NAME[d] for d, v in dims.items() if v == "unresolved"]
    quoted = "; ".join(f"\"{sp}\"" for sp in spans[:3])
    output = {"risk_category": a.risk_category, **dims, "supporting_spans": spans,
              "explanation": RULE_TEXT[a.rule] + (f": {quoted}" if quoted else "."),
              "uncertainty": ("Not established from the case: " + ", ".join(open_dims) + ".") if open_dims else
              "All four points are covered by reported checks; they were not independently re-checked."}
    errs = contract.validate_output(output)
    assert not errs, errs
    return {
        "example_id": f"{s.family_id}-{s.variant}", "family_id": s.family_id, "variant": s.variant, "cf_of": s.cf_of,
        "cf_changed": list(s.cf_changed), "case_material": text,
        "instruction": contract.render(EVIDENCE_NOTE + "\n" + text, "(none beyond the case material)"),
        "response": json.dumps(output, ensure_ascii=False), "labels": dims | {"risk_category": a.risk_category}, "rule": a.rule,
        "spans": spans, "observable": asdict(s.observable), "context": asdict(s.context), "hidden_truth": asdict(s.hidden),
        "entities": asdict(s.entities), "slot_sentences": slot_sent,
        "provenance": {"generator": "recruitshield-controlled-generator", "synthetic": True, "adaption_generated": False,
                       "policy": POLICY_VERSION, "contract": contract.CONTRACT_VERSION, "role_title_source":
                       ("emscad_train:" + s.entities.role_source) if s.entities.role_source != "generator" else "generator"},
    }


# ---- counterfactual changes ------------------------------------------------------------------------------------
CF_OBS = {  # slot -> alternative values to try
    "financial": ["none", "upfront_fee", "equipment_deposit", "training_fee", "crypto_or_giftcard", "employer_paid_check",
                  "optional_service_separate", "employer_provides_equipment"],
    "credential": ["none", "otp_code", "bank_login", "card_details", "remote_access_tool", "id_scan_before_interview", "payroll_via_official_portal"],
    "company": ["registry_active", "registry_absent", "registry_dissolved", "none", "registry_conflict"],
    "vacancy": ["official_careers_listed", "company_denies_opening", "third_party_only", "none", "hr_confirms_opening"],
    "recruiter_identity": ["directory_listed", "company_denies_employee", "lookalike_domain", "free_email_only", "none", "agency_confirms_employee"],
    "authorization": ["none", "company_confirms_mandate", "company_denies_mandate"],
    "company_policy": ["none", "states_never_charges"],
    "communication": ["consistent", "messaging_app_switch", "urgency"],
    "sources": ["single", "copies_one_origin"],
}
CF_CTX = {"salary": ["market", "high"], "company_profile": ["present", "sparse"], "hiring_speed": ["normal", "fast"], "writing": ["formal", "informal"]}


def counterfactual(base: Scenario, rng: random.Random, want_change: bool) -> Scenario | None:
    for _ in range(40):
        if want_change:
            slot = rng.choice(list(CF_OBS))
        else:
            slot = rng.choice(list(CF_CTX) + ["communication", "sources", "company_policy", "authorization"])
        if slot in CF_OBS:
            new = rng.choice([v for v in CF_OBS[slot] if v != getattr(base.observable, slot)])
            o2 = base.observable.with_(**{slot: new})
            if repair(o2, base.context) != o2:
                continue
            cf = replace(base, variant="cf", observable=o2, cf_of=f"{base.family_id}-base", cf_changed=(slot,))
        else:
            new = rng.choice([v for v in CF_CTX[slot] if v != getattr(base.context, slot)])
            cf = replace(base, variant="cf", context=replace(base.context, **{slot: new}),  # type: ignore[arg-type]
                         cf_of=f"{base.family_id}-base", cf_changed=(slot,))
        if validate(cf):
            continue
        x, y = assess(cf.observable), assess(base.observable)
        changed = (x.risk_category, x.company_existence, x.vacancy_existence, x.recruiter_identity, x.recruiter_authorization) != \
            (y.risk_category, y.company_existence, y.vacancy_existence, y.recruiter_identity, y.recruiter_authorization)
        if changed == want_change:
            return cf
    return None


def sentence_diff(a: str, b: str) -> tuple[list[str], list[str]]:
    split = re.compile(r"(?<=[.!?\"])\s+|\n+")
    sa, sb = [x.strip() for x in split.split(a) if x.strip()], [x.strip() for x in split.split(b) if x.strip()]
    ca, cb = Counter(sa), Counter(sb)
    return list((ca - cb).elements()), list((cb - ca).elements())


def generate(seed: int = 2026, targets: dict[str, int] | None = None, n_pairs: int = N_PAIRS) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    targets = dict(targets or TARGETS)
    rng = random.Random(seed)
    titles = emscad_train_titles()
    used: set[str] = set()
    rows: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    stats: Counter[str] = Counter()
    fam = 0

    def new_base() -> Scenario:
        nonlocal fam
        while True:
            fam += 1
            ctx = make_context(rng)
            h = sample_hidden(rng)
            s = Scenario(family_id=f"rsv2-{fam:05d}", variant="base", hidden=h, observable=sample_observable(rng, h, ctx), context=ctx,
                         entities=make_entities(rng, titles, used), seed=seed)
            if not validate(s):
                # 0-3 neutral job-detail sentences, drawn independently of the label. Padding toward a target length was
                # tried and rejected: it made the detail count itself predictive of the label (see PHASE2D_STATUS.md).
                return replace(s, context=replace(ctx, n_details=rng.randint(0, 3)))
            stats["schema_invalid_resampled"] += 1

    # 1) counterfactual pairs first (both members count toward the class targets)
    pairs = 0
    while pairs < n_pairs:
        base = new_base()
        cf = counterfactual(base, rng, want_change=rng.random() < 0.65)
        if cf is None:
            stats["cf_not_constructible"] += 1
            continue
        ra, rb = assess(base.observable), assess(cf.observable)
        need = Counter([ra.risk_category, rb.risk_category])
        if any(counts[k] + n > targets[k] for k, n in need.items()):
            stats["cf_skipped_class_full"] += 1
            continue
        row_a, row_b = build_row(base, ra), build_row(cf, rb)
        removed, added = sentence_diff(row_a["case_material"], row_b["case_material"])
        if len(removed) > 1 or len(added) > 1 or (not removed and not added):
            stats["cf_rejected_text_changed_more_than_one_sentence"] += 1
            continue
        rows += [row_a, row_b]
        counts.update(need)
        pairs += 1
    # 2) singletons fill each class to its target
    guard = 0
    while any(counts[k] < v for k, v in targets.items()) and guard < 500000:
        guard += 1
        s = new_base()
        a = assess(s.observable)
        if counts[a.risk_category] >= targets[a.risk_category]:
            continue
        rows.append(build_row(s, a))
        counts[a.risk_category] += 1
    meta = {"seed": seed, "policy": POLICY_VERSION, "contract": contract.CONTRACT_VERSION, "targets": targets, "counts": dict(counts),
            "pairs": pairs, "families": len({r["family_id"] for r in rows}), "generator_stats": dict(stats),
            "emscad_train_titles_available": len(titles), "emscad_partition_used": "train only (data/processed/emscad_splits.csv)"}
    return rows, meta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data" / "scenarios" / "v2"))
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    rows, meta = generate(a.seed)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "generated_full.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    meta["sha256_generated_full"] = hashlib.sha256((out / "generated_full.jsonl").read_bytes()).hexdigest()
    (out / "generation_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
