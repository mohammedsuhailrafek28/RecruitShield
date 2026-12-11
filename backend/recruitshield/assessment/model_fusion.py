"""Evidence-constrained integration of the trained model into the final assessment.

The model is not a side panel: its advice can change the final category. It is
constrained so that it cannot manufacture evidence or override it:

  E1  Grounding. A model claim of risk only counts if at least one supporting
      span it cites occurs verbatim (normalized) in the submitted material.
      Ungrounded claims are recorded and rejected.
  E2  Escalation. A grounded ``high_risk_indicator`` raises an abstaining or
      lower category to ``high_risk_indicators``; this is not "missing evidence
      as fraud", because the cited text is present in the material. If every
      identity dimension is independently supported, escalation is capped at
      ``review_required`` (strong corroboration tempers a model-only reading).
      A grounded ``review_required`` raises ``no_major``/``insufficient`` to
      ``review_required``.
  E3  No de-escalation. The model can never lower a category produced by
      evidence (content indicators, contradictions, conflicts).
  E4  No support without evidence. Model statements that a dimension is
      supported/verified are ignored unless that dimension already has
      supporting evidence; recruiter and authorization never inherit support.
  E5  Abstention. If the rules abstained and the model is unresolved or
      ungrounded, the system still abstains.
  E6  Mechanism check (Phase 2B). A verbatim quote is not enough: at least one
      grounded span must describe an actionable mechanism — a request or
      obligation to move money/value, hand over credentials, codes, identity
      documents, accounts, SIMs or devices, or to buy/install/forward something —
      and must not be negated ("we never charge any fee"). Harmless quotes such
      as relocation reimbursement or a no-fee notice cannot raise the category.
"""

from __future__ import annotations

import re

from ..core.schemas import DimensionAssessment, ModelAdvice, RiskAssessment

_WS = re.compile(r"\s+")
POSITIVE_WORDS = {"supported", "verified", "genuine", "confirmed", "legitimate", "weakly_supported"}
RANK = {"insufficient_evidence": 0, "no_major_indicators_observed": 1, "review_required": 2, "high_risk_indicators": 3}
MIN_SPAN_CHARS = 8

_ACTION = (r"(?:pay|paying|paid|transfer|deposit|send|share|tell|give|provide|upload|submit|buy|purchase|order|install|invest|top[- ]?up|recharge|"
           r"settle|clear|courier|forward|repack|dispatch|move|activate|enrol|enroll|register|return|refund|remit|wire|enter|type|read out|"
           r"hand(?:\s+it)?\s+(?:over|to)|keep)")
_OBJECT = (r"(?:fee|fees|deposit|charges?|amount|money|payment|balance|cheque|check|cash|upi|wallet|usdt|crypto|gift ?cards?|card numbers?|"
           r"otp|code|password|pin|cvv|aadhaar|aadhar|pan|passport|bank|account|sim|app|laptop|equipment|kit|membership|course|parcels?|"
           r"franchise|stamp duty|caution money|duty|imps|neft|rtgs|gpay|paytm|phonepe|cheque book|banking kit|debit card|credit card|card details|"
           r"screen-?sharing|remote (?:support|access)|toolkit|₹|rs\.?|inr|\$|usd)")
MECHANISM = re.compile(rf"\b{_ACTION}\b[^.!?\n]{{0,80}}?(?:\b{_OBJECT}\b|₹|\$)|\b{_OBJECT}\b[^.!?\n]{{0,60}}?\b{_ACTION}\b|(?:\b{_OBJECT}\b|₹)[^.!?\n]{{0,60}}?\b(?:is|are|will be|must be)\s+"
                       rf"(?:collected|charged|payable|required|mandatory|due|cleared|adjusted)\b", re.I)
NEGATED = re.compile(r"\b(?:no|never|not|without|free of|zero|don'?t|do not|does not|doesn'?t|will not|won'?t|at no cost)\b", re.I)


# The mechanism must be asked of the candidate: second person, an obligation, an imperative opening,
# or a passive obligation ("... is collected from new joiners"). "Interns receive a stipend paid by
# bank transfer" describes the employer paying and is not a request.
DIRECTED = re.compile(r"\b(?:you|your)\b|\b(?:must|need to|needs to|required to|have to|has to|kindly|please)\b", re.I)
_IMPERATIVE_START = re.compile(rf"^\W*(?:(?:also|then|now|first|just|and)\W+)*(?:{_ACTION}|receive|open|visit|complete|bring|get|collect|log in|sign up)\b", re.I)
_PASSIVE_OBLIGATION = re.compile(r"\b(?:is|are|will be|must be)\s+(?:collected|charged|payable|required|mandatory|due)\b", re.I)


