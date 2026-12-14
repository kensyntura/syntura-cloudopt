import json
import subprocess
import time
import uuid
import asyncio
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.cloudopt_execution.authz import (
    AuthorizationError,
    Principal,
    authorize_run_access,
    authorize_run_creation,
)
from app.cloudopt_execution.environment_discovery import authorized_environments
from app.cloudopt_execution.execution_foundation import create
from app.cloudopt_connections.azure import principal_session
from app.cloudopt_execution.paths import data_root
from app.cloudopt_connections import router as connection_router
from app.cloudopt_execution.azure_worker import _validate_request
from app.cloudopt_execution.scoped_financial import execute as import_scoped_financial
from app.cloudopt_execution.financial_analytics import analytics as analyze_scoped_financial
from app.cloudopt_execution import assessment_orchestration
from app.cloudopt_execution.product_view import product_view
from app.cloudopt_execution.assessment_reporting import build as build_scoped_reporting
from app.cloudopt_execution import activation


def new_scope():
    return {
        "customer": f"customer-{uuid.uuid4().hex}",
        "provider": "azure",
        "resource_tenant": str(uuid.uuid4()),
        "subscription": str(uuid.uuid4()),
    }


def write_grants(path, principal, scope, permissions, run_id=None):
    grant = {
        "identity_tenant": principal.tenant_id,
        "object_id": principal.object_id,
        **scope,
        "permissions": permissions,
    }
    if run_id is not None:
        grant["run_id"] = run_id
    path.write_text(
        json.dumps({"schema": "cloudopt.authz.v1", "grants": [grant]}),
        encoding="utf-8",
    )
    return path


def make_principal(permissions=("CloudOpt.Read", "CloudOpt.Execute")):
    return Principal(
        tenant_id=str(uuid.uuid4()),
        object_id=str(uuid.uuid4()),
        audience="synthetic-cloudopt-api",
        permissions=permissions,
    )


def test_authorization_gate_rejects_legacy_routes_and_requires_scoped_paths(monkeypatch):
    principal = make_principal()
    monkeypatch.setenv("CLOUDOPT_IDENTITY_TENANT", principal.tenant_id)
    monkeypatch.setenv("CLOUDOPT_API_AUDIENCE", principal.audience)

    def validate_synthetic_bearer(header, *_):
        if header != "Bearer synthetic-token":
            raise activation.AuthenticationError()
        return principal

    monkeypatch.setattr(activation, "validate_bearer", validate_synthetic_bearer)
    reached_application = []

    async def downstream(scope, receive, send):
        reached_application.append(scope["path"])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def request(path, method="GET"):
        messages = []
        scope = {
            "type": "http",
            "method": method,
            "path": path,
            "headers": [(b"authorization", b"Bearer synthetic-token")],
        }
        async def send(message):
            messages.append(message)

        await activation.CloudOptAuthorizationGate(downstream)(
            scope,
            lambda: None,
            send,
        )
        return messages[0]["status"]

    assert asyncio.run(request("/api/v1/snapshot")) == 403
    assert asyncio.run(request("/api/v1/scoped/environments")) == 200
    assert asyncio.run(
        request(
            "/api/v1/scoped/runs/scope/azure/tenant/subscription/run/execute",
            "POST",
        )
    ) == 200
    assert asyncio.run(
        request(
            "/api/v1/scoped/runs/scope/azure/tenant/subscription/run/execute",
            "GET",
        )
    ) == 403
    assert reached_application == [
        "/api/v1/scoped/environments",
        "/api/v1/scoped/runs/scope/azure/tenant/subscription/run/execute",
    ]


