"""Target-leakage and task-alignment checks for the Adaption instruction dataset.

A training row is only useful for the deployed task if its *input* contains what
the model will see at inference time (case material and observable evidence) and
its *output* contains the assessment. These detectors flag rows that teach
something else:

  L1 ground-truth labels or expected assessments embedded in the input
  L2 a single explicit expected risk category / dimension status in the input
  L3 the input asks the model to generate a fictional scenario instead of assessing one
  L4 a counterfactual pair whose inputs differ in more than one place
  L5 output evidence spans that do not occur in the input
  L6 synthetic evidence presented as independently retrieved/verified
"""

from __future__ import annotations

import difflib
import re
from typing import Any

RISK_TOKENS = ("high_risk_indicator", "high_risk_indicators", "review_required", "unresolved", "insufficient_evidence", "no_major_indicators_observed")
STATUS_TOKENS = ("supported", "weakly_supported", "contradicted", "weakly_contradicted", "conflicting", "verified", "unverified", "impersonated", "authorized", "unauthorized")
DIM_TOKENS = ("company_existence", "vacancy_existence", "recruiter_identity", "recruiter_authorization", "company existence", "vacancy existence",
              "recruiter identity", "recruiter authorization", "authorization status", "recruiter status")

L1_LABEL = re.compile(
    r"\b(?:ground[- ]?truth|gold(?:en)? (?:label|answer)|correct (?:answer|label|assessment)|expected (?:output|answer|assessment|risk|label|classification|verdict|result)"
    r"|target (?:label|output)|answer key|this (?:case|scenario|example) is (?:a )?(?:scam|fraud(?:ulent)?|legitimate|genuine))\b"
    r"|\b(?:label|is_fraud|fraudulent|is_scam|verdict)\s*[:=]\s*\S+", re.I)
L3_GENERATE = re.compile(
    r"\b(?:generate|create|write|produce|invent|compose|construct|simulate|design|draft)\b[^.\n]{0,80}\b(?:scenario|example|case|dataset|counterfactual|"
    r"synthetic|fictional|sample|training (?:row|example)|variant)s?\b", re.I)
L6_RETRIEVED = re.compile(
    r"\b(?:independently (?:verified|confirmed|retrieved)|retrieved from|we (?:checked|verified|confirmed)|has been verified|was verified|"
    r"(?:the )?official (?:website|careers page|registry|ats|board) (?:confirms|shows|lists|verifies)|verified (?:on|via|through|against) (?:the )?(?:official|company|mca|registry))\b", re.I)


def single_label_statements(prompt: str) -> list[str]:
    """L2: explicit expected categories. A list of >= 2 allowed categories is an instruction, not a label."""
    low = prompt.lower()
    risk_hits = {t for t in RISK_TOKENS if t in low}
    out: list[str] = []
    if len(risk_hits) == 1:
        out.append(f"risk:{risk_hits.pop()}")
    for dim in DIM_TOKENS:
        for m in re.finditer(re.escape(dim) + r"\s*(?:[:=]|is|was|status(?: is)?)\s*['\"]?(\w+)", low):
            if m.group(1) in STATUS_TOKENS:
                out.append(f"dim:{dim}={m.group(1)}")
    return out


def row_flags(prompt: str, spans: list[str]) -> dict[str, Any]:
    flags: dict[str, Any] = {}
    l1 = [m.group(0)[:80] for m in L1_LABEL.finditer(prompt)]
    if l1:
        flags["L1_embedded_ground_truth"] = l1[:5]
    l2 = single_label_statements(prompt)
    if l2:
        flags["L2_explicit_expected_category"] = l2[:5]
    if L3_GENERATE.search(prompt):
        flags["L3_generation_task"] = L3_GENERATE.search(prompt).group(0)[:100]  # type: ignore[union-attr]
    missing = [s for s in spans if s.strip() and s.strip().lower() not in prompt.lower()]
    if missing:
        flags["L5_span_not_in_input"] = [m[:80] for m in missing[:5]]
    l6 = [m.group(0) for m in L6_RETRIEVED.finditer(prompt)]
    if l6:
        flags["L6_synthetic_evidence_as_retrieved"] = l6[:5]
    return flags


_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def changed_regions(a: str, b: str) -> list[tuple[str, str]]:
    """Sentence-level differing regions between two prompts (L4). Each changed sentence counts as one
    changed variable; edits inside one sentence count once."""
    sa = [x.strip() for x in _SENT_SPLIT.split(a) if x.strip()]
    sb = [x.strip() for x in _SENT_SPLIT.split(b) if x.strip()]
    sm = difflib.SequenceMatcher(None, sa, sb, autojunk=False)
    regions: list[tuple[str, str]] = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        n = max(i2 - i1, j2 - j1)
        for k in range(n):
            regions.append(((sa[i1 + k] if i1 + k < i2 else "")[:120], (sb[j1 + k] if j1 + k < j2 else "")[:120]))
    return regions


def pair_flags(a_prompt: str, b_prompt: str) -> dict[str, Any]:
    regions = changed_regions(a_prompt, b_prompt)
    out: dict[str, Any] = {"changed_regions": len(regions)}
    if len(regions) > 1:
        out["L4_multiple_causal_changes"] = regions[:4]
    if not regions:
        out["identical_inputs"] = True
    return out
