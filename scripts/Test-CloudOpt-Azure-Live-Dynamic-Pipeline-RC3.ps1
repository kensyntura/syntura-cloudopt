$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Python = Join-Path $Backend '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) { throw 'The repository Python environment is unavailable.' }

Push-Location $Backend
try {
    & $Python -m py_compile .\app\azure_provider\live_dynamic_pipeline.py
    if ($LASTEXITCODE -ne 0) { throw 'Dynamic integrity compile check failed.' }

    $Code = @'
import sys
import uuid
from collections import Counter
from pathlib import Path
from unittest.mock import patch

root = Path.cwd().parent
sys.path.insert(0, str(root / "scripts"))
from cloudopt_test_isolation import install_test_isolation
install_test_isolation(root)

from app.azure_provider import live_dynamic_pipeline as pipeline

# Match the versioned product-catalogue gate, not a tenant inventory count.
catalogue_fixture = [{"state": "PASS"} for _ in range(4_144)]
catalogue_fixture[-1]["state"] = "PARTIAL"
states = [item["state"] for item in catalogue_fixture]
counts = Counter(states)
catalogue_count = len(catalogue_fixture)
applicable_count = sum(state != "NOT_APPLICABLE" for state in states)
resolved_count = counts["PASS"] + counts["FAIL"]
partial_count = counts["PARTIAL"]
unresolved_count = sum(
    counts[state]
    for state in ("NOT_COLLECTED", "NOT_VERIFIABLE", "PERMISSION_REQUIRED", "ERROR")
)
coverage = {
    "catalogue": catalogue_count,
    "applicable": applicable_count,
    "resolved": resolved_count,
    "partial": partial_count,
    "unresolved": unresolved_count,
    "counts": dict(counts),
    "resolved_evidence_coverage_pct": round(resolved_count / applicable_count * 100, 2),
    "evidence_assisted_coverage_pct": round(
        (resolved_count + partial_count) / applicable_count * 100, 2
    ),
    "reconciled": sum(counts.values()) == catalogue_count
    and unresolved_count
    == sum(
        counts[state]
        for state in ("NOT_COLLECTED", "NOT_VERIFIABLE", "PERMISSION_REQUIRED", "ERROR")
    ),
}
resolution_fixture = {"coverage": coverage}
live_prefix = "AZ" + "LIVE" + "-"
scopes = [
    {
        "customer_id": uuid.uuid4().hex,
        "tenant_id": uuid.uuid4().hex,
        "subscription_id": uuid.uuid4().hex,
        "run_id": live_prefix + uuid.uuid4().hex,
        "partial_domain": "synthetic-domain-" + uuid.uuid4().hex,
    }
    for _ in range(2)
]
persisted = []

with patch.object(pipeline, "_write", side_effect=lambda path, value: persisted.append(value)):
    results = []
    for scope in scopes:
        resolution = {**resolution_fixture, "source_run_id": scope["run_id"]}
        canonical = {
            "run_id": scope["run_id"],
            "customer_id": scope["customer_id"],
            "tenant_id": scope["tenant_id"],
            "subscriptions": [{"subscription_id": scope["subscription_id"]}],
            "domains": [
                {"name": "synthetic-collected-" + uuid.uuid4().hex, "state": "COLLECTED"},
                {"name": scope["partial_domain"], "state": "PARTIAL"},
            ],
        }
        source_status = {"synthetic-source": {"usable": True}}
        result = pipeline._live_integrity(resolution, canonical, source_status)
        gates = {gate["name"]: gate for gate in result["gates"]}
        assert gates["catalogue_integrity"]["pass"]
        assert gates["resolution_reconciliation"]["pass"]
        assert gates["coverage_truth"]["pass"]
        assert gates["live_evidence_lineage"]["pass"]
        assert result["state"] == "CONDITIONAL"
        assert result["source_run_id"] == scope["run_id"]
        assert scope["partial_domain"] in [gap["name"] for gap in result["evidence"]["gaps"]]
        results.append(result)

for index, result in enumerate(results):
    other_scope = scopes[1 - index]
    gap_names = {gap["name"] for gap in result["evidence"]["gaps"]}
    assert other_scope["partial_domain"] not in gap_names
    assert other_scope["run_id"] not in result["source_run_id"]

assert len(persisted) == len(scopes)
print("CLOUDOPT AZURE LIVE DYNAMIC PIPELINE RC3 SYNTHETIC INTEGRITY PASS")
'@
    & $Python -c $Code
    if ($LASTEXITCODE -ne 0) { throw 'Dynamic integrity synthetic contract failed.' }
}
finally {
    Pop-Location
}

Write-Host 'CLOUDOPT AZURE LIVE DYNAMIC PIPELINE RC3 VALIDATION PASS' -ForegroundColor Green