def test_scope_execute_grant_creates_and_binds_dynamic_run(tmp_path):
    principal = make_principal()
    scope = new_scope()
    grants = write_grants(
        tmp_path / "grants.json",
        principal,
        scope,
        ["CloudOpt.Read", "CloudOpt.Execute"],
    )

    assert authorize_run_creation(
        principal,
        grants,
        scope["customer"],
        scope["provider"],
        scope["resource_tenant"],
        scope["subscription"],
    )

    manifest_path, manifest = create(
        tmp_path,
        scope["customer"],
        scope["provider"],
        scope["resource_tenant"],
        scope["subscription"],
        ["assessment", "finops"],
        created_by=principal,
    )

    assert manifest["state"] == "CREATED_NOT_EXECUTED"
    assert manifest["run_id"] == manifest_path.parent.name
    assert manifest["authorization"]["created_by"] == {
        "identity_tenant": principal.tenant_id,
        "object_id": principal.object_id,
    }
    assert authorize_run_access(
        principal,
        grants,
        tmp_path,
        scope["customer"],
        scope["provider"],
        scope["resource_tenant"],
        scope["subscription"],
        manifest["run_id"],
    )
    assert authorize_run_access(
        principal,
        grants,
        tmp_path,
        scope["customer"],
        scope["provider"],
        scope["resource_tenant"],
        scope["subscription"],
        manifest["run_id"],
        "CloudOpt.Execute",
    )


def test_scope_listing_exposes_only_authorized_run_creation_scopes(tmp_path):
    principal = make_principal(("CloudOpt.Read",))
    other = make_principal(("CloudOpt.Read", "CloudOpt.Execute"))
    scope = new_scope()
    grants = write_grants(
        tmp_path / "grants.json",
        principal,
        scope,
        ["CloudOpt.Read", "CloudOpt.Execute"],
    )
    _, owned_run = create(
        tmp_path,
        scope["customer"],
        scope["provider"],
        scope["resource_tenant"],
        scope["subscription"],
        ["assessment"],
        created_by=principal,
    )
    _, other_run = create(
        tmp_path,
        scope["customer"],
        scope["provider"],
        scope["resource_tenant"],
        scope["subscription"],
        ["assessment"],
        created_by=other,
    )

    result = authorized_environments(
        "synthetic-token",
        principal.tenant_id,
        principal.audience,
        grants,
        tmp_path,
        validator=lambda *_: principal,
    )

    assert result[0]["customer"] == scope["customer"]
    assert result[0]["run_id"] == ""
    assert result[0]["can_create_run"] is True
    assert result[0]["state"] == "AUTHORIZED_SCOPE"
    run_ids = {item["run_id"] for item in result}
    assert owned_run["run_id"] in run_ids
    assert other_run["run_id"] not in run_ids


def test_exact_run_grant_cannot_create_another_run(tmp_path):
    principal = make_principal()
    scope = new_scope()
    grants = write_grants(
        tmp_path / "grants.json",
        principal,
        scope,
        ["CloudOpt.Read", "CloudOpt.Execute"],
        run_id=uuid.uuid4().hex,
    )

    with pytest.raises(AuthorizationError):
        authorize_run_creation(
            principal,
            grants,
            scope["customer"],
            scope["provider"],
            scope["resource_tenant"],
            scope["subscription"],
        )


def test_created_run_is_not_readable_by_a_different_principal(tmp_path):
    principal = make_principal()
    other = make_principal()
    scope = new_scope()
    grants = write_grants(
        tmp_path / "grants.json",
        principal,
        scope,
        ["CloudOpt.Read", "CloudOpt.Execute"],
    )
    _, manifest = create(
        tmp_path,
        scope["customer"],
        scope["provider"],
        scope["resource_tenant"],
        scope["subscription"],
        ["assessment"],
        created_by=principal,
    )

    with pytest.raises(AuthorizationError):
        authorize_run_access(
            other,
            grants,
            tmp_path,
            scope["customer"],
            scope["provider"],
            scope["resource_tenant"],
            scope["subscription"],
            manifest["run_id"],
        )


def test_azure_connection_sessions_are_stable_and_principal_scoped():
    tenant_id = str(uuid.uuid4())
    first_object_id = str(uuid.uuid4())
    second_object_id = str(uuid.uuid4())

    first_session = principal_session(tenant_id, first_object_id)

    assert first_session == principal_session(tenant_id, first_object_id)
    assert first_session != principal_session(tenant_id, second_object_id)


