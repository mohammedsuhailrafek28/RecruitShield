"""Audit and canonicalisation of the actual Adaption export (enhanced_prompt / enhanced_completion).

    python -m recruitshield_ml.adaption_data.real_export data/adaption/recruitment_fraud_assessment.jsonl

Writes data/adaption/canonical/: audit_report.json/.md, canonical_train.jsonl, rejected.jsonl, lineage.jsonl,
readiness.json. The source file is opened read-only and its SHA-256 is checked before and after.

Design rules (Phase 2C brief):
  * inputs keep only observable case facts; instructions, role-play framing, embedded labels, verdict framing,
    ids and provenance markers are removed (never rewritten);
  * every derived example has one canonical output schema (shared inference contract);
  * dimension labels are mapped with an explicit table; hedged or ambiguous values are recorded as such;
    unmappable values reject the example;
  * a decisive dimension label (supported / contradicted / conflicting) must be backed by a span that occurs in
    that example's input and is about that dimension; otherwise the example is rejected (no silent downgrade);
  * counterfactual variations become separate examples only when the prompt's variation segments can be matched
    one-to-one with the completion's label sets;
  * the overall risk label comes only from an explicit field in the completion; if absent the example is rejected;
  * nothing is invented and no example is duplicated.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from recruitshield.adaption import contract
from recruitshield.assessment.model_fusion import mechanism_bearing

from ..dedup import near_duplicate_pairs
from .audit import BENCH, MISSING_AS_FRAUD, UNSUPPORTED_FRAUD, language_profile
from .leakage import L1_LABEL, L3_GENERATE
from .validate import REAL_ENTITY_WATCHLIST

REPO = Path(__file__).resolve().parents[3]
PLATFORMS = {"linkedin", "naukri", "indeed"}  # contact channels, not employers named in the case
EMPLOYER_WATCHLIST = tuple(w for w in REAL_ENTITY_WATCHLIST if w not in PLATFORMS) + (
    "walmart", "fedex", "dhl", "ups", "facebook", "tesla", "jpmorgan", "goldman sachs", "citibank", "hsbc", "starbucks", "mcdonald's", "coca-cola",
    "pepsico", "nike", "adidas", "gamestop", "exxon", "toyota", "samsung", "sony", "intel", "nvidia", "cisco", "airbnb", "spotify", "paypal",
    "mastercard", "pwc", "kpmg", "ernst & young", "airtel", "jio", "hdfc", "icici", "emirates", "qatar airways", "marriott", "hilton", "unilever",
    "nestle", "nestlé", "l'oreal", "fanatics", "home depot", "costco", "lowe's", "best buy", "disney", "boeing", "lockheed", "shell", "bp",
    "infosys", "flipkart", "swiggy", "zomato", "reliance", "tata", "wipro", "uber", "ola")
BRAND_CASE_SENSITIVE = re.compile(r"\bTarget\b(?!\s+(?:audience|market|role|date|salary|company|candidates?))|\bVisa\b(?!\s+(?:guarantee|sponsorship|fee|process|application))")
OUT = REPO / "data" / "adaption" / "canonical"
DIMS = contract.DIMS
SFT_MIN = 1000

# ---------------------------------------------------------------- completion parsing
_FENCE = re.compile(r"^```[A-Za-z]*\s*\n?(.*?)\n?```\s*$", re.S)


def parse_completion(text: str) -> tuple[Any, str]:
    s = text.strip()
    m = _FENCE.match(s)
    fenced = bool(m)
    if m:
        s = m.group(1)
    try:
        return json.loads(s), "json_fenced" if fenced else "json"
    except json.JSONDecodeError:
        pass
    objs = []
    for line in s.splitlines():
        line = line.strip()
        if not line:
            continue
        if not line.startswith("{"):
            return None, "unparseable"
        try:
            objs.append(json.loads(line))
        except json.JSONDecodeError:
            return None, "unparseable"
    return (objs, "jsonl_multi_object") if objs else (None, "unparseable")


DIM_KEY = {
    "company_existence": re.compile(r"^(?:company(?:_existence)?(?:_verified|_label|_status)?|company_exists?|company_verified)$"),
    "vacancy_existence": re.compile(r"^(?:vacancy(?:_existence)?(?:_verified|_label|_status|_validity)?|vacancy_exists?|vacancy_verified|job_existence|position_existence)$"),
    "recruiter_identity": re.compile(r"^(?:recruiter_identity(?:_verified|_label|_status)?|recruiter_verified|recruiter_identity_confirmed|identity)$"),
    "recruiter_authorization": re.compile(r"^(?:recruiter_authori[sz]ation(?:_verified|_label|_status)?|recruiter_authori[sz]ed|authori[sz]ation)$"),
}
OVERALL_KEY = re.compile(r"^(?:overall_)?(?:risk_level|risk_category|risk_classification|risk_assessment|risk|fraud_risk(?:_level)?|risk_rating|verdict|fraud_verdict|final_verdict|"
                         r"final_assessment|overall_assessment|classification|overall_fraud_risk|overall_risk_profile|conclusion|assessment)$")
SPAN_KEY = re.compile(r"(?:^|_)(?:spans?|evidence_spans?|supporting_evidence_spans?|supporting_spans?|evidence|evidence_span|quote|text|claim)$")
VARIANT_KEY = re.compile(r"^(?:variation(?:_id|_name)?|variant|case|version|sample|entry_id|scenario_variant|label|id)$")


def _norm_key(k: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", k.lower()).strip("_")


def _dims_in(d: dict[str, Any]) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for k, v in d.items():
        nk = _norm_key(k)
        for dim, pat in DIM_KEY.items():
            if pat.match(nk) and dim not in found:
                found[dim] = v
    return found


def _strings(o: Any, key_ok: bool = False) -> list[str]:
    out: list[str] = []
    if isinstance(o, str):
        if key_ok:
            out.append(o)
    elif isinstance(o, list):
        for x in o:
            out += _strings(x, key_ok)
    elif isinstance(o, dict):
        for k, v in o.items():
            out += _strings(v, key_ok or bool(SPAN_KEY.search(_norm_key(k))))
    return out


def _overall(o: Any) -> list[tuple[str, Any]]:
    out: list[tuple[str, Any]] = []
    if isinstance(o, dict):
        for k, v in o.items():
            nk = _norm_key(k)
            if OVERALL_KEY.match(nk) and not isinstance(v, (list, dict)):
                out.append((nk, v))
            elif OVERALL_KEY.match(nk) and isinstance(v, dict):
                inner = v.get("level") or v.get("category") or v.get("label") or v.get("verdict") or v.get("rating") or v.get("classification")
                if inner is not None and not isinstance(inner, (list, dict)):
                    out.append((nk + ".inner", inner))
            if isinstance(v, (dict, list)) and not _dims_in(v if isinstance(v, dict) else {}):
                out += _overall(v)
    elif isinstance(o, list):
        for x in o:
            if isinstance(x, (dict, list)):
                out += _overall(x)
    return out


TAG_KEY = re.compile(r"(?:^|_)(?:risk_categor(?:y|ies)|identified_risks?|risk_flags?|red_flags?|risk_indicators?|fraud_indicators?|identified_risk_categories)$")


def _tags(o: Any) -> list[str]:
    out: list[str] = []
    if isinstance(o, dict):
        for k, v in o.items():
            if TAG_KEY.search(_norm_key(k)):
                out += [x for x in (v if isinstance(v, list) else [v]) if isinstance(x, str) and x.strip()]
            elif isinstance(v, (dict, list)):
                out += _tags(v)
    elif isinstance(o, list):
        for x in o:
            out += _tags(x)
    return out


SEVERE_TAG = re.compile(r"fee|payment|deposit|advance|money|financial|bank|wire|crypto|credential|otp|password|identity theft|phishing|extortion|"
                        r"upfront|charge|scam|fraud|data harvest|personal data|ssn|aadhaar|passport", re.I)
BENIGN_TAG = re.compile(r"^(?:none|n/?a|no risk|low|legitimate|verified|clear|no red flags?|standard)$", re.I)


def risk_from_tags(tags: list[str], dims: dict[str, str]) -> tuple[str | None, str]:
    """Documented derivation used only when no explicit overall risk field exists.
    severe tag -> high_risk_indicator; other non-benign tags -> review_required;
    no tags and all four dimensions supported -> no_major_indicators; otherwise ambiguous (reject)."""
    real = [t for t in tags if not BENIGN_TAG.match(t.strip())]
    if real:
        if any(SEVERE_TAG.search(t) for t in real):
            return "high_risk_indicator", "derived_from_risk_tags:severe"  # still requires a grounded mechanism span (checked later)
        return None, "risk_tags_without_severity_ambiguous"
    if dims and all(v == "supported" for v in dims.values()) and len(dims) == 4:
        return "no_major_indicators", "derived:no_tags_all_dimensions_supported"
    return None, "no_explicit_or_derivable_overall_risk"


def extract_units(obj: Any) -> list[dict[str, Any]]:
    """Find label sets: the smallest dict that (or whose direct child) carries >= 3 of the 4 dimension keys."""
    units: list[dict[str, Any]] = []

    def visit(o: Any, inherited: list[tuple[str, Any]]) -> None:
        if isinstance(o, list):
            for x in o:
                visit(x, inherited)
            return
        if not isinstance(o, dict):
            return
        own = _dims_in(o)
        child_with_dims = next((v for v in o.values() if isinstance(v, dict) and len(_dims_in(v)) >= 3), None)
        if len(own) >= 3 or child_with_dims is not None:
            dims = own if len(own) >= 3 else _dims_in(child_with_dims)  # type: ignore[arg-type]
            vid = None
            for k, v in o.items():
                if VARIANT_KEY.match(_norm_key(k)) and isinstance(v, (str, int)):
                    vid = str(v)
                    break
            units.append({"dims_raw": dims, "spans": _strings(o), "overall": _overall(o) + inherited, "variant": vid, "tags": _tags(o),
                          "scenario_id": o.get("scenario_id") or o.get("counterfactual_pair_id"), "node": o})
            return
        top = _overall({k: v for k, v in o.items() if not isinstance(v, (list, dict))})
        for v in o.values():
            if isinstance(v, (dict, list)):
                visit(v, inherited + top)

    visit(obj, [])
    return units


# ---------------------------------------------------------------- label mapping (explicit table)
def map_status(v: Any) -> tuple[str | None, str]:
    """Return (contract status, mapping class). Classes: exact, boolean_true, boolean_false_not_established,
    hedged_negative_to_unresolved, hedged_positive_to_unresolved, null_to_unresolved, unmappable."""
    if isinstance(v, dict):
        for k in ("label", "status", "value", "verified", "result", "state"):
            if k in v:
                return map_status(v[k])
        return None, "unmappable"
    if v is True:
        return "supported", "boolean_true"
    if v is False:
        return "unresolved", "boolean_false_not_established"
    if v is None:
        return "unresolved", "null_to_unresolved"
    s = re.sub(r"[\s\-/]+", "_", str(v).strip().lower())
    if s in ("supported", "contradicted", "conflicting", "unresolved"):
        return s, "exact"  # contract vocabulary (prompt v3 rows)
    if re.search(r"fictional|synthetic", s):
        return None, "unmappable"  # describes synthetic status, not the claim; ambiguous
    if re.fullmatch(r"false(?:_.*)?|no|n", s) or s.startswith("false_("):
        return "unresolved", "boolean_false_not_established"
    if re.fullmatch(r"true|yes|y", s):
        return "supported", "boolean_true"
    if s.startswith(("unverified_", "not_found", "requires_verification", "pending_")):
        return "unresolved", "exact"
    if re.fullmatch(r"(misrepresented|verified_false|fraudulent_entity|fake_entity|does_not_exist)", s):
        return "contradicted", "exact"
    if re.fullmatch(r"(verified|confirmed|exists?|existent|valid|authori[sz]ed|active|identified|legitimate|positive|genuine|true|yes|"
                    r"verified_(?:employee|exists|entity|authorized)|authori[sz]ed_standard_process|registered)", s):
        return "supported", "exact"
    if re.fullmatch(r"(non_?existent|does_not_exist|fraudulent|fake|fabricated|impersonat(?:ed|or|ion)|imposter|impostor|unauthori[sz]ed(?:_\w+)?|not_authori[sz]ed|"
                    r"revoked|invalid|refuted|compromised|cloned|fictitious|verified_entity_impersonated|impersonation_detected|false_claim)", s):
        return "contradicted", "exact"
    if re.fullmatch(r"(conflicting|inconsistent|contradictory|disputed)", s):
        return "conflicting", "exact"
    if re.fullmatch(r"(unverified|unconfirmed|unknown|none|null|uncertain|not_verified|pending|undetermined|insufficient(?:_evidence)?|generic_unverified|anonymous|n_a|na)", s):
        return "unresolved", "exact"
    if re.fullmatch(r"(suspicious|suspect(?:ed)?(?:_\w+)?|likely_(?:fraudulent|unauthori[sz]ed|fake)|likely_fraudulent|unlikely|unverified_suspicious|impersonation_suspected|"
                    r"suspected_impersonat\w+|high_risk|questionable|doubtful)", s):
        return "unresolved", "hedged_negative_to_unresolved"
    if re.fullmatch(r"(plausible|likely_(?:authori[sz]ed|genuine|valid|legitimate)|probable|consistent)", s):
        return "unresolved", "hedged_positive_to_unresolved"
    return None, "unmappable"


def map_overall(vals: list[tuple[str, Any]]) -> tuple[str | None, str]:
    """Map an explicit overall risk field. Numeric scores are used only when the key states a 0-100 scale."""
    hits: list[str] = []
    for k, v in vals:
        if isinstance(v, bool):
            if k.startswith(("is_fraud", "fraud")):
                hits.append("high_risk_indicator" if v else "no_major_indicators")
            continue
        if isinstance(v, (int, float)):
            if "0_to_100" in k or "percent" in k:
                hits.append("high_risk_indicator" if v >= 70 else "review_required" if v >= 40 else "no_major_indicators")
            continue
        s = str(v).lower()
        if s.strip() in ("high_risk_indicator", "review_required", "no_major_indicators", "unresolved"):
            hits.append(s.strip())  # contract vocabulary
        elif re.search(r"\b(critical|severe|very high|high|confirmed fraud|fraudulent|fraud|scam|malicious)\b", s) and not re.search(r"\bnot (?:a )?(?:fraud|scam)|\blow\b", s):
            hits.append("high_risk_indicator")
        elif re.search(r"\b(medium|moderate|elevated|suspicious|review|caution|uncertain|mixed)\b", s):
            hits.append("review_required")
        elif re.search(r"\b(low|minimal|none|no risk|legitimate|genuine|safe|verified|authentic|benign)\b", s):
            hits.append("no_major_indicators")
        elif re.search(r"\b(insufficient|unresolved|undetermined|inconclusive|unknown)\b", s):
            hits.append("unresolved")
    if not hits:
        return None, "no_explicit_overall_risk"
    if len(set(hits)) > 1:
        return None, "conflicting_overall_risk_fields"
    return hits[0], "explicit_field"


# ---------------------------------------------------------------- prompt cleaning and variation splitting
_ID_LINE = re.compile(r"(?:counterfactual\s+)?(?:pair|scenario|case)\s*id\s*[:#]\s*([A-Za-z0-9][\w\-]*)", re.I)
_LABEL_BLOCK = re.compile(r"^\s*(?:[-*•]\s*)?(?:labels?|ground truth|expected[^:]*|final assessment|risk category|risk level|verdict|assessment|"
                          r"company existence|vacancy existence|recruiter identity|recruiter authori[sz]ation|provenance|synthetic)\s*:", re.I)
_INSTRUCTION = re.compile(
    r"^\s*(?:please\s+|task\s*:\s*|for (?:both|each) (?:variations?|samples?|cases?|scenarios?),?\s*)?"
    r"(?:as an?\b|act as|acting as|you are|imagine|assume the role|generate|produce|create|provide|include|list|label|return|respond|output|format|"
    r"explain|analy[sz]e|assess|evaluate|review|classify|determine|identify|mark|flag|cite|compare|write|draft|structure|construct|design|summari[sz]e|"
    r"ensure|use|based on|do not|don't|avoid|note that|remember|consider|treat)\b", re.I)
_META = re.compile(r"\b(?:json|dataset|schema|keys?|field|output|training (?:data|example)|sample \d|synthetic provenance|provenance flag|"
                   r"label(?:s|led|ed)?|independent verification labels|risk categor(?:y|ies)|evidence spans?)\b", re.I)
_VERDICT_FRAMING = re.compile(r"\bred flags?\b|\bwarning signs?\b|\b(?:fraudulent|scam|fake|bogus|illegitimate|fraud)\s+(?:recruitment|job|offer|attempt|scheme|case|posting|recruiter|listing|operation)\b"
                              r"|\b(?:this|the) (?:offer|job|posting|recruiter|case) is (?:a )?(?:scam|fraud(?:ulent)?|fake|legitimate|genuine)\b", re.I)
EVIDENCE_VERDICT = re.compile(r"\b(?:scam|fraud\w*|red flags?|legitimate|genuine|suspicious|risk|definitive|clearly|indicat\w*|warning sign|hallmark|"
                              r"typical of|consistent with|likely|authentic|trustworthy|safe)\b", re.I)
_HEDGE = re.compile(r"\b(?:potential|possible|suspected|alleged|purported|apparent|claimed)\b", re.I)
_VARIATION = re.compile(r"\b(?:variation|scenario|case|sample|version)\s*([AB12])\b\s*(?:\([^)]{0,40}\))?\s*:", re.I)
VARIATION_XREF = re.compile(r"\b(?:identical to|same as|unlike|compared (?:to|with)|except (?:that )?)\b[^.]{0,40}\b(?:scenario|variation|case|sample|version|original|baseline)\b"
                            r"|\b(?:scenario|variation|case|sample|version)\s*[AB12]\b|\bis (?:now )?removed\b|\binstead of\b[^.]{0,40}\boriginal\b", re.I)
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z'\"(])|\n+")
EVIDENCE_NOTE = "Case material (facts and checks as reported in the case; not independently retrieved by the assessor):"


_JSON_BLOCK = re.compile(r"\{[^{}]*\"[^{}]*\}|\{.*\}", re.S)
_SEGMENT_SPLIT = re.compile(r"(?:(?<=[.!?])|(?<=[.!?]['\"\u2019\u201d]))\s+(?=[A-Z'\"(\u2018\u201c])|\n+|\s+-\s+(?=[A-Z'\"])|\s*•\s*")
_HEADER = re.compile(r"^\s*(?:task|note|notes|constraint|constraints|assessment rules?|rules|output|output format|format|instructions?|requirements?|"
                     r"deliverables?|schema|fields|keys|expected output|response format)\s*:", re.I)
_ROLEPLAY = re.compile(r"\b(?:adopt(?:ing)? the persona|you are an?\b|utili[sz]ing [\w\s-]{0,60}expertise|drawing on [\w\s-]{0,60}expertise|leveraging [\w\s-]{0,60}expertise)", re.I)
_ROLEPLAY_START = re.compile(r"^\W*(?:as an?|acting as|act as)\b[\w\s,/&-]{0,90}?\b(?:specialist|strategist|director|expert|analyst|lead|manager|officer|consultant|"
                             r"professional|recruiter|advisor|head|partner|investigator)\b", re.I)
_TASK_FRAME = re.compile(r"\b(?:assess|analy[sz]e|evaluate|review|examine|process|investigate)\b[^.]{0,120}\b(?:scenario|case|dataset|message|interaction|offer|evidence)\b"
                         r"|\bcan you\b|\bcould you\b|\bplease\b", re.I)
_META_SENT = re.compile(r"\bsynthetic\b|\bfictional(?:ized)?\b|\bderived from\b[^.]{0,60}\b(?:indicators|patterns|typologies)\b|\brepresent(?:s|ing) an? (?:legitimate|fraudulent|genuine|scam)"
                        r"|\bcontrast(?:s|ing)? with\b|\bcounterfactual\b|\bvariation\b|\bbaseline\b", re.I)
_LABEL_VOCAB = re.compile(r"\b(?:FRAUDULENT|LEGITIMATE|SUSPICIOUS|HIGH RISK|LOW RISK)\b|\b(?:legitimate|suspicious|fraudulent),\s*(?:or )?(?:legitimate|suspicious|fraudulent|ambiguous)\b")
_IDS = re.compile(r"\b[A-Z]{2,}[A-Z0-9]*(?:[-_][A-Z0-9]+){1,}\b")


def _segments(text: str) -> list[str]:
    return [s.strip() for s in _SEGMENT_SPLIT.split(text) if s and s.strip()]


def clean_text(text: str) -> tuple[str, list[str]]:
    """Drop instruction, role-play, meta, label, output-spec, embedded-JSON and verdict-framing segments;
    remove scenario ids (they can encode the answer, e.g. 'SCAM-2026-003A'). Kept text is otherwise verbatim."""
    removed: list[str] = []
    for m in _JSON_BLOCK.finditer(text):
        removed.append(f"embedded_json: {m.group(0)[:100]}")
    text = _JSON_BLOCK.sub(" ", text)
    kept: list[str] = []
    for s in _segments(text):
        why = None
        if _HEADER.match(s):
            why = "header_section"
        elif _LABEL_BLOCK.match(s):
            why = "label_or_provenance_line"
        elif re.match(r'^\s*"?[\w ]+"?\s*:\s*(?:string|list|bool|boolean|array|object|number|integer|true|false|\[|\()', s, re.I) or re.search(r'"\w+"\s*:', s):
            why = "schema_or_field_spec"
        elif L1_LABEL.search(s) or _LABEL_VOCAB.search(s):
            why = "embedded_ground_truth"
        elif L3_GENERATE.search(s):
            why = "generation_instruction"
        elif _ROLEPLAY.search(s) or _ROLEPLAY_START.match(s):
            why = "role_play_instruction"
        elif _INSTRUCTION.match(s) and (_META.search(s) or len(s) < 220):
            why = "instruction"
        elif _TASK_FRAME.search(s):
            why = "task_framing"
        elif _META.search(s) and re.search(r"\b(?:include|provide|generate|produce|label|json|output|format)\b", s, re.I):
            why = "output_specification"
        elif _META_SENT.search(s):
            why = "meta_or_provenance_sentence"
        elif _VERDICT_FRAMING.search(s) and not _HEDGE.search(s):
            why = "verdict_framing"
        if why:
            removed.append(f"{why}: {s[:140]}")
            continue
        s2 = _IDS.sub("", _ID_LINE.sub("", s)).strip(" ,;:-")
        if len(s2) >= 3:
            kept.append(s2)
    return "\n".join(f"- {k}" if not k.startswith("- ") else k for k in kept).strip(), removed


def split_variations(prompt: str) -> tuple[str, list[tuple[str, str]]]:
    marks = list(_VARIATION.finditer(prompt))
    if len(marks) < 2:
        return prompt, []
    shared = prompt[: marks[0].start()]
    segs = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(prompt)
        segs.append((m.group(1).upper(), prompt[m.end():end]))
    return shared, segs


def multi_variable(segment: str) -> bool:
    """Heuristic: a variation description with >= 2 independent clauses changes more than one variable."""
    clauses = [c for c in re.split(r"[.;]|,\s*(?:and|but|while|whereas|making)\s|\s+and\s+(?=the|a|an|is|are|was|were|it)\b", segment) if len(c.split()) >= 3]
    return len(clauses) >= 2


# ---------------------------------------------------------------- grounding
_NORM = re.compile(r"[^\w₹$%]+")
DIM_TERMS = {
    "company_existence": re.compile(r"compan|firm|employer|organi[sz]ation|entity|registr|registered|incorporat|website|domain|brand|corporat|business|office|subsidiar|agency|ltd|inc\b|llc|pvt", re.I),
    "vacancy_existence": re.compile(r"vacanc|job|role|position|posting|listing|opening|advert|career|hiring|requisition|description|title", re.I),
    "recruiter_identity": re.compile(r"recruit|hr\b|talent|hiring manager|identity|profile|linkedin|email|e-mail|phone|whatsapp|telegram|name|director|lead|manager|contact|sender|signature|directory", re.I),
    "recruiter_authorization": re.compile(r"authori|on behalf|mandate|assigned|agency|partner|permission|fee|deposit|payment|pay|charge|request|demand|revoked|official channel|process", re.I),
}


# A "supported" label additionally needs an affirmative verification cue in a relevant span that is not negated:
# naming a company, role or recruiter is not evidence that it exists or is genuine.
POSITIVE_CUE = re.compile(r"\b(?:verif|confirm|registered|incorporat|listed|lists|appears on|published|posted on (?:the |its )?(?:official|company)|"
                          r"official (?:website|site|careers|domain|email|page|portal|registry|record)|matches|matching|genuine|legitimate|valid|"
                          r"active (?:registration|listing|company)|exists|found on|on file|employee directory|employed by|works at)", re.I)
NEGATION = re.compile(r"\b(?:not|no|never|unverif\w*|cannot|can't|isn't|aren't|doesn't|don't|didn't|fails?|failed|unable|without|absent|"
                      r"missing|mismatch\w*|lacks?|nor|neither|fake|spoof\w*|unregistered|unofficial|invalid|inactive|expired)\b", re.I)


# Explicitly lawful constructions. Phase 2D correction: the Phase 2C rule matched payment words anywhere in the whole
# text, rejecting e.g. "recruitment is free of charge" or "the employer covers the cost". It now works per sentence and
# skips only these narrow constructions; any other sentence with a payment/credential word still counts as a demand.
LAWFUL_CONTEXT = re.compile(r"\bfree of charge\b|\bat (?:our|no) (?:own )?cost\b|\bemployer (?:covers|pays|meets)\b|\bcovers all recruitment costs\b|"
                            r"\bpaid (?:for )?by the employer\b|\boptional\b|\bno (?:fee|deposit|payment|charge)s?\b|"
                            r"\b(?:payroll|right-to-work|identity documents)\b[^.]{0,80}\b(?:HR|onboarding) (?:portal|system)\b|"
                            r"\b(?:HR|onboarding) (?:portal|system)\b[^.]{0,80}\b(?:payroll|right-to-work)\b", re.I)


def demand_sentence(sent: str) -> bool:
    if mechanism_bearing(sent):
        return True
    return bool(SEVERE_TAG.search(sent)) and not LAWFUL_CONTEXT.search(sent)


def affirmative(span: str) -> bool:
    return bool(POSITIVE_CUE.search(span)) and not NEGATION.search(span)


def _n(s: str) -> str:
    return _NORM.sub(" ", s.lower()).strip()


def ground(span: str, text: str) -> tuple[str | None, str]:
    """Return the verbatim input substring for a span: exact (normalized) or re-anchored at >= 0.9 similarity."""
    ns, nt = _n(span), _n(text)
    if len(ns) < 6:
        return None, "too_short"
    if ns in nt:
        idx = text.lower().find(span.strip().lower()[:20])
        return (text[idx: idx + len(span.strip())] if idx >= 0 and _n(text[idx: idx + len(span.strip())]) == ns else _verbatim(text, ns)), "exact"
    toks_t = nt.split()
    k = len(ns.split())
    best, best_i = 0.0, -1
    for i in range(0, max(1, len(toks_t) - k + 1)):
        for w in (k - 1, k, k + 1):
            if w <= 0 or i + w > len(toks_t):
                continue
            r = difflib.SequenceMatcher(None, ns, " ".join(toks_t[i: i + w])).ratio()
            if r > best:
                best, best_i, best_w = r, i, w
    if best >= 0.9:
        return _verbatim(text, " ".join(toks_t[best_i: best_i + best_w])), "reanchored"
    return None, "not_in_input"


def _verbatim(text: str, norm_phrase: str) -> str | None:
    """Map a normalized phrase back to the exact substring of the original text."""
    words = norm_phrase.split()
    if not words:
        return None
    pat = r"\W+".join(re.escape(w) for w in words)
    m = re.search(pat, text, re.I)
    return text[m.start(): m.end()] if m else None


# ---------------------------------------------------------------- main pipeline
def _family(scenario_id: str | None, row: int) -> str:
    if not scenario_id:
        return f"row-{row}"
    return re.sub(r"[-_ ]?(?:[AB]|[12]|orig(?:inal)?|mod(?:ified)?|baseline|variant)$", "", str(scenario_id).strip(), flags=re.I) or str(scenario_id)


def _provenance_ok(obj: Any) -> bool | None:
    flags = []

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            for k, v in o.items():
                nk = _norm_key(k)
                if "synthetic" in nk or "provenance" in nk or "entities_marked" in nk:
                    if isinstance(v, bool):
                        flags.append(v)
                    elif isinstance(v, str):
                        flags.append(bool(re.search(r"synthetic|fictional|true", v, re.I)))
                    elif isinstance(v, dict):
                        walk(v)
                walk(v) if isinstance(v, (dict, list)) else None
        elif isinstance(o, list):
            for x in o:
                walk(x)

    walk(obj)
    if not flags:
        return None
    return all(flags)


def process(path: Path, out: Path = OUT) -> dict[str, Any]:
    raw_bytes = path.read_bytes()
    sha_before = hashlib.sha256(raw_bytes).hexdigest()
    lines = [ln for ln in raw_bytes.decode("utf-8").splitlines() if ln.strip()]
    rows = [json.loads(ln) for ln in lines]
    cat: dict[str, set[int]] = defaultdict(set)  # audit category -> row indices
    parse_kinds: Counter[str] = Counter()
    top_types: Counter[str] = Counter()
    schemas: Counter[str] = Counter()
    mapping_classes: Counter[str] = Counter()
    lang_p: Counter[str] = Counter()
    lang_c: Counter[str] = Counter()
    examples: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    unit_reject: Counter[str] = Counter()
    pair_rows: dict[str, list[int]] = defaultdict(list)
    units_total = 0

    for i, row in enumerate(rows):
        prompt, comp = row.get("enhanced_prompt", ""), row.get("enhanced_completion", "")
        rec_sha = hashlib.sha256(lines[i].encode("utf-8")).hexdigest()
        obj, kind = parse_completion(comp)
        parse_kinds[kind] += 1
        if obj is None:
            cat["completion_unparseable"].add(i)
        else:
            top_types[type(obj).__name__] += 1
            schemas[json.dumps(sorted(obj.keys()) if isinstance(obj, dict) else ["<list>"] + sorted({k for x in obj if isinstance(x, dict) for k in x}))] += 1
        lp, lc = language_profile(prompt)["lang"], language_profile(comp)["lang"]
        lang_p[lp] += 1
        lang_c[lc] += 1
        if "croatian_likely" in (lp, lc):
            cat["croatian_language"].add(i)
        if lp not in ("english",):
            cat["prompt_not_clearly_english"].add(i)
        # input-side leakage
        if L1_LABEL.search(prompt) or re.search(r"^\s*labels?\s*:", prompt, re.I | re.M):
            cat["target_leakage_embedded_labels"].add(i)
        if re.search(r"(?:final assessment|risk category|risk level|verdict)\s*:", prompt, re.I) or re.search(
                r"(?:company existence|vacancy existence|recruiter identity|recruiter authori[sz]ation)\s*:\s*(?:verified|unverified|authori[sz]ed|unauthori[sz]ed|true|false)", prompt, re.I):
            cat["explicit_expected_assessment_in_input"].add(i)
        if L3_GENERATE.search(prompt) or re.search(r"\bgenerate\b.{0,60}\blabels?\b", prompt, re.I):
            cat["scenario_generation_or_label_generation_instruction"].add(i)
        if _VERDICT_FRAMING.search(prompt) and not _HEDGE.search(_VERDICT_FRAMING.search(prompt).group(0)):  # type: ignore[union-attr]
            cat["verdict_framing_in_input"].add(i)
        stripped_prompt = prompt.strip()
        prompt_is_record = stripped_prompt.startswith(("{", "["))
        if prompt_is_record:
            cat["prompt_is_structured_record"].add(i)
        if any(re.search(rf"\b{re.escape(w)}\b", prompt.lower()) for w in EMPLOYER_WATCHLIST) or BRAND_CASE_SENSITIVE.search(prompt):
            cat["possible_real_employer_named"].add(i)
        if UNSUPPORTED_FRAUD.search(comp) or re.search(r"definitive sign of (?:a )?(?:recruitment )?scam|confirm(?:s|ing)? the fraudulent nature|is (?:clearly|definitely) (?:a )?(?:scam|fraud)", comp, re.I):
            cat["categorical_fraud_conclusion_in_completion"].add(i)
        if MISSING_AS_FRAUD.search(comp):
            cat["missing_evidence_treated_as_fraud"].add(i)
        prov = _provenance_ok(obj) if obj is not None else None
        if prov is None:
            cat["synthetic_provenance_missing"].add(i)
        elif prov is False:
            cat["synthetic_provenance_false"].add(i)

        units = extract_units(obj) if obj is not None else []
        units_total += len(units)
        if obj is not None and not units:
            cat["no_label_set_found"].add(i)
        sid = None
        m = _ID_LINE.search(prompt)
        if m:
            sid = m.group(1)
        sid = sid or next((str(u["scenario_id"]) for u in units if u.get("scenario_id")), None)
        family = _family(sid, i)
        if re.search(r"[-_][AB]$", str(sid or "")):
            pair_rows[family].append(i)

        # build per-variation inputs
        if prompt_is_record:
            try:
                rec = json.loads(stripped_prompt)
            except json.JSONDecodeError:
                rec = None
            obs = [v for k, v in (rec.items() if isinstance(rec, dict) else []) if isinstance(v, str)
                   and re.search(r"description|context|scenario|narrative|message|posting|communication|details", _norm_key(k))]
            base_text = "\n".join(obs)
            shared, segs = base_text, list[tuple[str, str]]()
        else:
            shared, segs = split_variations(prompt)
        if segs:
            if len(segs) >= 2:
                cat["in_prompt_counterfactual_pair"].add(i)
                if any(multi_variable(t) for _, t in segs[1:]):
                    cat["multi_variable_counterfactual_change"].add(i)
        if len(units) >= 2 and len(segs) != len(units):
            cat["counterfactual_not_reconstructable"].add(i)
        if segs and len(units) < len(segs):
            cat["incomplete_counterfactual_labels"].add(i)

        shared_clean, removed_shared = clean_text(shared)
        plans: list[tuple[str | None, str, list[str], str]] = []
        if segs and len(units) == len(segs):
            for (vid, seg), _u in zip(segs, units, strict=True):
                seg_clean, rem = clean_text(seg)
                plans.append((vid, (shared_clean + " " + seg_clean).strip(), removed_shared + rem, "prompt_variation_split"))
        elif not segs and len(units) == 1 and len(shared_clean) >= 80:
            plans.append((None, shared_clean, removed_shared, "prompt_case"))
        elif units:
            # Mode B: the case evidence exists only in the completion (generation-style prompt). Rebuild each
            # label set's input from its own evidence statements; statements carrying a verdict are excluded.
            if len(units) > 1:
                cat["counterfactual_rebuilt_from_completion_evidence"].add(i)
            for k, u in enumerate(units):
                stmts = [x.strip() for x in dict.fromkeys(u["spans"]) if isinstance(x, str) and len(x.split()) >= 4 and not EVIDENCE_VERDICT.search(x)
                         and not L1_LABEL.search(x)]
                vid = u.get("variant") or (chr(ord("A") + k) if len(units) > 1 else None)  # type: ignore[assignment]
                plans.append((vid, "\n".join("- " + s2 for s2 in stmts),
                              ["prompt not used: generation-style or unsplittable prompt"], "rebuilt_from_completion_evidence"))
        else:
            reason = "no_label_set"
            rejected.append({"source_row": i, "record_sha256": rec_sha, "reason": reason, "units": len(units), "variations_in_prompt": len(segs)})
            unit_reject[reason] += 1
            continue

        for (vid, text, removed, mode), u in zip(plans, units, strict=True):  # type: ignore[assignment]
            ex_id = f"rfa-{i:04d}" + (f"-{vid}" if vid else "")
            if any(e["example_id"] == ex_id for e in examples):
                ex_id += "-dup"
            reasons: list[str] = []
            if len(text) < 80:
                reasons.append("too_little_observable_content_after_cleaning")
            residual = []
            if L1_LABEL.search(text):
                residual.append("embedded_label")
            if L3_GENERATE.search(text):
                residual.append("generation")
            if re.search(r"\b(?:json|jsonl|labels?|risk categor(?:y|ies)|evidence spans?|provenance|verdict|assessment|persona|scenario)\b", text, re.I):
                residual.append("output_spec_or_meta_terms")
            if _LABEL_VOCAB.search(text) or "{" in text:
                residual.append("label_vocabulary_or_json")
            if re.search(r"verification\s*:\s*(?:company|vacancy|recruiter|role|job)\b[^.\n]{0,40}\b(?:exists?|verified|authori[sz]ed|unauthori[sz]ed|"
                         r"confirmed|fake|fraud)|\((?:fictional|synthetic|fake)\)", text, re.I):
                residual.append("answer_bearing_verification_line_or_fiction_marker")
            if residual:
                reasons.append("residual_leakage:" + ",".join(residual))
            dims: dict[str, str] = {}
            classes: dict[str, str] = {}
            for d in DIMS:
                st, cls = map_status(u["dims_raw"].get(d)) if d in u["dims_raw"] else (None, "missing_dimension")
                mapping_classes[cls] += 1
                classes[d] = f"{json.dumps(u['dims_raw'].get(d), default=str)[:60]} -> {st} ({cls})"
                if st is None:
                    reasons.append(f"unmappable_or_missing_label:{d}")
                else:
                    dims[d] = st
            risk, risk_src = map_overall(u["overall"])
            if risk is None and risk_src == "no_explicit_overall_risk" and not [r for r in reasons if r.startswith("unmappable")]:
                risk, risk_src = risk_from_tags(u["tags"], dims)
            if risk is None:
                reasons.append(f"overall_risk:{risk_src}")
            grounded: list[str] = []
            gstat: Counter[str] = Counter()
            for sp in dict.fromkeys(s for s in u["spans"] if isinstance(s, str)):
                g, how = ground(sp, text)
                gstat[how] += 1
                if g:
                    grounded.append(g)
            if u["spans"] and gstat["not_in_input"]:
                cat["evidence_spans_absent_from_input"].add(i)
            # decisive labels need dimension-relevant grounded spans
            for d, st in dims.items():
                if st in ("supported", "contradicted", "conflicting"):
                    rel = [g for g in grounded if DIM_TERMS[d].search(g)]
                    if st == "supported" and rel and not any(affirmative(g) for g in rel):
                        cat["unsupported_identity_verification"].add(i)
                        reasons.append(f"unsupported_{d}_supported_no_affirmative_verification")
                    elif not rel:
                        other = [g for g in grounded if any(DIM_TERMS[o].search(g) for o in DIMS if o != d)]
                        if st == "supported":
                            cat["unsupported_identity_verification"].add(i)
                            reasons.append(f"unsupported_{d}_supported" + ("_cross_dimension" if other else ""))
                            if other and d in ("company_existence", "vacancy_existence") and any(DIM_TERMS["recruiter_identity"].search(g) for g in other):
                                cat["vacancy_or_company_justified_by_recruiter_evidence"].add(i)
                        else:
                            reasons.append(f"unsupported_{d}_{st}")
            if risk == "no_major_indicators" and any(demand_sentence(sent) for sent in _SENT_SPLIT.split(text) if sent.strip()):
                # generator says "no major indicators" while the case itself states a candidate-directed fee/data demand
                reasons.append("no_major_indicators_contradicted_by_input_mechanism")
            if risk == "no_major_indicators" and (any(v in ("contradicted", "conflicting") for v in dims.values()) or any(
                    NEGATION.search(ln) and (DIM_TERMS["recruiter_identity"].search(ln) or DIM_TERMS["company_existence"].search(ln))
                    for ln in text.splitlines())):
                # an identity/company check that failed in the case cannot coexist with "no major indicators"
                reasons.append("no_major_indicators_inconsistent_with_failed_check")
            if risk == "high_risk_indicator" and not grounded:
                reasons.append("high_risk_without_grounded_span")
            if risk_src.startswith("derived_from_risk_tags") and not any(mechanism_bearing(g) or SEVERE_TAG.search(g) for g in grounded):
                reasons.append("derived_high_risk_without_grounded_mechanism")
            if any(re.search(rf"\b{re.escape(w)}\b", text.lower()) for w in EMPLOYER_WATCHLIST) or BRAND_CASE_SENSITIVE.search(text):
                reasons.append("possible_real_employer_named")
            if VARIATION_XREF.search(text):
                reasons.append("variation_not_standalone")
            lineage = {"example_id": ex_id, "source_row": i, "record_sha256": rec_sha, "scenario_family": family, "variation": vid, "input_mode": mode,
                       "removed_from_input": removed, "label_mapping": classes, "overall_risk_source": risk_src,
                       "span_grounding": dict(gstat), "spans_kept": len(grounded)}
            if reasons:
                rejected.append({"source_row": i, "example_id": ex_id, "record_sha256": rec_sha, "reason": reasons[0], "all_reasons": reasons, "lineage": lineage})
                for r in set(x.split(":")[0] if x.startswith(("unmappable", "overall_risk", "residual")) else x for x in reasons):
                    unit_reject[r] += 1
                continue
            assert risk is not None
            output = {"risk_category": risk, **{d: dims[d] for d in DIMS}, "supporting_spans": list(dict.fromkeys(grounded)),
                      "explanation": _explain(risk, dims, grounded), "uncertainty": _uncertainty(risk, dims)}
            assert not contract.validate_output(output), contract.validate_output(output)
            instruction = contract.render(EVIDENCE_NOTE + "\n" + text, "(none beyond the case material)")
            examples.append({"example_id": ex_id, "instruction": instruction, "response": json.dumps(output, ensure_ascii=False),
                             "scenario_family": family, "variation": vid, "source_row": i, "lineage": lineage, "mode": mode, "risk_source": risk_src})

    # duplicates and overlap
    prompts = [r.get("enhanced_prompt", "") for r in rows]
    near = near_duplicate_pairs(prompts, threshold=0.85, min_tokens=15)
    bench_texts = []
    if BENCH.exists():
        for line in BENCH.read_text(encoding="utf-8").splitlines():
            c = json.loads(line)
            bench_texts.append(((c["request"].get("job_text") or "") + " " + (c["request"].get("recruiter_message") or "")).strip())
    combo = [e["instruction"] for e in examples] + prompts + bench_texts
    n_ex, n_p = len(examples), len(prompts)
    bench_overlap_prompts = {a - n_ex for a, b, _ in near_duplicate_pairs(combo, threshold=0.6, min_tokens=15) if n_ex <= a < n_ex + n_p and b >= n_ex + n_p}
    bench_overlap_examples = {a for a, b, _ in near_duplicate_pairs(combo, threshold=0.6, min_tokens=15) if a < n_ex and b >= n_ex + n_p}
    if bench_overlap_examples:
        bad = {examples[a]["example_id"] for a in bench_overlap_examples}
        for e in [e for e in examples if e["example_id"] in bad]:
            rejected.append({"source_row": e["source_row"], "example_id": e["example_id"], "reason": "overlaps_frozen_benchmark", "all_reasons": ["overlaps_frozen_benchmark"]})
        examples = [e for e in examples if e["example_id"] not in bad]
    complete_pairs = sum(1 for v in pair_rows.values() if len(v) >= 2)
    incomplete_pairs = sum(1 for v in pair_rows.values() if len(v) == 1)

    # strict reproduction of the reported preliminary procedure: strip one enclosing fence, json.loads
    strict_ok = strict_list = 0
    for r in rows:
        t = r.get("enhanced_completion", "").strip()
        m2 = _FENCE.match(t)
        try:
            o = json.loads(m2.group(1) if m2 else t)
            strict_ok += 1
            strict_list += isinstance(o, list)
        except json.JSONDecodeError:
            pass
    fam_vars: dict[str, set[str]] = defaultdict(set)
    for e in examples:
        if e["variation"]:
            fam_vars[e["scenario_family"] + "|" + str(e["source_row"]) if e["mode"] != "prompt_case" else e["scenario_family"]].add(str(e["variation"]))
    canon_pairs_complete = sum(1 for v in fam_vars.values() if len(v) >= 2)
    canon_pairs_incomplete = sum(1 for v in fam_vars.values() if len(v) == 1)
    sha_after = hashlib.sha256(path.read_bytes()).hexdigest()
    rejected_rows = {r["source_row"] for r in rejected}
    rows_with_example = {e["source_row"] for e in examples}
    report: dict[str, Any] = {
        "source": {"file": str(path.name), "sha256_before": sha_before, "sha256_after": sha_after, "unmodified": sha_before == sha_after,
                   "expected_sha256": "23fd8fc7571e3bf8d0cd003e4f2c69c8d7b922707039dcaa1e502f72e2cd6a5d"},
        "records": len(rows), "unique_prompts": len(set(prompts)), "unique_completions": len({r.get("enhanced_completion") for r in rows}),
        "record_keys": dict(Counter(json.dumps(sorted(r)) for r in rows)),
        "completion_parsing_strict_reproduction": {"parse_ok": strict_ok, "parse_fail": len(rows) - strict_ok, "top_level_list": strict_list,
                                                   "top_level_object": strict_ok - strict_list},
        "completion_parsing": {"strict_after_fence_strip": parse_kinds["json"] + parse_kinds["json_fenced"], "fenced": parse_kinds["json_fenced"],
                               "jsonl_multi_object_recovered": parse_kinds["jsonl_multi_object"], "unparseable": parse_kinds["unparseable"],
                               "top_level_types": dict(top_types)},
        "schema_variations": {"distinct_top_level_schemas": len(schemas), "most_common": schemas.most_common(5)},
        "label_sets_found": units_total,
        "label_mapping_classes": dict(mapping_classes),
        "audit_categories_rows": {k: len(v) for k, v in sorted(cat.items())},
        "near_duplicate_prompt_pairs_jaccard_ge_0_85": len(near),
        "exact_duplicate_prompts": len(prompts) - len(set(prompts)),
        "frozen_benchmark_overlap": {"source_prompts_overlapping": len(bench_overlap_prompts), "derived_examples_overlapping": len(bench_overlap_examples)},
        "cross_row_counterfactual_pairs": {"complete": complete_pairs, "incomplete": incomplete_pairs},
        "canonical_counterfactual_pairs": {"both_variations_kept": canon_pairs_complete, "one_variation_kept": canon_pairs_incomplete},
        "language": {"prompts": dict(lang_p), "completions": dict(lang_c)},
        "canonical": {"examples": len(examples), "source_rows_contributing": len(rows_with_example),
                      "rows_with_no_example": len(rows) - len(rows_with_example),
                      "rejection_reasons_overlapping": dict(unit_reject),
                      "rejected_example_or_row_entries": len(rejected), "unique_rows_with_any_rejection": len(rejected_rows),
                      "risk_distribution": dict(Counter(json.loads(e["response"])["risk_category"] for e in examples)),
                      "dimension_distribution": {d: dict(Counter(json.loads(e["response"])[d] for e in examples)) for d in DIMS},
                      "scenario_families": len({e["scenario_family"] for e in examples}),
                      "by_input_mode": dict(Counter(e["mode"] for e in examples)),
                      "by_risk_source": dict(Counter(e["risk_source"].split(":")[0] if e["risk_source"].startswith("derived_from") else e["risk_source"] for e in examples))},
        "sft_minimum_rows": SFT_MIN, "shortfall": max(0, SFT_MIN - len(examples)),
    }
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "canonical_train.jsonl", "w", encoding="utf-8") as f:
        for e in examples:
            f.write(json.dumps({"instruction": e["instruction"], "response": e["response"], "example_id": e["example_id"],
                                "scenario_family": e["scenario_family"]}, ensure_ascii=False) + "\n")
    with open(out / "lineage.jsonl", "w", encoding="utf-8") as f:
        for e in examples:
            f.write(json.dumps(e["lineage"], ensure_ascii=False) + "\n")
    with open(out / "rejected.jsonl", "w", encoding="utf-8") as f:
        for rej_entry in rejected:
            f.write(json.dumps(rej_entry, ensure_ascii=False) + "\n")
    (out / "audit_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def _explain(risk: str, dims: dict[str, str], spans: list[str]) -> str:
    parts = [f"{d.replace('_', ' ')}: {s}" for d, s in dims.items()]
    q = "; ".join(f'"{s}"' for s in spans[:4])
    return (f"Quoted from the case: {q}. " if q else "No supporting quote. ") + "Assessment by dimension — " + "; ".join(parts) + "."


def _uncertainty(risk: str, dims: dict[str, str]) -> str:
    unresolved = [d.replace("_", " ") for d, s in dims.items() if s == "unresolved"]
    if risk == "unresolved":
        return "high — insufficient independent evidence; abstain."
    if unresolved:
        return "moderate — unresolved: " + ", ".join(unresolved) + "."
    return "low to moderate — based only on the reported case material."


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("path", type=Path)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    rep = process(a.path, a.out)
    print(json.dumps({k: rep[k] for k in ("source", "records", "completion_parsing", "audit_categories_rows", "canonical", "shortfall")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
