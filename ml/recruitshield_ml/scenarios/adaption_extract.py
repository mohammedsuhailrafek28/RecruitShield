"""Extract observable case text from Adaption adapt-output fields (Phase 3B).

The real export (job_scam_detection_samples.jsonl) wraps a rewrite of each case in generated task scaffolding (role,
task, instructions, required output) and, in some completions, a generated assessment (verdict, red flags,
recommendations). Only case content may become model input, so:
  * scaffolding sections and instruction paragraphs are removed;
  * a field that contains ANY generated assessment section or conclusion language is rejected as a whole (facts are
    not salvaged from a generated answer);
  * markdown is flattened; what remains is checked for fact equivalence by enhancement.check_enhanced and the
    Phase 3B checks in enhancement.phase3b_checks.
"""

from __future__ import annotations

import re

HEADING = re.compile(r"^\s{0,3}#{1,6}\s*(.*?)\s*#*\s*$")
# Section headings that are generated scaffolding: drop the section, keep looking at the rest.
SCAFFOLD = re.compile(r"\b(?:task|role|instruction|directive|requirement|required|output|deliverable|objective|assignment|guideline|guidance|"
                      r"criteria|constraint|important|crucial|critical|obligation|specification|expected|necessary|structure|"
                      r"analy[sz]e|analysis|examin|evaluat|assess|review)\w*", re.I)
# Section headings that mean the field contains a generated ANSWER: reject the whole field.
ANSWER = re.compile(r"\b(?:conclusion|verdict|recommend\w*|suggest\w*|advice|actionable|next steps|red flags?|green flags?|warning|"
                    r"indicators?|risk|legitimacy|authenticity|credibility|score|justification|limitations|discrepanc\w*|"
                    r"contradictions?|inconsistenc\w*|anomal\w*|suspicious|fraud|scam|deception|signals?|significance|feasibility|"
                    r"plausibility|cover letter|strategy|draft|synthesis|summary of|safety|reconciliation|attractiveness|"
                    r"concerns?|irregularit\w*|behavior|footprint|proceed|caution|the request for money|confirming evidence)\b", re.I)
# Content headings (kept as context; the heading line itself is dropped unless it labels a message)
CONTENT = re.compile(r"\b(?:scenario|context|details?|data|case|evidence|message|correspondence|communication|email|information|findings?|"
                     r"observations?|notes?|background|overview|facts?|record|verification|checks?|steps|results|discoveries|diligence|"
                     r"intelligence|particulars|specifics|input|embedded|included|source|documentation|research|gathered|collected|"
                     r"compiled|submitted|supplied|provided|reference|chronology|timeline|interaction|contact|position|offer|"
                     r"situation|summary|materials|proof|narrative|text)\b", re.I)
INSTRUCTION_LINE = re.compile(r"^\s*(?:\d+[.)]\s*)?(?:\*\*)?\s*(?:analy[sz]e|evaluate|review|assess|examine|determine|identify|your task|you are|"
                              r"act as|please|based on|using the|given the|consider|read the|provide|respond|write|draft|explain|"
                              r"list|outline|summari[sz]e|recommend|advise|conclude|classify|decide|highlight|note any|flag|"
                              r"compare|verify whether|check whether|investigate|scrutini[sz]e|the following)\b", re.I)
# numbered or bulleted instruction items addressed to the model ("3. Recommend immediate next steps ...")
IMPERATIVE_ITEM = re.compile(r"^\s*(?:\d+[.)]|[-*+])\s*(?:\*\*)?\s*(?:identify|list|explain|provide|recommend|advise|assess|evaluate|"
                             r"determine|highlight|summari[sz]e|state|give|outline|classify|rate|assign|suggest|describe|discuss|"
                             r"analy[sz]e|conclude|decide|point out|note|flag|specify|justify|compare|consider|offer|propose|deliver|"
                             r"include|present|detail|weigh|categori[sz]e|indicate whether|answer)\b", re.I)
