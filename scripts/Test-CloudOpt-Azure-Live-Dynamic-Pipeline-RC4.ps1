$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Python = Join-Path $Backend '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) { throw 'The repository Python environment is unavailable.' }

Push-Location $Backend
try {
    & $Python -m py_compile .\app\azure_provider\live_dynamic_pipeline.py
    if ($LASTEXITCODE -ne 0) { throw 'Dynamic manifest compile check failed.' }

    $Code = @'
import sys
import uuid
from collections import Counter
from pathlib import Path

root = Path.cwd().parent
sys.path.insert(0, str(root / "scripts"))
from cloudopt_test_isolation import install_test_isolation
install_test_isolation(root)

from app.azure_provider.live_dynamic_pipeline import _live_manifest

live_prefix = "AZ" + "LIVE" + "-"
scopes = [
    {
        "provider": "azure",
        "collector_mode": "SYNTHETIC",
        "customer_id": uuid.uuid4().hex,
        "tenant_id": uuid.uuid4().hex,
        "subscription_ids": [uuid.uuid4().hex],
        "evidence_run_id": live_prefix + uuid.uuid4().hex,
    }
    for _ in range(2)
]
assessment_fixture = [
    {"state": "PASS", "evidence_id": uuid.uuid4().hex},
    {"state": "PARTIAL", "evidence_id": uuid.uuid4().hex},
]
states = [item["state"] for item in assessment_fixture]
counts = Counter(states)
applicable = sum(state != "NOT_APPLICABLE" for state in states)
resolved = counts["PASS"] + counts["FAIL"]
partial = counts["PARTIAL"]
unresolved = applicable - resolved - partial
resolution = {
    "coverage": {
        "catalogue": len(assessment_fixture),
        "applicable": applicable,
        "resolved": resolved,
        "partial": partial,
        "unresolved": unresolved,
        "counts": dict(counts),
        "resolved_evidence_coverage_pct": round(resolved / applicable * 100, 2),
        "evidence_assisted_coverage_pct": round((resolved + partial) / applicable * 100, 2),
    }
}
intelligence_fixture = [
    {"item_type": "CONFIRMED_FINDING"},
    {"item_type": "VERIFICATION_REQUIRED"},
    {"item_type": "ASSURANCE"},
]
intelligence_counts = Counter(item["item_type"] for item in intelligence_fixture)
intelligence = {
    "summary": {
        "items": len(intelligence_fixture),
        "confirmed_findings": intelligence_counts["CONFIRMED_FINDING"],
        "verification_queue": intelligence_counts["VERIFICATION_REQUIRED"],
        "assurance_items": intelligence_counts["ASSURANCE"],
    },
    "reconciled": True,
}
integrity = {"state": "CONDITIONAL", "reconciled": True}
manifests = [
    _live_manifest(
        scope=scope,
        resolution=resolution,
        intelligence=intelligence,
        integrity=integrity,
        persist=False,
    )
    for scope in scopes
]

for index, manifest in enumerate(manifests):
    expected_scope = scopes[index]
    other_scope = scopes[1 - index]
    assert manifest["scope"] == expected_scope
    assert manifest["assessment"]["applicable"] == applicable
    assert manifest["assessment"]["resolved"] == resolved
    assert manifest["assessment"]["partial"] == partial
    assert manifest["customer_intelligence"]["items"] == len(intelligence_fixture)
    assert manifest["orchestration"]["stage_count"] == len(manifest["orchestration"]["stages"])
    assert manifest["reconciled"]
    serialized = str(manifest)
    assert other_scope["customer_id"] not in serialized
    assert other_scope["tenant_id"] not in serialized
    assert other_scope["subscription_ids"][0] not in serialized
    assert other_scope["evidence_run_id"] not in serialized

assert manifests[0]["run_id"] != manifests[1]["run_id"]
print("CLOUDOPT AZURE LIVE DYNAMIC PIPELINE RC4 SYNTHETIC MANIFEST PASS")
'@
    & $Python -c $Code
    if ($LASTEXITCODE -ne 0) { throw 'Dynamic manifest synthetic contract failed.' }
}
finally {
    Pop-Location
}

Write-Host 'CLOUDOPT AZURE LIVE DYNAMIC PIPELINE RC4 VALIDATION PASS' -ForegroundColor Green
