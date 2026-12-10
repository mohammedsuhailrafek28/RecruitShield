# ADR-0001 — Independent repository and modular architecture

Status: accepted (2026-12-10)

## Context
The Phase 1 prototype (`legacy/phase1_prototype`) was a single-file, stdlib-only, rules-only app. The project
must grow into an evidence platform with live providers, a trained model and a UI, without touching ARGUS,
PRAMAAN, CV-SHIELD or other repositories.

## Decision
A new git repository with four independently testable parts:
- `backend/` — Python FastAPI service (`recruitshield` package): schemas, providers, evidence engine, store, adapters.
- `ml/` — separate `recruitshield_ml` package for datasets, splits, baselines, Adaption data tooling. It depends on
  the backend only for the counterfactual evaluation runner; the backend never imports it.
- `frontend/` — Next.js 16 / React 19 / TypeScript 5.9 / Tailwind 4. The browser only calls Next.js; `/api/*` is
  rewritten to the backend, so no CORS or secrets reach the client.
- SQLite (stdlib `sqlite3`) for evidence storage — zero-install, single file, adequate for a local prototype.

The legacy prototype is imported byte-identical (SHA-256 recorded in `legacy/LEGACY_AUDIT.md`) and not modified.

## Consequences
Two Python packages and one Node app must be installed; scripts in `scripts/` do this. SQLite limits
concurrency, which is acceptable for single-user local use.
