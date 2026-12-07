$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$DemoPython = Join-Path $ProjectRoot '.venv-yolo\Scripts\python.exe'
$DemoWeights = Join-Path $ProjectRoot 'weights\best.pt'
if (-not (Test-Path -LiteralPath $DemoPython)) { throw 'The demo Python environment is missing.' }
if (-not (Test-Path -LiteralPath $DemoWeights)) { throw 'The demo checkpoint is missing.' }
# Explicit demo profile: requires safesite_demo; never rewrites a local URL.
Set-Location -LiteralPath $ProjectRoot
& $DemoPython -m backend.app.local_runtime demo
if ($LASTEXITCODE -ne 0) { throw 'Demo startup failed; use the authorized configuration setup process.' }
