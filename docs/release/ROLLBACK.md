# Rollback procedure

## A. Roll the whole app back to the emergency fallback (keeps your work)

From the repository root:

```
git status                                   # must be clean; otherwise: git stash push -u -m "before rollback"
git worktree add ..\recruitshield-fallback stable-fallback-v0.2
cd ..\recruitshield-fallback
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1      # fresh venv + npm ci for this copy (about 2-5 minutes)
# stop the other copy first (scripts\stop.ps1 in the original folder), then, in two terminals:
powershell -ExecutionPolicy Bypass -File scripts\run-backend.ps1
powershell -ExecutionPolicy Bypass -File scripts\run-frontend.ps1
```

The fallback tag predates `start.ps1` and `stop.ps1`, so it uses the older two-terminal scripts. Stop them with Ctrl+C in each terminal.

A worktree is a separate folder at the tag; `main` and every other branch stay untouched. To return:

```
(Ctrl+C in both terminals)
cd ..\recruitshield
git worktree remove ..\recruitshield-fallback
```

**Do not** use `git reset --hard` on `main` or on anyone else's branch.

## B. Roll back only the frontend (teammate integration failed)

The stable frontend is the `frontend/` folder at `v0.3.0` (identical to `stable-fallback-v0.2`; Phase 3A did not touch it).
- **Integration was attempted on a separate branch** (recommended, see `docs/frontend/INTEGRATION.md`): stop it, switch back with `git switch main`, and start again. Nothing else to undo.
- **A frontend merge was committed to the submission branch:** `git revert -m 1 <merge-commit>` creates a new commit that restores the stable frontend without rewriting history. Check that `git diff v0.3.0 -- frontend` is empty afterwards.

## C. Roll back a single file

`git restore --source=v0.3.0 -- <path>`

## Verification performed (cloud workspace, 2026-12-11)

At `stable-fallback-v0.2` (`78baa23`), checked out with `git worktree add` into a separate folder:

| Check | Result |
|---|---|
| Backend tests | 150 passed |
| `npm ci` | 372 packages |
| Frontend lint | pass |
| Frontend typecheck | pass |
| Production build | pass (`/` prerendered) |
| Live run (production frontend :3100 + backend :8000) | `/` → 200; `/api/health` through the frontend proxy → `{"status":"ok"}`; `POST /api/investigations` (demo case 03) through the proxy → 202 |
| `scripts/frontend_gate.py` on the fallback frontend | all gates F2–F8 PASS (F1 skipped: dependencies already installed) |

Lesson from the verification: a symlinked `node_modules` breaks the Turbopack build. Always run a real `npm ci` in a rollback copy.
