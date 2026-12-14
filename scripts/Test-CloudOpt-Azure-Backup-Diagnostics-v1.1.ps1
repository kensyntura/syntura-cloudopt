$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Python = Join-Path $Backend '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) { throw 'The repository Python environment is unavailable.' }

Push-Location $Backend
try {
    & $Python -m py_compile .\app\azure_backup_diagnostics_closure\router.py
    if ($LASTEXITCODE -ne 0) { throw 'Backup diagnostics compile check failed.' }

    $Code = @'
import importlib
import sys
import uuid
from pathlib import Path

root = Path.cwd().parent
sys.path.insert(0, str(root / "scripts"))
from cloudopt_test_isolation import install_test_isolation
install_test_isolation(root)

router = importlib.import_module("app.azure_backup_diagnostics_closure.router")

assert "v1.1" in router.RELEASE
scopes = [
    {
        "customer_id": uuid.uuid4().hex,
        "tenant_id": uuid.uuid4().hex,
        "subscription_id": uuid.uuid4().hex,
    }
    for _ in range(2)
]
for index, scope in enumerate(scopes):
    other_scope = scopes[1 - index]
    fixture = {
        "subscriptions": [
            {"subscription_id": scope["subscription_id"]},
            {"subscriptionId": scope["subscription_id"]},
        ]
    }
    scoped_subscriptions = router.subscription_ids(fixture)
    assert scoped_subscriptions == [scope["subscription_id"]]
    assert other_scope["subscription_id"] not in scoped_subscriptions

combined_fixture = {
    "subscriptions": [
        {"subscription_id": scopes[0]["subscription_id"]},
        {"subscriptionId": scopes[1]["subscription_id"]},
        {"id": scopes[0]["subscription_id"]},
    ]
}
combined_subscriptions = router.subscription_ids(combined_fixture)
assert combined_subscriptions == [scope["subscription_id"] for scope in scopes]
print("CLOUDOPT AZURE BACKUP DIAGNOSTICS V1.1 SYNTHETIC SCOPE PASS")
'@
    & $Python -c $Code
    if ($LASTEXITCODE -ne 0) { throw 'Backup diagnostics synthetic contract failed.' }
}
finally {
    Pop-Location
}

Write-Host 'CLOUDOPT AZURE BACKUP DIAGNOSTICS V1.1 VALIDATION PASS' -ForegroundColor Green
