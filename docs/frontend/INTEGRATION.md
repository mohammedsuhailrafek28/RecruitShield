# Frontend acceptance gates and integration procedure

The stable frontend (`frontend/` at tag `v0.3.0`, unchanged since `stable-fallback-v0.2`) is the emergency fallback.
The teammate's frontend replaces it in the submission build only after it passes every gate below. Nothing here edits the
teammate's branch.

## Automated gates (`scripts/frontend_gate.py`)

Run against a **separate checkout** of the teammate's branch, so neither `main` nor their working copy is touched:

```
git fetch <their-remote-or-bundle> <their-branch>
git worktree add ..\rs-teammate-fe <their-branch>
.venv\Scripts\python scripts\frontend_gate.py ..\rs-teammate-fe\frontend
```

| Gate | Requirement |
|---|---|
| F1 | `npm ci` succeeds (lockfile committed and consistent) |
| F2 | `npm run lint` passes |
| F3 | `tsc --noEmit` passes |
| F4 | `next build` (production) succeeds |
| F5 | the built app serves `/` with HTTP 200 |
| F6 | `/api/*` is proxied to the backend (health check through the frontend) |
| F7 | the full API contract check (all 6 demo cases, error codes, model status) passes **through the frontend's proxy** |
| F8 | the source renders every required field group (risk, 4 identity dimensions, evidence, contradictions, source dependencies, salary, uncertainty, model status, mock labelling) |

Result: `reports/frontend_gate/<name>.json`. The stable frontend passes F2–F8 (verified 2026-12-11; F1 was skipped because dependencies were already installed).

## Manual acceptance checklist (a person clicks through it with the demo cases)

Load each `demo/cases/*.json` request (paste the fields, or POST it and open the result):

- [ ] **Input:** job text, recruiter message, company, domain, vacancy, recruiter, salary, salary references and user evidence can all be entered; an empty submission shows the 422 message, not a crash.
- [ ] **Risk:** the category and its rationale are visible. "Insufficient evidence" reads as **abstaining**, not as safe or as fraud.
- [ ] **Identity:** all four dimensions show their own status (case 01: company and vacancy supported, recruiter **contradicted**).
- [ ] **Evidence:** each item shows source type, stance and text; user-reported evidence is not presented as live verification.
- [ ] **Contradictions** are listed, or a "none detected" message appears.
- [ ] **Source dependencies:** case 02 shows **3 observations → 1 independent origin** for the vacancy.
- [ ] **Salary:** case 04 shows the above-range context **and** the note that salary alone never establishes fraud.
- [ ] **Uncertainty:** case 05 shows the uncertainty text and missing-evidence states.
- [ ] **Model status:** with no checkpoint, the Adaption-trained channel says **not available**. In mock mode (`RECRUITSHIELD_ADAPTION_MODE=mock`) it says **MOCK, not a trained model**. Never shown as a trained result.
- [ ] **Fictional labelling:** the demo is introduced as fictional examples.
- [ ] Works at 1280×720 (the recording resolution) and on a laptop browser without console errors.
- [ ] Polling stops when the investigation completes or fails; failed investigations show the error.

## Integration procedure

1. The teammate's branch passes F1–F8 **and** the manual checklist. Record the report path and the checker's name.
2. Create an integration branch from `main`: `git switch -c integrate-frontend v0.3.0`.
3. Bring in their frontend: `git merge --no-ff <their-branch>`. Resolve conflicts **only** inside `frontend/`; backend, contract and dataset files must stay as on `v0.3.0` (`git diff v0.3.0 -- backend contracts ml demo` must be empty).
4. Re-run `scripts/frontend_gate.py frontend` and `scripts/check.ps1` on the integration branch.
5. If everything passes, tag `v0.3.1-integrated` and use it for the submission build. If anything fails, follow `docs/release/ROLLBACK.md` section B: stay on `v0.3.0`, whose stable frontend is already known to work.

**Deadline rule:** if the teammate's frontend has not passed by the internal cut-off (see `docs/ops/KNIGHTFALL.md`), the submission ships with the stable frontend.
