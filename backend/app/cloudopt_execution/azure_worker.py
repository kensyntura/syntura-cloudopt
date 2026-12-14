"""Isolated subprocess entry point for one authorized Azure assessment run."""

from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any


_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_GUID = re.compile(r"^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")
_SESSION = re.compile(r"^azure-principal-[0-9a-f]{64}$")


def _write_json(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_name(f".{uuid.uuid4().hex}")
    try:
        with temporary.open("x", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, ensure_ascii=False, default=str)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _validate_request(request: Any, run_directory: Path, data_root: Path) -> dict[str, Any]:
    if not isinstance(request, dict):
        raise ValueError("Invalid worker request")
    scope = request.get("scope")
    if not isinstance(scope, dict):
        raise ValueError("Invalid execution scope")
    if scope.get("provider") != "azure":
        raise ValueError("Unsupported execution provider")
    for key in ("customer", "run_id"):
        if not isinstance(scope.get(key), str) or not _SEGMENT.fullmatch(scope[key]):
            raise ValueError("Invalid execution scope")
    for key in ("tenant", "subscription"):
        if not isinstance(scope.get(key), str) or not _GUID.fullmatch(scope[key]):
            raise ValueError("Invalid execution scope")
    delegated_token = request.get("access_token")
    if not isinstance(delegated_token, str) or not delegated_token:
        raise ValueError("Azure delegated token unavailable")
    session_id = request.get("session_id")
    if not isinstance(session_id, str) or not _SESSION.fullmatch(session_id):
        raise ValueError("Azure principal session unavailable")
    expires_at = request.get("expires_at")
    if not isinstance(expires_at, int) or expires_at <= int(time.time()) + 60:
        raise ValueError("Azure delegated token expiry unavailable")
    tenant_id = request.get("azure_tenant_id")
    if not isinstance(tenant_id, str) or not _GUID.fullmatch(tenant_id):
        raise ValueError("Azure connection tenant unavailable")
    if not data_root.is_relative_to(run_directory) or data_root == run_directory:
        raise ValueError("Engine data root is outside the run workspace")
    if any(path.is_symlink() for path in (run_directory, *run_directory.parents, data_root)):
        raise ValueError("Symlinked run workspace forbidden")
    return {
        "scope": scope,
        "session_id": session_id,
        "access_token": delegated_token,
        "expires_at": expires_at,
        "azure_tenant_id": tenant_id,
    }


def run_worker() -> None:
    raw_run_directory = Path(sys.argv[1])
    if not raw_run_directory.is_absolute() or any(
        path.is_symlink() for path in (raw_run_directory, *raw_run_directory.parents)
    ):
        raise ValueError("Invalid run workspace")
    run_directory = raw_run_directory.resolve()
    configured_data_root = os.environ.get("CLOUDOPT_DATA_ROOT", "")
    if not configured_data_root or not Path(configured_data_root).is_absolute():
        raise ValueError("Isolated engine data root required")
    raw_data_root = Path(configured_data_root)
    if any(path.is_symlink() for path in (raw_data_root, *raw_data_root.parents)):
        raise ValueError("Symlinked engine data root forbidden")
    data_root = raw_data_root.resolve()
    request = _validate_request(json.load(sys.stdin), run_directory, data_root)

    from app.cloudopt_connections.token_store import store
    from app.azure_provider.live_collector import collect_live
    from app.azure_provider.live_dynamic_pipeline import run_live_dynamic_pipeline
    from app.cloudopt_execution.optimization_migration import execute as execute_finops

    store.save(
        request["session_id"],
        {
            "access_token": request["access_token"],
            "expires_at": request["expires_at"],
            "tenant_id": request["azure_tenant_id"],
        },
    )
    try:
        scope = request["scope"]
        collection = collect_live(
            [scope["subscription"]],
            promote=True,
            session_id=request["session_id"],
        )
        subscriptions = {
            str(item.get("subscription_id")).lower()
            for item in collection.get("subscriptions") or []
            if item.get("subscription_id")
        }
        if (
            str(collection.get("tenant_id") or "").lower() != scope["tenant"].lower()
            or subscriptions != {scope["subscription"].lower()}
        ):
            raise PermissionError("Collected evidence does not match the authorized scope")

        assessment: dict[str, Any] = {}
        pipeline: dict[str, Any] = {}
        finops: dict[str, Any] = {}
        if collection.get("state") == "COLLECTED" and (collection.get("collection") or {}).get("complete"):
            inventory = (collection.get("inventory") or {}).get("resources")
            if not isinstance(inventory, list):
                raise ValueError("Collected inventory is invalid")
            for resource in inventory:
                resource_id = str(resource.get("id") or "")
                if not resource_id.lower().startswith(
                    "/subscriptions/" + scope["subscription"].lower() + "/"
                ):
                    raise PermissionError("Collected resource is outside the authorized subscription")
            _write_json(
                run_directory / "scoped_engine_result.json",
                {
                    "schema": "cloudopt.scoped-engine.v1",
                    "run_id": scope["run_id"],
                    "tenant_id": scope["tenant"],
                    "subscription_id": scope["subscription"],
                    "source": "AZURE_RESOURCE_GRAPH",
                    "resource_count": len(inventory),
                    "resources": [
                        {
                            "id": item.get("id"),
                            "type": item.get("type"),
                            "location": item.get("location"),
                        }
                        for item in inventory
                    ],
                    "billing_evidence": "NOT_COLLECTED",
                    "savings_total": None,
                },
            )
            pipeline = run_live_dynamic_pipeline(
                persist=False,
                execution_scope={
                    "customer": scope["customer"],
                    "tenant": scope["tenant"],
                    "subscription": scope["subscription"],
                    "run_id": scope["run_id"],
                },
            )
            assessment = pipeline.get("assessment_run") or {}
            if assessment.get("run_id") != scope["run_id"]:
                raise ValueError("Assessment output run mismatch")
            _write_json(run_directory / "azure_live_manifest.json", assessment)
            repository_root = Path(__file__).resolve().parents[3]
            finops = execute_finops(repository_root, run_directory / "manifest.json")

        _write_json(
            run_directory / "azure_live_result.json",
            {
                "run_id": scope["run_id"],
                "tenant_id": scope["tenant"],
                "subscription_id": scope["subscription"],
                "source_run_id": pipeline.get("source_run_id"),
                "collection_state": collection.get("state"),
                "assessment_state": assessment.get("state") or "NOT_RUN_EVIDENCE_INCOMPLETE",
                "integrity_state": (pipeline.get("integrity") or {}).get("state"),
                "reconciled": bool(pipeline.get("reconciled")) if pipeline else False,
                "finops_state": finops.get("state") or "NOT_RUN_EVIDENCE_INCOMPLETE",
                "finops_engines_executed": finops.get("executed_count"),
                "financial_state": "NOT_VERIFIED",
            },
        )
    finally:
        store.delete(request["session_id"])


if __name__ == "__main__":
    run_worker()