def mechanism_bearing(span: str) -> bool:
    if not MECHANISM.search(span) or NEGATED.search(span):
        return False
    return bool(DIRECTED.search(span) or _IMPERATIVE_START.search(span) or _PASSIVE_OBLIGATION.search(span))


def _norm(s: str) -> str:
    return _WS.sub(" ", s.lower()).strip(" .,'\"")


def grounded_spans(advice: ModelAdvice, material: str) -> tuple[list[str], list[str]]:
    hay = _norm(material)
    ok: list[str] = []
    bad: list[str] = []
    for s in advice.spans:
        n = _norm(s)
        (ok if len(n) >= MIN_SPAN_CHARS and n in hay else bad).append(s)
    return ok, bad


def integrate(risk: RiskAssessment, identity: list[DimensionAssessment], advice: ModelAdvice | None, material: str) -> RiskAssessment:
    out = risk.model_copy(deep=True)
    out.rules_category = risk.category
    if advice is None:
        return out
    tag = advice.source
    notes = out.model_influence
    if not advice.parse_ok:
        notes.append(f"{tag}: output could not be parsed; ignored.")
        return out

    ok, bad = grounded_spans(advice, material)
    def _q(spans: list[str]) -> str:  # transparency: show WHAT was cited (truncated; text the model produced, never rendered as HTML)
        return "; ".join(f"\"{x[:80]}{'…' if len(x) > 80 else ''}\"" for x in spans[:3]) + (" …" if len(spans) > 3 else "")

    if bad:
        notes.append(f"{tag}: {len(bad)} cited span(s) not found in the material were discarded (E1): {_q(bad)}")
    harmless = [x for x in ok if not mechanism_bearing(x)]
    ok = [x for x in ok if mechanism_bearing(x)]
    if harmless:
        notes.append(f"{tag}: {len(harmless)} grounded span(s) describe no suspicious mechanism (or are negated) and cannot raise risk (E6): {_q(harmless)}")

    # E4 — dimension claims never create support
    statuses = {d.dimension.value: d for d in identity}
    for dim, claimed in advice.dims.items():
        d = statuses.get(dim)
        if d is None:
            continue
        if str(claimed).lower() in POSITIVE_WORDS and d.status not in ("supported", "weakly_supported"):
            notes.append(f"{tag}: claim that {dim.replace('_', ' ')} is '{claimed}' rejected — no supporting evidence for that dimension (E4).")

    all_supported = bool(identity) and all(d.status in ("supported", "weakly_supported") for d in identity)
    label = (advice.risk_label or "").lower()
    target = None
    if label == "high_risk_indicator":
        if not ok:
            notes.append(f"{tag}: high-risk judgement without a grounded, mechanism-bearing span — not applied (E1/E6).")
        else:
            target = "review_required" if all_supported else "high_risk_indicators"
            if all_supported:
                notes.append(f"{tag}: escalation capped at review because all four dimensions are independently supported (E2).")
    elif label == "review_required":
        if ok:
            target = "review_required"
        else:
            notes.append(f"{tag}: review judgement without a grounded, mechanism-bearing span — not applied (E1/E6).")
    elif label in ("unresolved", "no_major_indicators"):
        notes.append(f"{tag}: model reports {label}; it can never lower an evidence-based category (E3), no change.")

    if target is not None:
        if RANK[target] > RANK.get(out.category, 0):
            prev = out.category
            out.category = target
            out.abstained = False
            out.decided_by = f"rules+{tag}"
            quote = ok[0][:120]
            out.rationale.append(f"Model-detected indicator ({tag}), grounded in the material: \"{quote}\".")
            notes.append(f"{tag}: raised {prev} → {target} using grounded span(s) (E2).")
            if out.uncertainty.startswith("High"):
                out.uncertainty = "Moderate: indicator identified by the trained model in the submitted text; confirm with the recommended verification steps."
        elif RANK[target] < RANK.get(out.category, 0):
            notes.append(f"{tag}: suggested {target}, lower than evidence-based {out.category}; not applied (E3).")
        else:
            notes.append(f"{tag}: agrees with the evidence-based category.")
    if out.decided_by == "rules" and tag:
        notes.append(f"{tag}: consulted; final category unchanged.")
    return out
