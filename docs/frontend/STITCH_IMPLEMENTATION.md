# Stitch export → production frontend

**Source:** `stitch_recruitshield_investigation_workspace_ui.zip`. It contains 12 screen folders and `recruitshield_design_system.md`.
**Target:** `frontend-stitch/`. The original `frontend/` is not modified and remains the fallback.

## Approach

The Stitch HTML was treated as a **visual specification, not source code**. Each screen was rebuilt as typed React
(Next.js 16, App Router) on top of the real API contract. That meant:

- No Stitch HTML was pasted in, and no Tailwind CDN or Material Symbols CDN is used. The app runs offline.
  - Fonts come from `@fontsource`: Instrument Serif, Manrope and IBM Plex Mono.
  - Icons are inline SVGs (`components/Icon.tsx`).
- The design tokens from `recruitshield_design_system.md` are carried over under the same names in the Tailwind 4 `@theme`
  block in `app/globals.css`. This covers the colour roles (`risk-*`, `light-*`), type scale, spacing and radii.
- Every value Stitch showed as sample data was either bound to a real backend field or removed. The removed items were:
  - case counts, confidence percentages and progress percentages;
  - uptime and latency figures;
  - "AI verified" badges.

## Screen mapping

| Stitch screen | Route | Data source | Notes |
|---|---|---|---|
| the_recruitment_labyrinth | `/` | static narrative and committed reports | Rebuilt as the kinetic atrium; see ARCHITECTURAL_ENGINE.md |
| application_overview | `/app` | `GET /api/investigations` (+ details), `/api/models/status` | Stitch KPI tiles replaced by a "needs review" list, an in-progress notice and a recent-cases table, all from real records |
| new_investigation | `/app/new` | `POST /api/investigations` | Fields limited to the request schema; client limits mirror the server's (50,000 / 2,000 / 50 / 10,000) |
| investigation_processing | `/app/cases/[id]` while pending | `progress[]` | Stages come from the real step names. No percentage or ETA |
| investigation_workspace | `/app/cases/[id]` | full investigation | Four pillars, mechanisms, contradictions, unresolved, next steps, channels |
| evidence_intelligence | `/app/cases/[id]/evidence` | `evidence[]`, `provider_runs[]` | Text-only rendering; only http(s) links, opened with `noopener noreferrer nofollow` |
| relationship_explorer | `/app/cases/[id]/relationships` | `identity[].origin_groups` | Drawn only from recorded origin groups; keyboard-selectable nodes; text alternative |
| decision_comparison | `/app/cases/[id]/decision` | `models[]`, `risk` | Rules / EMSCAD / trained / final, plus spans the safeguard rejected |
| investigation_report | `/app/cases/[id]/report` | full investigation | Print stylesheet (A4); 8 sections; limitations stated |
| case_archive | `/app/archive` | `GET /api/investigations` | Search and filters are client-side over the latest 20 (the API's page size) |
| research_model_intelligence | `/app/research` | `lib/generated/research.json` (from committed reports at build time) | Every block names its source file. Missing reports show "not evaluated" |
| system_status | `/app/status` | `/api/health`, `/api/models/status` | "Configured" is kept distinct from "loaded". No uptime figures |
| *(not in Stitch)* demo mode | `/app/demo` | `reports/demo/*` cases | Fictional cases are loaded into a **live** investigation. Recorded runs are labelled as recorded |

## Deliberate deviations

- **The archive shows at most 20 cases.** `GET /api/investigations` returns the latest 20, and the UI says so rather
  than implying a full history.
- **Processing screen.** Stitch showed a percentage bar. The backend reports discrete steps without duration estimates, so
  the UI shows those steps.
- **Trained-model status.** Stitch showed a single "AI model: online" chip. The UI distinguishes three states:
  - not configured;
  - configured (adapter path set; loads on first use);
  - loaded.
- **Landing page.** Stitch's long scroll was compressed to about 4.7 viewport heights of narrative and about 6.1 for the
  whole page (measured; see VISUAL_ACCEPTANCE.md).