def test_scoped_connection_status_returns_only_the_authorized_subscription(monkeypatch):
    tenant_id = str(uuid.uuid4())
    subscription_id = str(uuid.uuid4())
    other_subscription_id = str(uuid.uuid4())
    customer = f"customer-{uuid.uuid4().hex}"
    principal = make_principal()
    monkeypatch.setattr(
        connection_router,
        "_scoped_principal",
        lambda *_: principal,
    )
    monkeypatch.setattr(
        connection_router,
        "connection_status",
        lambda *_: {
            "connected": True,
            "state": "CONNECTED",
            "subscriptions": [
                {
                    "subscription_id": subscription_id,
                    "tenant_id": tenant_id,
                    "display_name": "synthetic authorized scope",
                    "state": "Enabled",
                },
                {
                    "subscription_id": other_subscription_id,
                    "tenant_id": tenant_id,
                    "display_name": "synthetic unrelated scope",
                    "state": "Enabled",
                },
            ],
        },
    )

    result = connection_router.scoped_connection_status(
        customer,
        tenant_id,
        subscription_id,
    )

    assert result["connected"] is True
    assert result["subscription"] == {
        "subscription_id": subscription_id,
        "state": "Enabled",
    }


def test_engine_data_root_uses_isolated_absolute_override(tmp_path, monkeypatch):
    isolated_root = tmp_path / "synthetic-engine-data"
    monkeypatch.setenv("CLOUDOPT_DATA_ROOT", str(isolated_root))

    assert data_root() == isolated_root.resolve()


def test_engine_data_root_rejects_relative_override(monkeypatch):
    monkeypatch.setenv("CLOUDOPT_DATA_ROOT", "relative-engine-data")

    with pytest.raises(RuntimeError, match="absolute path"):
        data_root()


def test_azure_worker_requires_engine_data_under_the_run_workspace(tmp_path):
    scope = new_scope()
    scope["run_id"] = f"run-{uuid.uuid4().hex}"
    run_directory = tmp_path / "run-workspace"
    run_directory.mkdir()
    outside_data = tmp_path / "unrelated-data"
    outside_data.mkdir()
    request = {
        "scope": {
            "customer": scope["customer"],
            "provider": scope["provider"],
            "tenant": scope["resource_tenant"],
            "subscription": scope["subscription"],
            "run_id": scope["run_id"],
        },
        "access_token": "placeholder",
        "session_id": f"azure-principal-{uuid.uuid4().hex}{uuid.uuid4().hex}",
        "expires_at": int(time.time()) + 600,
        "azure_tenant_id": str(uuid.uuid4()),
    }

    with pytest.raises(ValueError, match="outside the run workspace"):
        _validate_request(request, run_directory, outside_data)


