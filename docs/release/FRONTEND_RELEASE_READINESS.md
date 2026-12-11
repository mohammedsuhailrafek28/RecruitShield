# Frontend release readiness: frontend-stitch

**Branch:** `feat/stitch-release-ui`, local only and not pushed. It is based on `aaae950`
(feat/trained-model-integration) plus the Phase 4B backend fixes.

**Verdict:** **Release candidate, pending one laptop validation pass.** The workflow is complete and runs against the
real backend, and every automated gate passes. Before calling it final, three things need to be seen on the RTX 5050
laptop with the trained adapter configured:

- the trained-model presentation;
- the processing screen during a live run;
- landing-page smoothness on real hardware.

## Gates

| Gate | Result |
|---|---|
| `npm run typecheck` | pass |
| `npm run lint` | pass (0 warnings) |
| `npm test` | 13/13 (7 derive, 6 landing clearance) |
| `npm run build` | pass (13 routes) |
| `scripts/frontend_gate.py frontend-stitch --skip-install` (F2–F8, including the API contract checked through the frontend proxy for all demo cases, and the required-field coverage in `contracts/frontend_fields_v1.json`) | **PASS**, `reports/frontend_gate/recruitshield_frontend-stitch.json` |
| Browser acceptance (Playwright, SwiftShader) | pass; see `docs/frontend/VISUAL_ACCEPTANCE.md` |
| axe-core WCAG 2.0/2.1 A+AA, 12 routes | 0 violations |
| Backend `pytest` | 190 passed, 13 skipped |

## Screen status

| Screen | Status |
|---|---|
| Landing (kinetic atrium) | Implemented and tested (software WebGL). Real-hardware frame rate: runtime validation pending |
| Overview | Implemented and tested |
| New investigation | Implemented and tested (real submission) |
| Processing | Implemented; runtime validation pending (rules-only cases finish before it can be captured) |
| Workspace | Implemented and tested |
| Evidence | Implemented and tested |
| Relationship explorer | Implemented and tested |
| Decision comparison | Implemented and tested (rules-only). Trained-model column: runtime validation pending |
| Report (print / PDF) | Implemented and tested (screen render). Physical print / PDF export not inspected |
| Case archive | Implemented and tested |
| Demonstration cases | Implemented and tested |
| Research & model intelligence | Implemented and tested; figures match `docs/status/PHASE4B_RESULTS.md` |
| System status | Implemented and tested |

## How to run

The backend comes first, unchanged from before:

```powershell
.\scripts\run-backend.ps1
```

To use the trained model, set `RECRUITSHIELD_ADAPTION_CHECKPOINT` exactly as for Phase 4B.

Then start the new frontend in a second terminal:

```powershell
.\scripts\run-frontend-stitch.ps1 -Prod     # production build, http://localhost:3000 (recommended for demos)
.\scripts\run-frontend-stitch.ps1           # dev server
```

The first run executes `npm ci`, which needs network access to the npm registry. Every later run works offline: fonts
and icons are bundled.

## Recovery

- **New frontend misbehaves during a demo.** Stop it and run `.\scripts\run-frontend.ps1`. The original `frontend/` is
  untouched and talks to the same backend on the same port (the KNIGHTFALL fallback).
- **3D landing is slow on the demo machine.** Use the "Lightweight rendering" toggle in the viewport, or go straight to
  `/app`. The workflow does not depend on the landing page.
- **WebGL fails.** The page falls back automatically to a static drawing, and all text remains.
- **Build fails after pulling.** Delete `frontend-stitch/.next`, then run `npm ci` and `npm run build`.

## Known limitations

- The archive lists the latest 20 cases only (the API's page size).
- Only Chromium has been tested.
- No manual screen-reader pass has been done.
- No frame-rate profiling has been done on real hardware.
