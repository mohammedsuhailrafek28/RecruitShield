$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$py = ".\.venv\Scripts\python.exe"
function Step($name, [scriptblock]$cmd) { Write-Host "== $name"; & $cmd; if ($LASTEXITCODE -ne 0) { throw "$name failed" } }
Step "legacy prototype tests" { Push-Location legacy\phase1_prototype; & ..\..\$py -m unittest -q; Pop-Location }
Step "backend pytest" { Push-Location backend; & ..\$py -m pytest -q; Pop-Location }
Step "backend ruff" { Push-Location backend; & ..\$py -m ruff check .; Pop-Location }
Step "backend mypy" { Push-Location backend; & ..\$py -m mypy recruitshield; Pop-Location }
Step "ml pytest" { Push-Location ml; & ..\$py -m pytest -q; Pop-Location }
Step "ml ruff" { Push-Location ml; & ..\$py -m ruff check .; Pop-Location }
Step "ml mypy" { Push-Location ml; & ..\$py -m mypy recruitshield_ml; Pop-Location }
Step "counterfactual suite" { & $py -m recruitshield_ml.counterfactual.evaluate }
Step "frontend lint" { Push-Location frontend; npm run lint; Pop-Location }
Step "frontend typecheck" { Push-Location frontend; npm run typecheck; Pop-Location }
Step "frontend build" { Push-Location frontend; npm run build; Pop-Location }
Write-Host "All checks passed."
