# Uploading the final dataset to Adaption (raw processing)

Workflow: Adaption's "run on non-adapted data" page. Upload with `processing_mode="raw"` and a `column_mapping`, then
`datasets.wait_for_completion`. Do not call `datasets.adapt`. Script: `scripts/adaption_upload_final.py` (SDK 0.21.0,
methods verified). The script never runs Adapt and never creates a training run.

## 1. Install the SDK (once)

```powershell
cd C:\Users\HAIL\Downloads\RecruitShield_phase1\recruitshield
.\.venv\Scripts\python -m pip install adaption==0.21.0
.\.venv\Scripts\python scripts\adaption_upload_final.py        # preflight: SDK, hash 049031fb…, 1,622 rows, columns
```

## 2. Set the API key for this terminal only (never typed into chat, never saved in the repo)

Create or copy a key in the Adaption dashboard (API keys / settings), then in the **same** PowerShell window:

```powershell
$s = Read-Host "Adaption API key" -AsSecureString
$env:ADAPTION_API_KEY = [System.Net.NetworkCredential]::new("", $s).Password
Remove-Variable s
```

`Read-Host -AsSecureString` hides the key while you type, and it is not saved in PowerShell history. The variable lasts
until the window closes. Do **not** put the key in `.env`, scripts, or `git` (`git grep -n "ADAPTION_API_KEY="` must
find nothing).

## 3. Read-only check, then upload

```powershell
.\.venv\Scripts\python scripts\adaption_upload_final.py --check      # Gemma model ids offered; any existing upload with this name
.\.venv\Scripts\python scripts\adaption_upload_final.py --upload     # raw upload, wait, verify
```

`--upload` refuses to create a duplicate if a dataset named `recruitshield-final-v2-049031fb` already exists. It prints
and saves `reports\adaption\phase3c\upload_result.json`:
- `dataset_id`;
- `status` (`succeeded` expected);
- `row_count` (1,622 expected);
- `kind` (`uploaded`);
- `configured_column_mapping`;
- `verified` (true or false).

**Charges:** none of the documentation, the raw-upload docs or the SDK's upload helper mentions a charge for uploading or raw processing. The only priced operations in SDK 0.21.0 are Adaptive Data runs (adapt, augment, translate and similar) and document extraction, and none of these is used here. This is not a guarantee, so note your credit balance before and after the upload; they should be equal.

## 4. Read-only hyperparameter comparison (optional)

```powershell
.\.venv\Scripts\python scripts\adaption_upload_final.py --recommend
```

This prints what AutoScientist would use for this dataset and model (the SDK documents "Nothing is launched") next to the saved recipe.

## 5. Training estimate

SDK 0.21.0 has **no estimate option for AutoScientist runs**: `autoscientist.create` has no `estimate` parameter, unlike
the Adaptive Data methods. The run documentation does not describe pricing either. A training cost estimate is therefore
**not available programmatically**. Read it in the UI when you set up the run, if the UI shows one, **before** pressing Launch.

## 6. Next action (needs your authorisation)

1. In the AutoScientist UI, select the new dataset (`recruitshield-final-v2-049031fb`, id from step 3).
2. Choose the Gemma 3 4B model id that `--check` reported, and enter the saved recipe (`configs/adaption/autoscientist_recipe_2026-12-11.json`) with augmentation 0 / 0.
3. Read the cost.
4. Launch only once you have approved that amount.
