$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$Python = Join-Path $Backend '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) { throw 'The repository Python environment is unavailable.' }

Push-Location $Backend
try {
    & $Python -m py_compile .\app\azure_provider\live_state_router.py
    if ($LASTEXITCODE -ne 0) { throw 'Live state router compile check failed.' }

    $Code = @'
import json
import sys
import uuid
from pathlib import Path
from unittest.mock import patch

root = Path.cwd().parent
sys.path.insert(0, str(root / "scripts"))
from cloudopt_test_isolation import install_test_isolation
install_test_isolation(root)

from app.main import app
from app.azure_provider import live_state_router

required_routes = {
    "/api/azure/live-state/summary",
    "/api/azure/live-state/assessment",
    "/api/azure/live-state/intelligence",
}
registered_routes = {route.path for route in app.routes}
assert required_routes.issubset(registered_routes)

live_prefix = "AZ" + "LIVE" + "-"
assessment_prefix = "AZ" + "RUN" + "-"
scopes = [
    {
        "customer_id": uuid.uuid4().hex,
        "tenant_id": uuid.uuid4().hex,
        "subscription_id": uuid.uuid4().hex,
        "evidence_run_id": live_prefix + uuid.uuid4().hex,
        "assessment_run_id": assessment_prefix + uuid.uuid4().hex,
        "evidence_marker": "synthetic-evidence-" + uuid.uuid4().hex,
    }
    for _ in range(2)
]
summaries = []

for scope in scopes:
    assessment_fixture = [
        {"control_id": uuid.uuid4().hex, "state": "PASS"},
        {"control_id": uuid.uuid4().hex, "state": "PARTIAL"},
    ]
    run = {
        "run_id": scope["assessment_run_id"],
        "state": "CONDITIONAL",
        "reconciled": True,
        "generated_at": "synthetic",
        "scope": {
            "evidence_run_id": scope["evidence_run_id"],
            "collector_mode": "SYNTHETIC",
        },
        "catalogue": {"available": len(assessment_fixture)},
        "assessment": {"applicable": len(assessment_fixture)},
        "customer_intelligence": {"items": len(assessment_fixture)},
    }
    documents = {
        "run": run,
        "resolution": {"results": assessment_fixture},
        "integrity": {"technical": {"state": "CONDITIONAL"}},
        "intelligence": {"summary": {"items": len(assessment_fixture)}, "items": []},
        "canonical": {
            "run_id": scope["evidence_run_id"],
            "customer_id": scope["customer_id"],
            "summary": {
                "customer_id": scope["customer_id"],
                "tenant_id": scope["tenant_id"],
                "resource_count": len(assessment_fixture),
            },
            "subscriptions": [{"subscription_id": scope["subscription_id"]}],
            "domains": [{"name": scope["evidence_marker"], "state": "COLLECTED"}],
            "collection": {"complete": True},
        },
    }
    with patch.object(live_state_router, "_read", side_effect=documents.__getitem__):
        summary = live_state_router.summary()
    assert summary["run_id"] == scope["assessment_run_id"]
    assert summary["evidence_run_id"] == scope["evidence_run_id"]
    assert summary["assessment"]["applicable"] == len(assessment_fixture)
    assert summary["estate"]["subscriptions"] == documents["canonical"]["subscriptions"]
    assert summary["lineage"]["collector_mode"] == "SYNTHETIC"
    summaries.append(summary)

for index, summary in enumerate(summaries):
    other_scope = scopes[1 - index]
    serialized = json.dumps(summary)
    assert other_scope["customer_id"] not in serialized
    assert other_scope["tenant_id"] not in serialized
    assert other_scope["subscription_id"] not in serialized
    assert other_scope["evidence_run_id"] not in serialized
    assert other_scope["evidence_marker"] not in serialized

print("CLOUDOPT AZURE LIVE GUI BINDING SYNTHETIC CONTRACT PASS")
'@
    & $Python -c $Code
    if ($LASTEXITCODE -ne 0) { throw 'Live GUI synthetic contract failed.' }
}
finally {
    Pop-Location
}

Push-Location $Frontend
try {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend production build failed.' }
}
finally {
    Pop-Location
}

Write-Host 'CLOUDOPT AZURE LIVE GUI BINDING RC1 VALIDATION PASS' -ForegroundColor Green
