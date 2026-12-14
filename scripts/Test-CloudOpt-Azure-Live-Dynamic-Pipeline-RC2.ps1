$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Python = Join-Path $Backend '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) { throw 'The repository Python environment is unavailable.' }

Push-Location $Backend
try {
    & $Python -m py_compile .\app\azure_provider\live_dynamic_pipeline.py
    if ($LASTEXITCODE -ne 0) { throw 'Dynamic pipeline compile check failed.' }

    $Code = @'
import sys
import uuid
from pathlib import Path

root = Path.cwd().parent
sys.path.insert(0, str(root / "scripts"))
from cloudopt_test_isolation import install_test_isolation
install_test_isolation(root)

from app.azure_provider.live_dynamic_pipeline import _usable

live_prefix = "AZ" + "LIVE" + "-"
scopes = [
    {
        "customer_id": uuid.uuid4().hex,
        "tenant_id": uuid.uuid4().hex,
        "subscription_id": uuid.uuid4().hex,
        "run_id": live_prefix + uuid.uuid4().hex,
    }
    for _ in range(2)
]
evidence = [
    {
        "customer_id": scope["customer_id"],
        "tenant_id": scope["tenant_id"],
        "subscription_id": scope["subscription_id"],
        "source_run_id": scope["run_id"],
        "state": "COLLECTED",
        "records": [{"evidence_id": uuid.uuid4().hex}],
    }
    for scope in scopes
]

for index, (scope, document) in enumerate(zip(scopes, evidence)):
    assert _usable(document, scope["run_id"])
    assert not _usable(document, scopes[1 - index]["run_id"])
    assert not _usable({**document, "state": "NOT_COLLECTED"}, scope["run_id"])

print("CLOUDOPT AZURE LIVE DYNAMIC PIPELINE RC2 SYNTHETIC ISOLATION PASS")
'@
    & $Python -c $Code
    if ($LASTEXITCODE -ne 0) { throw 'Dynamic pipeline synthetic contract failed.' }
}
finally {
    Pop-Location
}

Write-Host 'CLOUDOPT AZURE LIVE DYNAMIC PIPELINE RC2 VALIDATION PASS' -ForegroundColor Green
