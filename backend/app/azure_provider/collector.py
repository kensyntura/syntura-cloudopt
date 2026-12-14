from __future__ import annotations
from app.azure_provider.arg_transport import query_all as shared_query_all

import json
import shutil
import subprocess
import tempfile
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from app.cloudopt_execution.paths import data_root

DATA = data_root()
PROVIDER_STATE = DATA / "azure_provider" / "connection.json"
CANONICAL_DIR = DATA / "azure_canonical_evidence"
LATEST = CANONICAL_DIR / "latest.json"
ARG_URI = "https://management.azure.com/providers/Microsoft.ResourceGraph/resources?api-version=2022-10-01"

RESOURCE_QUERY = """
Resources
| project id, name, type, location, resourceGroup, subscriptionId, tags, kind, sku, managedBy, identity, zones
| order by id asc
""".strip()

RESOURCE_GROUP_QUERY = """
ResourceContainers
| where type =~ 'microsoft.resources/subscriptions/resourcegroups'
| project id, name, type, location, subscriptionId, tags, properties
| order by id asc
""".strip()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8-sig"))


def selected_scope() -> tuple[dict[str, Any], list[str]]:
    state = read_json(PROVIDER_STATE)
    selected = [str(x) for x in state.get("selected_subscription_ids") or [] if x]
    if not selected:
        raise HTTPException(409, "No Azure subscriptions are selected. Select at least one READ_CONFIRMED subscription in Azure 0.6.0-A.")
    discovered = {str(x.get("subscription_id")): x for x in state.get("subscriptions") or [] if isinstance(x, dict)}
    invalid = [sid for sid in selected if sid not in discovered]
    if invalid:
        raise HTTPException(409, f"Selected subscriptions are not present in the current connection: {', '.join(invalid)}")
    unavailable = [sid for sid in selected if discovered[sid].get("access_state") != "READ_CONFIRMED"]
    if unavailable:
        raise HTTPException(403, f"Selected subscriptions do not have confirmed read access: {', '.join(unavailable)}")
    disabled = [sid for sid in selected if str(discovered[sid].get("state", "")).lower() != "enabled"]
    if disabled:
        raise HTTPException(409, f"Disabled subscriptions cannot be collected: {', '.join(disabled)}")
    return state, selected


