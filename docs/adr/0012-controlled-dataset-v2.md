# ADR 0012: Controlled, provenance-aware Dataset V2

Date: 2026-12-11. Status: accepted.

## Context
The Adaption Invent-a-Dataset export yielded only about 200 usable rows, almost all high risk. Unconstrained generation mixes
labels into inputs and invents verification.

## Decision
1. Scenarios are declared as hidden truth, observable evidence slots and incidental context. Labels come from an explicit,
   versioned policy (`rs-label-policy-1.0`) applied to the observable slots only.
2. Text is rendered from phrasing banks with per-family fixed choices. Counterfactual partners differ in exactly one variable and one sentence.
3. Every row passes the unchanged Phase 2C audit plus extended checks (shortcut probes, template similarity, counterfactual
   integrity, benchmark overlap), and a stratified manual review reported separately.
4. Adaption is used where it adds what the generator cannot: linguistic variety via `datasets.adapt` prompt rephrasing on
   single rows only. Because the platform documents no label or fact preservation, labels are re-attached locally and every
   rephrased row is re-audited. Category-specific Invent-a-Dataset briefs are the fallback.
5. The Phase 2C no_major demand rule now works per sentence, with narrow lawful exceptions (documented in PHASE2D_STATUS.md).

## Consequences
1,600 balanced, audited rows and 240 validated pairs. Known limits: template-based wording; length partly predicts the class;
the policy is conservative (registry-only company existence, networking profiles never count). Adaption enhancement, a cost
quote and model-id confirmation are still pending before training.
