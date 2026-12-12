> **Superseded** (2026-12-12) by `DEMO_NARRATION.md`, which uses the release UI on port 3100 and the measured Phase 4B results. This outline is kept for history.

# Demo recording outline (target 4 minutes, 1280×720)

Before recording:
- run `scripts\start.cmd`;
- open http://127.0.0.1:3000;
- have the 6 cases from `demo/cases/` ready to paste;
- open http://127.0.0.1:8000/api/models/status in a second tab.

Say once, at the start: **"All companies, people and domains in this demo are fictional; evidence marked user-reported
is what a user says they found, not a live check."**

| Time | Scene | Show | Say |
|---|---|---|---|
| 0:00–0:25 | Problem | Title slide or the empty form | Recruitment fraud is four questions, not one: company, vacancy, recruiter, authorisation |
| 0:25–1:05 | Case 01, impersonating recruiter | Identity panel: company and vacancy supported, recruiter **contradicted**; category "review required" | A real company does not make the recruiter real |
| 1:05–1:40 | Case 02, copied listings | Vacancy: **3 observations → 1 independent origin**; abstains | Copies are one source, not three confirmations (M01) |
| 1:40–2:10 | Case 03, financial request | High-risk indicator with the quoted fee sentence | Every concern is grounded in a quote |
| 2:10–2:40 | Case 04, unusual but legitimate | No major indicators; salary "above range" with its note | High pay and speed alone are context, not fraud |
| 2:40–3:00 | Case 05, insufficient evidence | Abstention and uncertainty text | Missing evidence is not fraud (M05) |
| 3:00–3:30 | Case 06, model contribution | **Before training:** the rules abstain and the trained channel says "not available". **After training:** show the trained channel's grounded span and the capped escalation | Show only what actually ran. Never present a mock or rules output as the trained model |
| 3:30–4:00 | Evidence of rigour | `reports/emscad` grouped vs random (+0.27 PR-AUC illusion); Dataset V2 audit; Adaption provenance table | Results are reported as measured; trained-model results are labelled pending until evaluated |

If the trained model is not ready: record scene 3:00 with "not available", and state that training is pending.
