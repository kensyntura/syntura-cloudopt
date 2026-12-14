$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
if (Test-Path (Join-Path $Root '.venv\Scripts\python.exe')) {
    $Python = Join-Path $Root '.venv\Scripts\python.exe'
} elseif (Test-Path (Join-Path $Root 'backend\.venv\Scripts\python.exe')) {
    $Python = Join-Path $Root 'backend\.venv\Scripts\python.exe'
} else {
    $Python = (Get-Command python -ErrorAction Stop).Source
}
$env:PYTHONDONTWRITEBYTECODE = '1'
& $Python (Join-Path $PSScriptRoot 'run_isolated_regression.py') $PSCommandPath
if ($LASTEXITCODE -ne 0) { throw 'Synthetic regression test failed.' }
