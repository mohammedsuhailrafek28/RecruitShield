# Final laptop acceptance checklist (RTX 5050, branch feat/stitch-release-ui)

Do this once, in order, after `docs/release/WINDOWS_STARTUP.md` one-time preparation. It takes about 25 minutes.

**Rule:** tick only what you saw yourself. Where a row says "record", write the value down. If a row fails, use its
fallback and note it: the demo can still go ahead.

Start: `powershell -ExecutionPolicy Bypass -File scripts\start-release.ps1 -SelfTest`.
Use Chrome or Edge, window maximised, zoom 100%.

## A. Startup and model

| # | Check | Pass when | Fallback |
|---|---|---|---|
| A1 | Script prerequisites | Green "ok" lines for imports, ports, trained model (`cuda 2.11.0+cu128 …`) and frontend build | Red line explains it; fix, or `-RulesOnly` |
| A2 | Ports | No "already in use" error. If one appears, its owner is named and nothing was killed | Stop that program yourself, or use `-BackendPort` / `-FrontendPort` |
| A3 | Trained-model availability | Script prints `trained model: available=True` with the AutoScientist LoRA detail; `/app/status` shows the trained model as **configured** | Check `release-backend.log.err`; use `-RulesOnly` and note it |
| A4 | Preload | "no preload errors in the log" after the 50 s wait. Record the load time if shown in Task Manager / the log | As A3 |
| A5 | Self-test | `status=completed … trained_ran=True`. Record the seconds (expected 30–90 s) | `trained_ran=False` → read the "trained channel" line; investigations still work on rules |
| A6 | Results integrity | `scripts\verify_phase4b.py` ends with `PHASE 4B RESULTS: VERIFIED` | Do not quote any number until this passes |

## B. Landing page (http://127.0.0.1:3100)

| # | Check | Pass when |
|---|---|---|
| B1 | Architectural rendering | A limestone atrium: ten galleries with arches and balustrades, wall stairs, bronze rails; north and west walls built; open (cut-away) toward you; no black or blank canvas |
| B2 | Actual moving staircases | While you scroll, the nine central flights **rotate** about the bronze spine. They are not static pictures |
| B3 | Scroll choreography | Six chapters, each with its own headline and scene: (1) spiral; (2) four flights turn to four directions, two teal, two amber; (3) three upper flights align into one straight line, amber; (4) the top flight turns burgundy, swings away and the small bridge retracts; (5) camera looks up into the bronze evidence chamber; (6) the lower four align north in teal. Scrolling back reverses it exactly |
| B3b | Narrative synchronisation | At every chapter, the highlighted rail entry, the dark (active) heading on the left and the scene state are the same chapter. Check while scrolling slowly forward, then back up. The scene settles within about half a second |
| B4 | Camera framing | No wall or slab comes between camera and stairs; no clipping through geometry; labels sit on their flights and stay on screen |
| B5 | Sticky viewport | The 3D panel stays fixed while the text column scrolls; it releases after chapter 6. The whole page is short (about 6 screens) |
| B6 | Smoothness (record) | Subjective: smooth / acceptable / stutters. Optional: Chrome DevTools → Performance → record a scroll, and note the FPS shown. This is the first real-hardware measurement; quote it only if recorded |
| B7 | Graphics settings | The small bottom-right control opens Graphics; switching Full ↔ Lightweight works without errors |
| B8 | Fallbacks | Narrow the window below 1024 px: the canvas is replaced by a static drawing and text chapters |

## C. Application

| # | Check | Pass when |
|---|---|---|
| C1 | Navigation | Every sidebar link opens: Overview, New investigation, Case archive, Demonstration cases, Research & model, System status. Back and forward work; the header "New investigation" button works |
| C2 | Genuine investigation creation | Demonstration cases → **01 genuine company impersonating recruiter** → Load → Start. The processing screen shows real stages (claims, providers, fusion, model, assessment), with no percentages. The case completes; the URL is `/app/cases/<16 hex>` |
| C3 | Processing screen live (pending in the cloud) | During C2, or case 07, you see the stage list update while the trained model runs |
| C4 | Live model inference | Decision comparison tab: the trained-model card says it **ran** (not "unavailable"), with its label/detail. Record the latency if shown |
| C5 | Evidence-grounded final assessment (model contribution) | Run **07 model cheque overpayment** (and/or 08). Recorded run: rules "insufficient evidence", hybrid "high-risk indicators" via the cheque sentence. Workspace: "Decided by rules+adaption_trained", "Rules-only category insufficient_evidence", and a final-assessment bullet "Model-detected indicator (adaption_trained), grounded in the material: \"…cheque…\"". Decision tab: "Escalation accepted" and the note "raised insufficient_evidence → high_risk_indicators using grounded span(s) (E2)". If the model's quote fails the safeguard this time, the final stays "insufficient evidence" and the notes show the rejected span. That is correct behaviour, not a failure; say so in the demo |
| C6 | Model cannot verify or lower | On case 01 the final is not lower than rules, and no pillar becomes "supported" because of the model (decision tab: "Can the model verify identity? Never") |
| C7 | Evidence tab | Evidence items with source type and stance; links open in a new tab; nothing rendered as HTML |
| C8 | Relationships tab | The graph draws evidence → origins → pillars; clicking a node isolates its paths; the text alternative expands |
| C9 | Research metrics | The frozen-subset table shows Rules 30/50, Trained 49/50, Hybrid 43/50; unseen 0/20, 19/20, 13/20; hard-negative escalations 0/20; abstention 10/10; McNemar p = 0.0002; labelled "PARTIAL: 50/132" and synthetic |
| C10 | Investigation report | Report tab → "Print or save as PDF" → the PDF shows 8 sections and the limitations paragraph; no sidebar or buttons in the print. Save one PDF as a submission artefact |
| C11 | Archive | New cases appear, newest first; search and filters work |

## D. Rules-only fallback (KNIGHTFALL C)

| # | Check | Pass when |
|---|---|---|
| D1 | Stop | `scripts\stop-release.ps1` reports both processes stopped and touches nothing else |
| D2 | Rules-only start | `start-release.ps1 -RulesOnly` → `/app/status` shows trained model not configured |
| D3 | Rules-only investigation | Case 07 completes as "insufficient evidence"; the decision tab says the trained model was unavailable. Nothing is labelled "trained" |
| D4 | Original UI fallback | With the backend running, `.\scripts\run-frontend.ps1` → http://127.0.0.1:3000 loads and runs a case (needs `frontend\node_modules`) |
| D5 | Restore | `stop-release.ps1`, then `start-release.ps1` for the demo |

## Sign-off

- [ ] A1–A6 pass
- [ ] B1–B5 pass; B6 recorded
- [ ] C1–C11 pass, or each failure noted with its fallback
- [ ] D1–D5 pass
- [ ] Record in `docs/release/FRONTEND_RELEASE_READINESS.md`: date, the self-test seconds, the B6 note, and any failed rows

When all of the above pass, the release candidate is accepted.
