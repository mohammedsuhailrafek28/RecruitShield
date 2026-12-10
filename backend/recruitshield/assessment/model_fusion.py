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
"""

from __future__ import annotations

import re

from ..core.schemas import DimensionAssessment, ModelAdvice, RiskAssessment

_WS = re.compile(r"\s+")
POSITIVE_WORDS = {"supported", "verified", "genuine", "confirmed", "legitimate", "weakly_supported"}
RANK = {"insufficient_evidence": 0, "no_major_indicators_observed": 1, "review_required": 2, "high_risk_indicators": 3}
MIN_SPAN_CHARS = 8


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
    if bad:
        notes.append(f"{tag}: {len(bad)} cited span(s) not found in the material were discarded (E1).")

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
            notes.append(f"{tag}: high-risk judgement without a grounded span — not applied (E1).")
        else:
            target = "review_required" if all_supported else "high_risk_indicators"
            if all_supported:
                notes.append(f"{tag}: escalation capped at review because all four dimensions are independently supported (E2).")
    elif label == "review_required":
        if ok:
            target = "review_required"
        else:
            notes.append(f"{tag}: review judgement without a grounded span — not applied (E1).")
    elif label == "unresolved":
        notes.append(f"{tag}: model is unresolved; no change.")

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
