$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Python = Join-Path $Backend '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) { throw 'The repository Python environment is unavailable.' }

Push-Location $Backend
try {
    & $Python -m py_compile .\app\azure_reporting\router.py
    if ($LASTEXITCODE -ne 0) { throw 'Live reporting compile check failed.' }

    $Code = @'
import json
import importlib
import sys
import uuid
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

root = Path.cwd().parent
sys.path.insert(0, str(root / "scripts"))
from cloudopt_test_isolation import install_test_isolation
install_test_isolation(root)

from fastapi import HTTPException
reporting = importlib.import_module("app.azure_reporting.router")

live_prefix = "AZ" + "LIVE" + "-"
assessment_prefix = "AZ" + "RUN" + "-"
scopes = [
    {
        "customer_id": uuid.uuid4().hex,
        "tenant_id": uuid.uuid4().hex,
        "subscription_id": uuid.uuid4().hex,
        "evidence_run_id": live_prefix + uuid.uuid4().hex,
        "assessment_run_id": assessment_prefix + uuid.uuid4().hex,
    }
    for _ in range(2)
]
all_inputs = []

with TemporaryDirectory() as output_directory:
    for index, scope in enumerate(scopes):
        assessment_fixture = [
            {"control_id": uuid.uuid4().hex, "state": "PASS"},
            {"control_id": uuid.uuid4().hex, "state": "PARTIAL"},
        ]
        intelligence_fixture = [
            {"item_type": "CONFIRMED_FINDING", "item_id": uuid.uuid4().hex},
            {"item_type": "VERIFICATION_REQUIRED", "item_id": uuid.uuid4().hex},
        ]
        run = {
            "run_id": scope["assessment_run_id"],
            "state": "CONDITIONAL",
            "reconciled": True,
            "scope": {
                "evidence_run_id": scope["evidence_run_id"],
                "tenant_id": scope["tenant_id"],
                "subscription_ids": [scope["subscription_id"]],
            },
            "assessment": {"applicable": len(assessment_fixture)},
            "customer_intelligence": {"items": len(intelligence_fixture)},
        }
        resolution = {
            "coverage": {"applicable": len(assessment_fixture)},
            "results": assessment_fixture,
        }
        intelligence = {
            "summary": {"items": len(intelligence_fixture)},
            "items": intelligence_fixture,
        }
        canonical = {
            "run_id": scope["evidence_run_id"],
            "customer_id": scope["customer_id"],
            "tenant_id": scope["tenant_id"],
            "subscriptions": [{"subscription_id": scope["subscription_id"]}],
            "domains": [{"name": "synthetic-" + uuid.uuid4().hex, "state": "COLLECTED"}],
        }
        integrity = {"frameworks": {"dynamic": True}}
        documents = {
            reporting.RUN: run,
            reporting.RES: resolution,
            reporting.INTEL: intelligence,
            reporting.CANON: canonical,
            reporting.INTEGRITY: integrity,
        }
        with (
            patch.object(reporting, "read", side_effect=lambda path: documents[path]),
            patch.object(reporting, "OUT", Path(output_directory)),
        ):
            run_result, resolution_result, intelligence_result, canonical_result, integrity_result = reporting.inputs()
            report_status = reporting.status()
            assert run_result["scope"]["evidence_run_id"] == canonical_result["run_id"]
            assert run_result["assessment"]["applicable"] == resolution_result["coverage"]["applicable"]
            assert run_result["customer_intelligence"]["items"] == intelligence_result["summary"]["items"]
            assert report_status["assessment_run_id"] == run_result["run_id"]
            assert report_status["evidence_run_id"] == canonical_result["run_id"]
            assert report_status["ready_count"] == sum(report["ready"] for report in report_status["reports"])
            assert report_status["assessment_readiness"] == run_result["state"]
            all_inputs.append((run_result, resolution_result, intelligence_result, canonical_result, integrity_result))

        other_scope = scopes[1 - index]
        serialized = json.dumps(all_inputs[-1])
        assert other_scope["customer_id"] not in serialized
        assert other_scope["tenant_id"] not in serialized
        assert other_scope["subscription_id"] not in serialized
        assert other_scope["evidence_run_id"] not in serialized

    scope = scopes[0]
    run_result, resolution_result, intelligence_result, canonical_result, integrity_result = all_inputs[0]
    mismatched_documents = {
        reporting.RUN: run_result,
        reporting.RES: resolution_result,
        reporting.INTEL: intelligence_result,
        reporting.CANON: {**canonical_result, "run_id": scopes[1]["evidence_run_id"]},
        reporting.INTEGRITY: integrity_result,
    }
    with patch.object(reporting, "read", side_effect=lambda path: mismatched_documents[path]):
        try:
            reporting.inputs()
        except HTTPException as error:
            assert error.status_code == 409
        else:
            raise AssertionError("Cross-scope report lineage was accepted.")

assert scopes[0]["assessment_run_id"] != scopes[1]["assessment_run_id"]
print("CLOUDOPT AZURE LIVE REPORTS RC2 SYNTHETIC CONTRACT PASS")
'@
    & $Python -c $Code
    if ($LASTEXITCODE -ne 0) { throw 'Live reporting synthetic contract failed.' }
}
finally {
    Pop-Location
}

Write-Host 'CLOUDOPT AZURE LIVE REPORTS RC2 VALIDATION PASS' -ForegroundColor Green