def az_rest(body: dict[str, Any], timeout: int = 180) -> dict[str, Any]:
    exe = shutil.which("az") or shutil.which("az.cmd")
    if not exe:
        raise HTTPException(503, "Azure CLI was not found. Install Azure CLI and run az login.")
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as handle:
        json.dump(body, handle, ensure_ascii=False)
        body_path = Path(handle.name)
    try:
        cp = subprocess.run(
            [exe, "rest", "--method", "post", "--uri", ARG_URI, "--body", json.dumps(body, separators=(",", ":")), "--only-show-errors", "-o", "json"],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    finally:
        body_path.unlink(missing_ok=True)
    if cp.returncode:
        message = (cp.stderr or cp.stdout or "Azure Resource Graph request failed").strip()
        raise HTTPException(502, message[-5000:])
    try:
        return json.loads(cp.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(502, f"Azure Resource Graph returned invalid JSON: {exc}") from exc


def legacy_query_all(subscriptions: list[str], query: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    skip_token: str | None = None
    page = 0
    reported_total: int | None = None
    while True:
        page += 1
        if page > 10000:
            raise HTTPException(500, "Azure Resource Graph paging safety limit exceeded.")
        options: dict[str, Any] = {"$top": 1000, "resultFormat": "objectArray"}
        if skip_token:
            options["$skipToken"] = skip_token
        response = az_rest({"subscriptions": subscriptions, "query": query, "options": options})
        data = response.get("data") or []
        if not isinstance(data, list):
            raise HTTPException(502, "Azure Resource Graph did not return object-array data.")
        rows.extend(item for item in data if isinstance(item, dict))
        if reported_total is None and response.get("totalRecords") is not None:
            reported_total = int(response["totalRecords"])
        skip_token = response.get("$skipToken") or response.get("skipToken")
        if not skip_token:
            break
    return rows, {"pages": page, "reported_total": reported_total, "collected": len(rows), "reconciled": reported_total is None or reported_total == len(rows)}


def build_summary(resources: list[dict[str, Any]], groups: list[dict[str, Any]], subscriptions: list[str]) -> dict[str, Any]:
    types = Counter(str(x.get("type") or "UNKNOWN").lower() for x in resources)
    regions = Counter(str(x.get("location") or "GLOBAL").lower() for x in resources)
    per_subscription = Counter(str(x.get("subscriptionId") or "UNKNOWN") for x in resources)
    return {
        "subscription_count": len(subscriptions),
        "resource_count": len(resources),
        "resource_group_count": len(groups),
        "resource_types": dict(sorted(types.items(), key=lambda item: (-item[1], item[0]))),
        "regions": dict(sorted(regions.items(), key=lambda item: (-item[1], item[0]))),
        "resources_by_subscription": dict(sorted(per_subscription.items())),
    }


def collect() -> dict[str, Any]:
    connection, subscriptions = selected_scope()
    run_id = f"AZEVID-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    started = utc_now()
    errors: list[dict[str, Any]] = []
    try:
        resources, resource_meta = shared_query_all(subscriptions, RESOURCE_QUERY)
    except HTTPException as exc:
        errors.append({"stage": "resources", "error": str(exc.detail)})
        resources, resource_meta = [], {"pages": 0, "reported_total": None, "collected": 0, "reconciled": False}
    try:
        groups, group_meta = shared_query_all(subscriptions, RESOURCE_GROUP_QUERY)
    except HTTPException as exc:
        errors.append({"stage": "resource_groups", "error": str(exc.detail)})
        groups, group_meta = [], {"pages": 0, "reported_total": None, "collected": 0, "reconciled": False}

    summary = build_summary(resources, groups, subscriptions)
    successful = not errors and resource_meta["reconciled"] and group_meta["reconciled"]
    document = {
        "contract": "cloudopt.azure.canonical-evidence.v1",
        "release": "CloudOpt 0.6.0-B",
        "run_id": run_id,
        "state": "COLLECTED" if successful else "COLLECTION_INCOMPLETE",
        "collected_at": utc_now(),
        "started_at": started,
        "tenant_id": (connection.get("tenant") or {}).get("tenant_id"),
        "subscriptions": [
            {"subscription_id": s.get("subscription_id"), "name": s.get("name"), "state": s.get("state"), "access_state": s.get("access_state")}
            for s in connection.get("subscriptions") or [] if s.get("subscription_id") in subscriptions
        ],
        "inventory": {"resources": resources, "resource_groups": groups},
        "summary": summary,
        "collection": {
            "source": "Azure Resource Graph",
            "authentication": connection.get("authentication"),
            "scope_source": "azure_provider.connection.selected_subscription_ids",
            "resources": resource_meta,
            "resource_groups": group_meta,
            "complete": successful,
            "errors": errors,
        },
        "guardrails": [
            "Only customer-selected subscriptions were queried.",
            "Collection is read-only.",
            "Collection errors are not findings.",
            "This contract contains inventory evidence only and performs no assessment or remediation.",
        ],
    }
    CANONICAL_DIR.mkdir(parents=True, exist_ok=True)
    run_path = CANONICAL_DIR / f"{run_id}.json"
    payload = json.dumps(document, indent=2, ensure_ascii=False, default=str)
    run_path.write_text(payload, encoding="utf-8")
    LATEST.write_text(payload, encoding="utf-8")
    return document


def status() -> dict[str, Any]:
    if not LATEST.exists():
        return {"release": "CloudOpt 0.6.0-B", "state": "NOT_COLLECTED", "run_id": None, "summary": {"subscription_count": 0, "resource_count": 0, "resource_group_count": 0, "resource_types": {}, "regions": {}}, "collection": {"complete": False, "errors": []}}
    return read_json(LATEST)



