# Owner commands: final release (for review; nothing here has been run)

All commands run on the laptop, in PowerShell, from `C:\Users\HAIL\Downloads\RecruitShield_phase1\recruitshield`.
Nothing has been pushed, merged or tagged. Remote `origin` is `https://github.com/mohammedsuhailrafek28/RecruitShield.git`,
which currently has `main` and `feat/frontend-experience`, both at `50be301`.

## Release state

| Ref | Commit | Notes |
|---|---|---|
| `feat/stitch-release-ui` | see `git log -1 feat/stitch-release-ui` (release candidate) | primary competition release |
| `feat/trained-model-integration` | `0c3e6f2` | the two Phase 4B fixes, fast-forwarded (same commits as on the release branch) |
| `backup/trained-model-integration-pre-cherrypick` | `aaae950` | cloud-only safety ref |
| `main` / `origin/main` | `50be301` | an ancestor of the release branch, so a merge would be a fast-forward |
| tags `stable-fallback-v0.2` `b579588`, `v0.3.0` `14c4067`, `dataset-final-049031fb` `ae43584` | unchanged | local only; never pushed |
| `feat/frontend-experience` (teammate) | `50be301` | untouched |

## 1. Bring the laptop to the release (no push)

The bundle `bundles\frontier-final.bundle` has already been fetched into `feat/stitch-release-ui`. The rest:

```powershell
git stash push --include-untracked -m "pre-release local files (backup: ..\backups\pre-release-20261212T000104Z)"
git checkout feat/stitch-release-ui
git merge-base --is-ancestor feat/trained-model-integration 0c3e6f2 ; if ($LASTEXITCODE -eq 0) { git branch -f feat/trained-model-integration 0c3e6f2 }
git log --oneline -3
```

Then follow `docs/release/WINDOWS_STARTUP.md` and `docs/release/LAPTOP_ACCEPTANCE_CHECKLIST.md`.

## 2. Pre-push checks

```powershell
git status --short                                             # expect clean
git grep -I -n -E "hf_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9]{30,}|ADAPTION_API_KEY=[A-Za-z0-9]" -- . ":!docs/submission/ARTIFACT_CHECKLIST.md"   # expect no output
git ls-files models data .env* | Select-Object -First 5     # expect no output (gitignored)
$env:PYTHONPATH = "$PWD\backend;$PWD\ml"; .\.venv\Scripts\python scripts\verify_phase4b.py    # expect PHASE 4B RESULTS: VERIFIED
```

## 3. Tag the accepted release

Do this only after the checklist is signed off. Tag the exact commit you accepted.

```powershell
git tag -a v1.0.0-rc1 feat/stitch-release-ui -m "RecruitShield competition release candidate (AI BuildFest 2026). Results: selected 50-case synthetic frozen subset, not real-world accuracy."
git show --stat --oneline v1.0.0-rc1 | Select-Object -First 3
```

## 4. Push

This needs your authorisation; your GitHub credentials are used.

```powershell
git push origin feat/trained-model-integration
git push origin feat/stitch-release-ui
git push origin v1.0.0-rc1
# optional: publish the earlier fallback tags as well
git push origin v0.3.0 stable-fallback-v0.2 dataset-final-049031fb
```

Do not push `backup/*` refs; they are cloud-only and do not exist on the laptop.

## 5. Merge into main (choose one)

**A. Pull request (recommended, keeps a review record):**

```powershell
gh pr create --base main --head feat/stitch-release-ui --title "Competition release: frontend-stitch + Phase 4B results" --body-file docs/status/OPERATION_FRONTIER_STATUS.md
```

**B. Fast-forward locally:**

```powershell
git checkout main
git merge --ff-only feat/stitch-release-ui
git push origin main
```

`--ff-only` refuses if `main` has moved, so it can never create an unexpected merge.

## 6. If something goes wrong after pushing

- **Do not force-push.** Revert with a new commit, or point people to the fallback tag `v0.3.0` (see `docs/release/ROLLBACK.md`).
- **Local stash:** `git stash list` shows the pre-release stash. Its files are also in `..\backups\pre-release-20261212T000104Z\`.
