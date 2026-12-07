$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$LocalPython = Join-Path $ProjectRoot '.venv-yolo\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $LocalPython)) { throw 'The local Python environment is missing.' }
# Execution still requires separate backup, restore, rehearsal and migration approval.
# No target rewrite or separate identity probe: Alembic guards its own DDL connection.
Set-Location -LiteralPath $ProjectRoot
& $LocalPython -c "import os; from backend.app.database import get_database_url; get_database_url(profile='local'); os.environ.pop('TEST_DATABASE_URL',None); from alembic import command; from alembic.config import Config; command.upgrade(Config('alembic.ini'),'head')"
if ($LASTEXITCODE -ne 0) { throw 'Local migration stopped; verify configuration and recovery prerequisites.' }