def test_scoped_execution_orchestration_stays_within_run_and_hides_token(
    tmp_path, monkeypatch
):
    principal = make_principal()
    scope = new_scope()
    grants = write_grants(
        tmp_path / "grants.json",
        principal,
        scope,
        ["CloudOpt.Read", "CloudOpt.Execute"],
    )
    _, manifest = create(
        tmp_path,
        scope["customer"],
        scope["provider"],
        scope["resource_tenant"],
        scope["subscription"],
        ["assessment", "finops"],
        created_by=principal,
    )
    monkeypatch.setenv("CLOUDOPT_ROOT", str(tmp_path))
    monkeypatch.setenv("CLOUDOPT_AUTHZ_GRANTS", str(grants))
    monkeypatch.setenv("CLOUDOPT_IDENTITY_TENANT", principal.tenant_id)
    monkeypatch.setenv("CLOUDOPT_API_AUDIENCE", principal.audience)
    monkeypatch.setattr(assessment_orchestration, "validate_bearer", lambda *_: principal)
    monkeypatch.setattr(
        "app.cloudopt_connections.azure.connection_status",
        lambda *_: {
            "connected": True,
            "subscriptions": [
                {
                    "subscription_id": scope["subscription"],
                    "tenant_id": scope["resource_tenant"],
                }
            ],
        },
    )
    monkeypatch.setattr(
        "app.cloudopt_connections.azure._token",
        lambda *_args, **_kwargs: {
            "access_token": "placeholder",
            "expires_at": int(time.time()) + 3600,
            "tenant_id": scope["resource_tenant"],
        },
    )

    def fake_worker(command, **kwargs):
        run_directory = Path(command[-1])
        request = json.loads(kwargs["input"])
        assert request["scope"]["run_id"] == manifest["run_id"]
        assert kwargs["stdout"] == subprocess.DEVNULL
        assert kwargs["stderr"] == subprocess.DEVNULL
        assert Path(kwargs["env"]["CLOUDOPT_DATA_ROOT"]).is_relative_to(run_directory)
        (run_directory / "azure_live_result.json").write_text(
            json.dumps(
                {
                    "run_id": manifest["run_id"],
                    "tenant_id": scope["resource_tenant"],
                    "subscription_id": scope["subscription"],
                    "collection_state": "COLLECTED",
                    "assessment_state": "CONDITIONAL",
                    "integrity_state": "CONDITIONAL",
                    "finops_state": "PARTIAL",
                }
            ),
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(assessment_orchestration.subprocess, "run", fake_worker)

    result = assessment_orchestration.execute_scoped_run(
        scope["customer"],
        scope["provider"],
        scope["resource_tenant"],
        scope["subscription"],
        manifest["run_id"],
    )

    assert result["state"] == "EXECUTED"
    assert result["evidence_state"] == "COLLECTED"
    assert result["finops_state"] == "PARTIAL"
    assert result["financial_state"] == "NOT_VERIFIED"
    persisted = json.loads((tmp_path / "backend" / "data" / "cloudopt_customers" / scope["customer"] / scope["provider"] / scope["resource_tenant"] / scope["subscription"] / manifest["run_id"] / "manifest.json").read_text(encoding="utf-8"))
    assert persisted["state"] == "EXECUTED"
    assert not (tmp_path / "backend" / "data" / "cloudopt_customers" / scope["customer"] / scope["provider"] / scope["resource_tenant"] / scope["subscription"] / manifest["run_id"] / ".execution.lock").exists()


def test_scoped_financial_import_and_analytics_use_synthetic_run_data(tmp_path):
    principal = make_principal()
    scope = new_scope()
    manifest_path, manifest = create(
        tmp_path,
        scope["customer"],
        scope["provider"],
        scope["resource_tenant"],
        scope["subscription"],
        ["finops"],
        created_by=principal,
    )
    monthly_costs = [Decimal("12.50"), Decimal("7.50")]
    source = tmp_path / "synthetic-monthly-costs.csv"
    source.write_text(
        "UsageDate,Cost,Currency\n"
        f"2025-01-01,{monthly_costs[0]},USD\n"
        f"2025-02-01,{monthly_costs[1]},USD\n",
        encoding="utf-8",
    )

    imported = import_scoped_financial(tmp_path, manifest_path, source)
    result = analyze_scoped_financial(tmp_path, manifest_path)

    assert imported["state"] == "MONTHLY_COST_HISTORY_IMPORTED_UNRECONCILED"
    assert result["month_count"] == len(monthly_costs)
    assert Decimal(result["historical_total"]) == sum(monthly_costs)
    assert result["invoice_reconciliation"] == "NOT_VERIFIED"
    assert result["resource_level_savings"] is None
    assert result["financial_promotion"] == "BLOCKED"
    assert manifest["run_id"] == result["run_id"]


def test_scoped_product_view_projects_only_matching_run_artifacts(tmp_path):
    principal = make_principal()
    scope = new_scope()
    grants = write_grants(
        tmp_path / "grants.json",
        principal,
        scope,
        ["CloudOpt.Read", "CloudOpt.Execute"],
    )
    manifest_path, manifest = create(
        tmp_path,
        scope["customer"],
        scope["provider"],
        scope["resource_tenant"],
        scope["subscription"],
        ["assessment", "finops"],
        created_by=principal,
    )
    run_directory = manifest_path.parent
    source_run_id = f"AZLIVE-{uuid.uuid4().hex}"
    resource_id = (
        f"/subscriptions/{scope['subscription']}/resourceGroups/"
        f"{uuid.uuid4().hex}/providers/Microsoft.Compute/virtualMachines/"
        f"{uuid.uuid4().hex}"
    )
    resources = [{"id": resource_id, "type": "microsoft.compute/virtualmachines"}]
    resolution_results = [
        {"control_id": "synthetic-control", "state": "PARTIAL"}
    ]
    (run_directory / "azure_live_result.json").write_text(
        json.dumps(
            {
                "run_id": manifest["run_id"],
                "tenant_id": scope["resource_tenant"],
                "subscription_id": scope["subscription"],
                "source_run_id": source_run_id,
                "collection_state": "COLLECTED",
                "assessment_state": "CONDITIONAL",
                "integrity_state": "CONDITIONAL",
            }
        ),
        encoding="utf-8",
    )
    (run_directory / "azure_live_manifest.json").write_text(
        json.dumps(
            {
                "run_id": manifest["run_id"],
                "scope": {
                    "tenant_id": scope["resource_tenant"],
                    "subscription_ids": [scope["subscription"]],
                },
            }
        ),
        encoding="utf-8",
    )
    (run_directory / "scoped_engine_result.json").write_text(
        json.dumps(
            {
                "run_id": manifest["run_id"],
                "tenant_id": scope["resource_tenant"],
                "subscription_id": scope["subscription"],
                "resource_count": len(resources),
                "resources": resources,
            }
        ),
        encoding="utf-8",
    )
    engine_data = run_directory / "engine-data"
    canonical_path = engine_data / "azure_canonical_evidence" / "latest.json"
    canonical_path.parent.mkdir(parents=True)
    canonical_path.write_text(
        json.dumps(
            {
                "run_id": source_run_id,
                "tenant_id": scope["resource_tenant"],
                "subscriptions": [{"subscription_id": scope["subscription"]}],
                "inventory": {"resources": resources, "resource_groups": []},
                "domains": [
                    {"name": "resources", "state": "COLLECTED", "records": len(resources)}
                ],
            }
        ),
        encoding="utf-8",
    )
    resolution_path = engine_data / "azure_product_resolution" / "latest.json"
    resolution_path.parent.mkdir(parents=True)
    resolution_path.write_text(
        json.dumps(
            {
                "source_run_id": source_run_id,
                "coverage": {
                    "catalogue": len(resolution_results),
                    "applicable": len(resolution_results),
                },
                "results": resolution_results,
            }
        ),
        encoding="utf-8",
    )
    integrity_path = engine_data / "cloudopt_integrity_gate" / "latest.json"
    integrity_path.parent.mkdir(parents=True)
    integrity_path.write_text(
        json.dumps({"source_run_id": source_run_id, "state": "CONDITIONAL"}),
        encoding="utf-8",
    )
    intelligence_path = engine_data / "cloudopt_customer_intelligence" / "latest.json"
    intelligence_path.parent.mkdir(parents=True)
    intelligence_path.write_text(
        json.dumps(
            {
                "integrity_gate": "CONDITIONAL",
                "catalogue": len(resolution_results),
                "summary": {"confirmed_findings": 0},
                "items": [],
            }
        ),
        encoding="utf-8",
    )

    view = product_view(
        principal,
        grants,
        tmp_path,
        scope["customer"],
        scope["provider"],
        scope["resource_tenant"],
        scope["subscription"],
        manifest["run_id"],
    )

    assert view["inventory"]["resource_count"] == len(resources)
    assert view["assessment"]["coverage"]["catalogue"] == len(resolution_results)
    assert view["evidence"]["status"] == "COLLECTED"
    assert view["financial"]["billing_reconciled"] is False
    assert view["financial"]["savings"] is None

    report = build_scoped_reporting(tmp_path, manifest_path)
    assert report["customer_report_readiness"] == "PARTIAL_BACKEND_HANDOFF_ONLY"
    assert report["gui_connected"] is False
    assert (run_directory / "product_reporting_preview.html").is_file()
