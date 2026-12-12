# Visual and browser acceptance: frontend-stitch

**Run:** 2026-12-12, in the cloud workspace. Headless Google Chrome via Playwright, with WebGL provided by SwiftShader
(software rendering, `--use-angle=swiftshader`). There is no physical GPU in this environment.

**Stack under test:** the production build (`next build` + `next start`) talking to the **real FastAPI backend**
(`uvicorn recruitshield.api.main:app`) in rules-only mode, with no trained adapter configured in the cloud. Nothing was
mocked.

**Scripts:** `frontend-stitch/scripts/visual-check.py` and `frontend-stitch/scripts/a11y-check.py`.

**Evidence:** `reports/frontend/visual/`. This holds 27 screenshots (converted to JPEG at quality 72 for repository
size), `results.json` and `axe.json`.

## Verified

| Check | Result | Evidence |
|---|---|---|
| Six chapter headlines, exact text | All six match | results.json `chapter_headlines` |
| Landing length | Narrative 4.74 viewport heights; whole page 6.14 (target 4–6 for the narrative) | `narrative_height_vh`, `page_height_vh` |
| Sticky 3D viewport | Canvas top stays at 56 px (below the header) in all six chapters | `canvas_top_px_per_chapter` |
| Scroll drives scene state | Each chapter shows its own labels and assembly state | `labels_per_chapter`; landing_ch1…ch6.jpg |
| Camera clipping / occluding slabs | None visible in the six chapter frames (the cutaway design; see ARCHITECTURAL_ENGINE.md) | landing_ch*.jpg |
| Geometric collisions | None at any chapter or interpolated position (automated) | `tests/landing.test.ts` (6 tests) |
| Renderer load | 203–281 draw calls, about 121k–124k triangles per frame | `renderer_per_chapter` |
| three.js isolated to `/` | Not requested by `/app` or `/app/research` | network inspection during this run |
| Reduced motion | Renders; scene jumps to chapter states without easing | landing_reduced_motion.jpg |
| Mobile 390 × 844 | No canvas (static drawing + text chapters); no horizontal overflow | landing_mobile*.jpg, `mobile_*` |
| Real investigation through the UI | Demo case 01 submitted from `/app/new` → completed → workspace, evidence, relationships, decision, report rendered from the live record | new_prefilled, workspace, evidence, relationships, decision, report |
| Invalid / unknown case ids | Format check without a request; 404 shown as "Case not found" | case_invalid_id, case_not_found |
| Archive reflects new cases | Rows present after submissions | archive_after.jpg |
| Mobile workspace | No horizontal overflow | workspace_mobile.jpg |
| Console | 0 page errors, 0 failed requests. 1 console error: the **intentional** 404 from the unknown-case check. Chrome's own background requests to accounts.google.com were blocked by the sandbox proxy; they are unrelated to the app | results.json |
| Accessibility (axe-core 4, WCAG 2.0/2.1 A+AA) | **0 violations on all 12 routes** after fixes: low-contrast case id and stage text; nested interactive role in the relationship graph | axe.json |

## Defects found and fixed during acceptance

1. **Occluding foreground column.** A free-standing column at the near void corner blocked the centre of every frame.
   It was removed.
2. **Collision claim was false.** The first assembly layout used offset pivots and long flights, and the new clearance
   tests failed: flights reached past the void edge and adjacent storeys collided. It was replaced by a single
   central spine with 5.9 m runs, and all tests now pass.
3. **Evidence chamber was buried among the assemblies.** It was moved to the empty top band.
4. **Relationship graph headers overlapped the first row of nodes.** A header band was added.
5. **Decision-comparison cards overflowed on long identifiers.** They now wrap anywhere.
6. **Research table showed n/a for rules and hybrid abstention.** It now uses the scorer's missing-evidence category
   result, which gives 10/10 for both and matches PHASE4B_RESULTS.md.
7. **Favicon 404.** An original icon was added.
8. **Two contrast violations and one nested-interactive violation.** Fixed, as above.

## Not verified (do not claim)

- **Frame rate.** No FPS figure has been measured on any real GPU. SwiftShader timings say nothing about laptop
  performance. Profile on the RTX 5050 laptop in Chrome DevTools (Performance panel) before quoting any number.
- **Processing screen mid-run.** Rules-only cases finish in under a second, so the processing view was not captured
  while a case was running. Its stage logic is unit-tested (`derive.test.ts`). Watch it live on the laptop with the
  trained adapter configured, where a case takes about 50 s.
- **Trained-model states in the live UI.** The cloud has no adapter. The UI paths for `adaption_trained` output,
  rejected spans and model-driven escalation are typed against the real response schema and appear in the recorded
  runs, but have not been rendered from a live trained-model response. This is runtime validation pending, on the laptop.
- **Browser coverage.** Chromium only. Firefox and Safari were not tested.
- **Manual accessibility.** Automated checks only. A screen-reader pass and a full keyboard walkthrough have not been
  done.
- **Lighthouse.** Not run.

## Visual polish pass (2026-12-12)

Same method: headless Chrome with SwiftShader, production build, real backend.

| Check | Result |
|---|---|
| Narrative synchronisation, forward and reverse (11 positions) | **11/11**: article under the reading line = `aria-current` = rail = scene progress (exact) = expected callouts. Before the fix the scene trailed by up to one chapter |
| Landing length | narrative 4.09 vh; page 6.31 vh |
| Sticky viewport | canvas top 56 px in chapters 1–5, 52 px in chapter 6 |
| Renderer load | 179–303 draw calls, 124k–130k triangles |
| Mobile 390 px | no canvas, no horizontal overflow; showcase screenshots load when scrolled into view |
| Console | 0 page errors, 0 failed requests; 1 intentional 404 (the unknown-case check) |
| axe-core WCAG 2.0/2.1 A+AA | **0 violations on all 12 routes**. The first attempt dimmed inactive chapters with opacity, which failed contrast; now only the large headings are dimmed |
| Showcase | three unedited screenshots of demonstration case 01 (fictional company; rules-only run), labelled as such |

**Still not verified:** frame rate on real hardware; the polish on the owner's GPU (checklist B).
