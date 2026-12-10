# ADR 0011: Canonicalising the real Adaption export, and contract 1.1

Date: 2026-12-11. Status: accepted.

## Context
The real export (1,000 rows) uses hundreds of output schemas, embeds labels and generation instructions in prompts, and often
marks identity dimensions `supported` without any evidence for them. It also contains fully corroborated legitimate cases,
which contract 1.0 had no risk class for.

## Decision
1. Contract 1.1 adds `no_major_indicators`. As with `unresolved`, model fusion never lets it lower an evidence-based category (E3).
2. `real_export.py` maps labels only through an explicit table. Boolean `false` becomes `unresolved` (not established), hedged values
   become `unresolved`, and anything else is rejected. Labels are never flipped.
3. A `supported` dimension needs a grounded, relevant span with an affirmative, un-negated verification cue. Naming an entity is not evidence.
4. An overall risk comes from an explicit field, from a severe risk tag backed by a grounded mechanism, or from all four dimensions being supported.
   Otherwise the example is rejected. `no_major_indicators` is rejected when the input states a demand or a failed identity or company check.
5. Inputs are cleaned segment by segment (persona, instructions, labels, IDs, meta and verdict framing) and wrapped as "reported in the case",
   so synthetic checks are never presented as live verification. Every removal is recorded in the lineage.

## Consequences
Only 197 of the 1,000 rows survive, which leads to the Phase 2C NO-GO decision and to prompt v3. The same tool audits regenerated data unchanged.