REQ_ITEM = re.compile(r"^\s*\d+[.)]\s*\*\*[^*]{2,60}\*\*\s*:", re.I)  # "1. **Risk Assessment**: ..." requirement lists
CONCLUSION_WORDS = re.compile(r"\b(?:scam\w*|fraud\w*|legit\w*|illegitimate|genuine|suspicious\w*|red flags?|warning signs?|risk\w*|"
                              r"trustworth\w*|untrustworthy|credib\w*|authentic\w*|dubious|questionable|alarming|concerning|"
                              r"recommend\w*|advis\w*|proceed with caution|verdict|conclusion|likely|unlikely|appears to be|seems|"
                              r"probably|clearly a|safe to|"
                              # Phase 3B manual review: judgement framing Adaption added as field labels
                              r"anomal\w*|discrepanc\w*|inconsisten\w*|consistency|irregular\w*|tactics?|threat\w*|unusual\w*|"
                              r"exceptional\w*|supposed\w*|allegedly|purported\w*|manipulat\w*|"
                              # status vocabulary that restates our labels (target leakage)
                              r"contradict\w*|verified|unverified|unconfirmed|validated|authenticated|corroborat\w*|proven)\b", re.I)


def _flatten(line: str) -> str:
    s = line.rstrip()
    s = re.sub(r"^\s*>\s?", "", s)                      # blockquote
    s = s.replace("**", "").replace("__", "")
    s = re.sub(r"^\s*[*+]\s+", "- ", s)                  # bullets -> "- "
    s = re.sub(r"^\s*-\s+", "- ", s)
    s = re.sub(r"^\s*\d+[.)]\s+(?=[A-Z])", "", s) if re.match(r"^\s*\d+[.)]\s+[A-Z][^:]{0,60}:\s*$", s) else s  # "1. Communication from X:"
    s = re.sub(r"`", "", s)
    return s


def extract_case(field: str) -> tuple[str | None, str, list[str]]:
    """Return (case_text or None, reason, removed_headings)."""
    lines = field.replace("\r\n", "\n").split("\n")
    sections: list[tuple[str | None, list[str]]] = [(None, [])]
    for ln in lines:
        m = HEADING.match(ln)
        if m:
            sections.append((m.group(1), []))
        else:
            sections[-1][1].append(ln)
    kept: list[str] = []
    removed: list[str] = []
    for head, body in sections:
        if head is not None:
            h = re.sub(r"[*_`]", "", head)
            if ANSWER.search(h) and not SCAFFOLD.search(h) or re.search(r"\b(?:conclusion|verdict|final|score|red flags?|recommend)", h, re.I):
                return None, f"generated_assessment_section:{h[:50]}", removed
            if SCAFFOLD.search(h):
                removed.append(h)
                continue
            if not CONTENT.search(h):
                return None, f"unclassified_section:{h[:50]}", removed
            if re.search(r"\b(?:message|correspondence|communication|email)\b.*\b(?:from|by)\b", h, re.I):
                kept.append(_flatten(h).rstrip(":") + ":")  # keep "Message from X:" as a label
        paras = "\n".join(body).split("\n\n")
        for p in paras:
            first = next((x for x in p.split("\n") if x.strip()), "")
            if not first:
                continue
            if INSTRUCTION_LINE.match(re.sub(r"[*>#]", "", first)) and not re.search(r"\".+\"|“.+”", first):
                removed.append(first[:60])
                continue
            plines = [x for x in p.split("\n") if not REQ_ITEM.match(x) and not IMPERATIVE_ITEM.match(x)]
            removed.extend(x[:60] for x in p.split("\n") if IMPERATIVE_ITEM.match(x))
            kept.append("\n".join(_flatten(x) for x in plines))
    text = "\n".join(x for x in kept if x.strip())
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    # drop horizontal rules and empty bullets
    text = "\n".join(x for x in text.split("\n") if not re.fullmatch(r"\s*(?:-{3,}|\*{3,}|_{3,}|-)\s*", x)).strip()
    if not text:
        return None, "no_case_content", removed
    m = CONCLUSION_WORDS.search(text)
    if m:
        return None, f"conclusion_or_evaluative_language:{m.group(0).lower()}", removed
    return text, "ok", removed
