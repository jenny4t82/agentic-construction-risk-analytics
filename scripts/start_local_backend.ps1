$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$LocalPython = Join-Path $ProjectRoot '.venv-yolo\Scripts\python.exe'
$LocalWeights = Join-Path $ProjectRoot 'weights\best.pt'
if (-not (Test-Path -LiteralPath $LocalPython)) { throw 'The local Python environment is missing.' }
if (-not (Test-Path -LiteralPath $LocalWeights)) { throw 'The local checkpoint is missing.' }
# No private-file writes, signing generation, URL rendering or target normalization.
Set-Location -LiteralPath $ProjectRoot
& $LocalPython -m backend.app.local_runtime local
if ($LASTEXITCODE -ne 0) { throw 'Local startup failed; use the authorized configuration setup process.' }
