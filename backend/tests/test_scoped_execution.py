from __future__ import annotations

import importlib
import json
import shutil
import subprocess
import sys
import time
import uuid
from io import StringIO
from pathlib import Path

from fastapi import HTTPException
import pytest


def _scope():
    return {
        "customer": f"fixture-customer-{uuid.uuid4().hex}",
        "provider": "azure",
        "tenant": str(uuid.uuid4()),
        "subscription": str(uuid.uuid4()),
    }


@pytest.fixture
def short_execution_root(tmp_path):
    root = tmp_path.parents[2] / f"r-{uuid.uuid4().hex[:8]}"
    root.mkdir()
    yield root
    shutil.rmtree(root)


def test_authorized_execution_route_runs_the_scoped_worker_with_synthetic_services(
    short_execution_root, monkeypatch
):
    orchestration = importlib.import_module("app.cloudopt_execution.assessment_orchestration")
    worker = importlib.import_module("app.cloudopt_execution.azure_worker")
    azure = importlib.import_module("app.cloudopt_connections.azure")
    token_store = importlib.import_module("app.cloudopt_connections.token_store")
    collector = importlib.import_module("app.azure_provider.live_collector")
    pipeline = importlib.import_module("app.azure_provider.live_dynamic_pipeline")
    finops = importlib.import_module("app.cloudopt_execution.optimization_migration")

    principal = type(
        "SyntheticPrincipal",
        (),
        {"tenant_id": str(uuid.uuid4()), "object_id": str(uuid.uuid4())},
    )()
    scope = _scope()
    scope["customer"] = f"c-{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(orchestration, "validate_bearer", lambda *_args, **_kwargs: principal)
    monkeypatch.setattr(orchestration, "authorize_run_creation", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(orchestration, "authorize_run_access", lambda *_args, **_kwargs: True)
    monkeypatch.setenv("CLOUDOPT_ROOT", str(short_execution_root))

    created = orchestration.create_scoped_run(
        orchestration.RunCreateRequest(
            **scope,
            workloads=["assessment", "finops"],
        ),
        authorization="Bearer synthetic",
    )
    run_id = created["run_id"]
    run_directory = (
        short_execution_root
        / "backend"
        / "data"
        / "cloudopt_customers"
        / scope["customer"]
        / scope["provider"]
        / scope["tenant"]
        / scope["subscription"]
        / run_id
    )
    manifest_path = run_directory / "manifest.json"
    data_root = run_directory / "engine-data"

    session_id = azure.principal_session(principal.tenant_id, principal.object_id)
    monkeypatch.setattr(azure, "principal_session", lambda *_args: session_id)
    monkeypatch.setattr(
        azure,
        "connection_status",
        lambda *_args: {
            "connected": True,
            "subscriptions": [
                {
                    "tenant_id": scope["tenant"],
                    "subscription_id": scope["subscription"],
                }
            ],
        },
    )
    synthetic_token = "fixture-token-value"
    monkeypatch.setattr(
        azure,
        "_token",
        lambda *_args, **_kwargs: {
            "access_token": synthetic_token,
            "expires_at": int(time.time()) + 3600,
            "tenant_id": scope["tenant"],
        },
    )

    saved_sessions = []
    deleted_sessions = []
    monkeypatch.setattr(
        token_store.store,
        "save",
        lambda session, value: saved_sessions.append((session, value)),
    )
    monkeypatch.setattr(
        token_store.store,
        "delete",
        lambda session: deleted_sessions.append(session),
    )

    resource_id = (
        f"/subscriptions/{scope['subscription']}/resourceGroups/fixture/"
        "providers/test/type/resource"
    )
    collection = {
        "state": "COLLECTED",
        "tenant_id": scope["tenant"],
        "subscriptions": [{"subscription_id": scope["subscription"]}],
        "collection": {"complete": True},
        "inventory": {
            "resources": [
                {
                    "id": resource_id,
                    "type": "test/type",
                    "location": "synthetic-region",
                }
            ]
        },
    }
    monkeypatch.setattr(
        collector,
        "collect_live",
        lambda subscriptions, promote, session_id: collection
        if subscriptions == [scope["subscription"]]
        and promote
        and session_id == azure.principal_session(principal.tenant_id, principal.object_id)
        else (_ for _ in ()).throw(AssertionError("Unexpected collector scope")),
    )
    pipeline_calls = []

    def run_pipeline(*, persist, execution_scope):
        pipeline_calls.append((persist, execution_scope))
        return {
            "source_run_id": f"fixture-evidence-{uuid.uuid4().hex}",
            "assessment_run": {"run_id": run_id, "state": "CONDITIONAL"},
            "integrity": {"state": "CONDITIONAL"},
            "reconciled": False,
        }

    monkeypatch.setattr(pipeline, "run_live_dynamic_pipeline", run_pipeline)

    def run_finops(root, manifest):
        assert Path(manifest) == manifest_path
        result = {
            "run_id": run_id,
            "tenant_id": scope["tenant"],
            "subscription_id": scope["subscription"],
            "state": "PARTIAL",
            "executed_count": 0,
            "financial_status": "NOT_VERIFIED",
            "savings_total": None,
            "engines": [],
        }
        (run_directory / "optimization_migration_result.json").write_text(
            json.dumps(result), encoding="utf-8"
        )
        return result

    monkeypatch.setattr(finops, "execute", run_finops)

    def synthetic_subprocess(_command, *, input, env, cwd, **_kwargs):
        assert Path(cwd) == Path(__file__).resolve().parents[2] / "backend"
        with monkeypatch.context() as context:
            context.setattr(sys, "argv", ["azure_worker", str(run_directory)])
            context.setattr(sys, "stdin", StringIO(input))
            context.setenv("CLOUDOPT_DATA_ROOT", str(data_root))
            context.delenv("AZURE_ACCESS_TOKEN", raising=False)
            worker.run_worker()
        return subprocess.CompletedProcess(args=["synthetic-worker"], returncode=0)

    monkeypatch.setattr(orchestration.subprocess, "run", synthetic_subprocess)

    result = orchestration.execute_scoped_run(
        *tuple(scope.values()),
        run_id,
        authorization="Bearer synthetic",
    )

    assert result["state"] == "EXECUTED"
    assert result["evidence_state"] == "COLLECTED"
    assert result["assessment_state"] == "CONDITIONAL"
    assert result["finops_state"] == "PARTIAL"
    assert result["financial_state"] == "NOT_VERIFIED"
    assert pipeline_calls == [
        (
            False,
            {
                "customer": scope["customer"],
                "tenant": scope["tenant"],
                "subscription": scope["subscription"],
                "run_id": run_id,
            },
        )
    ]
    assert [session for session, _ in saved_sessions] == [session_id]
    assert deleted_sessions == [session_id]

    inventory = json.loads((run_directory / "scoped_engine_result.json").read_text())
    output = json.loads((run_directory / "azure_live_result.json").read_text())
    persisted_manifest = json.loads(manifest_path.read_text())
    assert inventory["resource_count"] == len(collection["inventory"]["resources"])
    assert inventory["resources"][0]["id"] == resource_id
    assert output["run_id"] == run_id
    assert output["subscription_id"] == scope["subscription"]
    assert "access_token" not in output
    assert persisted_manifest["state"] == "EXECUTED"
    assert persisted_manifest["assessment_mutated"] is False
    assert data_root.is_relative_to(run_directory)


def test_worker_rejects_collected_evidence_outside_authorized_tenant(
    tmp_path, monkeypatch
):
    worker = importlib.import_module("app.cloudopt_execution.azure_worker")
    azure = importlib.import_module("app.cloudopt_connections.azure")
    token_store = importlib.import_module("app.cloudopt_connections.token_store")
    collector = importlib.import_module("app.azure_provider.live_collector")
    pipeline = importlib.import_module("app.azure_provider.live_dynamic_pipeline")
    finops = importlib.import_module("app.cloudopt_execution.optimization_migration")

    scope = _scope()
    run_directory = tmp_path / "authorized-run"
    data_root = run_directory / "engine-data"
    data_root.mkdir(parents=True)
    wrong_tenant = str(uuid.uuid4())
    monkeypatch.setenv("CLOUDOPT_DATA_ROOT", str(data_root))
    session_id = azure.principal_session(str(uuid.uuid4()), str(uuid.uuid4()))
    monkeypatch.setattr(token_store.store, "save", lambda *_args: None)
    deleted = []
    monkeypatch.setattr(token_store.store, "delete", lambda session: deleted.append(session))
    monkeypatch.setattr(
        collector,
        "collect_live",
        lambda *_args, **_kwargs: {
            "state": "COLLECTED",
            "tenant_id": wrong_tenant,
            "subscriptions": [{"subscription_id": scope["subscription"]}],
            "collection": {"complete": True},
            "inventory": {"resources": []},
        },
    )
    monkeypatch.setattr(
        pipeline,
        "run_live_dynamic_pipeline",
        lambda **_kwargs: (_ for _ in ()).throw(
            AssertionError("Assessment ran after scope mismatch.")
        ),
    )
    monkeypatch.setattr(
        finops,
        "execute",
        lambda *_args: (_ for _ in ()).throw(
            AssertionError("FinOps ran after scope mismatch.")
        ),
    )
    synthetic_token = "fixture-token-value"
    request = {
        "scope": {
            **scope,
            "run_id": f"fixture-run-{uuid.uuid4().hex}",
        },
        "session_id": session_id,
        "access_token": synthetic_token,
        "expires_at": int(time.time()) + 3600,
        "azure_tenant_id": scope["tenant"],
    }
    monkeypatch.setattr(sys, "argv", ["azure_worker", str(run_directory)])
    monkeypatch.setattr(sys, "stdin", StringIO(json.dumps(request)))

    try:
        worker.run_worker()
    except PermissionError:
        pass
    else:
        raise AssertionError("Out-of-scope tenant evidence was accepted.")

    assert deleted == [session_id]
    assert not (run_directory / "scoped_engine_result.json").exists()
    assert not (run_directory / "azure_live_result.json").exists()
