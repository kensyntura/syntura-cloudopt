from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException

from app.cloudopt_connections.azure import SESSION, _get_json, _token, connection_status
from .collector import CANONICAL_DIR, LATEST, RESOURCE_GROUP_QUERY, RESOURCE_QUERY, build_summary

router = APIRouter(prefix="/api/azure/live-collection", tags=["Azure Live Collection"])

ARG_URI = "https://management.azure.com/providers/Microsoft.ResourceGraph/resources?api-version=2022-10-01"

QUERIES = {
    "resources": RESOURCE_QUERY,
    "resource_groups": RESOURCE_GROUP_QUERY,
    "policy_states": "PolicyResources | where type =~ 'microsoft.policyinsights/policystates' | project id, name, type, subscriptionId, resourceGroup, properties | order by id asc",
    "policy_exemptions": "PolicyResources | where type =~ 'microsoft.authorization/policyexemptions' | project id, name, type, subscriptionId, resourceGroup, properties | order by id asc",
    "advisor": "AdvisorResources | where type =~ 'microsoft.advisor/recommendations' | project id, name, type, subscriptionId, resourceGroup, properties | order by id asc",
    "defender_assessments": "SecurityResources | where type =~ 'microsoft.security/assessments' | project id, name, type, subscriptionId, resourceGroup, properties | order by id asc",
    "defender_alerts": "SecurityResources | where type =~ 'microsoft.security/locations/alerts' or type =~ 'microsoft.security/alerts' | project id, name, type, subscriptionId, resourceGroup, properties | order by id asc",
}


def _post_arg(access_token: str, body: dict[str, Any]) -> dict[str, Any]:
    import urllib.error
    import urllib.request
    request = urllib.request.Request(
        ARG_URI,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise HTTPException(exc.code, detail[-5000:]) from exc


def _query_all(access_token: str, subscriptions: list[str], query: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    skip_token = None
    pages = 0
    reported = None
    while True:
        pages += 1
        if pages > 10000:
            raise HTTPException(500, "Azure Resource Graph paging safety limit exceeded.")
        options: dict[str, Any] = {"$top": 1000, "resultFormat": "objectArray"}
        if skip_token:
            options["$skipToken"] = skip_token
        payload = _post_arg(access_token, {"subscriptions": subscriptions, "query": query, "options": options})
        data = payload.get("data") or []
        if not isinstance(data, list):
            raise HTTPException(502, "Azure Resource Graph did not return object-array data.")
        rows.extend(item for item in data if isinstance(item, dict))
        if reported is None and payload.get("totalRecords") is not None:
            reported = int(payload["totalRecords"])
        skip_token = payload.get("$skipToken") or payload.get("skipToken")
        if not skip_token:
            break
    return rows, {"transport": "CloudOpt delegated ARM token -> Azure Resource Graph REST", "pages": pages, "reported_total": reported, "collected": len(rows), "reconciled": reported is None or reported == len(rows)}


def collect_live(
    subscription_ids: list[str] | None = None,
    promote: bool = True,
    output_dir: Path | None = None,
    session_id: str = SESSION,
) -> dict[str, Any]:
    token = _token(session_id)
    if not token:
        raise HTTPException(401, "Azure delegated connection is not active. Connect Azure again.")
    status = connection_status(session_id)
    discovered = {
        str(x.get("subscription_id")).lower(): x
        for x in status.get("subscriptions") or []
        if x.get("subscription_id")
    }
    requested = [str(x) for x in (subscription_ids or list(discovered)) if str(x)]
    invalid = [sid for sid in requested if sid.lower() not in discovered]
    if invalid:
        raise HTTPException(409, f"Subscriptions are not visible to the delegated Azure connection: {', '.join(invalid)}")
    selected = [
        str(discovered[sid.lower()].get("subscription_id"))
        for sid in requested
    ]
    if not selected:
        raise HTTPException(409, "No Azure subscriptions are available for live collection.")

    run_id = f"AZLIVE-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    started = datetime.now(timezone.utc).isoformat()
    outputs: dict[str, list[dict[str, Any]]] = {}
    metadata: dict[str, dict[str, Any]] = {}
    domains: list[dict[str, Any]] = []

    for name, query in QUERIES.items():
        try:
            rows, meta = _query_all(str(token["access_token"]), selected, query)
            outputs[name] = rows
            metadata[name] = meta
            domains.append({"name": name, "state": "COLLECTED", "records": len(rows), "error": None})
        except HTTPException as exc:
            outputs[name] = []
            metadata[name] = {"transport": "CloudOpt delegated ARM token -> Azure Resource Graph REST", "pages": 0, "reported_total": None, "collected": 0, "reconciled": False}
            code = int(exc.status_code)
            state = "PERMISSION_REQUIRED" if code in {401, 403} else "NOT_AVAILABLE" if code in {400, 404} else "ERROR"
            domains.append({"name": name, "state": state, "records": 0, "error": str(exc.detail)})

    resources = outputs["resources"]
    groups = outputs["resource_groups"]
    required = {"resources", "resource_groups", "policy_states", "policy_exemptions", "advisor", "defender_assessments", "defender_alerts"}
    complete = all(next(x for x in domains if x["name"] == name)["state"] == "COLLECTED" for name in required)
    document = {
        "contract": "cloudopt.azure.canonical-evidence.v1",
        "release": "CloudOpt Azure Live Collection RC1",
        "run_id": run_id,
        "state": "COLLECTED" if complete else "COLLECTION_INCOMPLETE",
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "started_at": started,
        "tenant_id": discovered[selected[0].lower()].get("tenant_id"),
        "subscriptions": [{"subscription_id": sid, "name": discovered[sid.lower()].get("display_name"), "state": discovered[sid.lower()].get("state"), "tenant_id": discovered[sid.lower()].get("tenant_id"), "access_state": "READ_CONFIRMED"} for sid in selected],
        "inventory": {"resources": resources, "resource_groups": groups},
        "governance": {"policy_states": outputs["policy_states"], "policy_exemptions": outputs["policy_exemptions"]},
        "advisor": {"recommendations": outputs["advisor"]},
        "defender": {"assessments": outputs["defender_assessments"], "alerts": outputs["defender_alerts"]},
        "summary": build_summary(resources, groups, selected),
        "domains": domains,
        "collection": {"source": "Azure Resource Graph", "authentication": "CloudOpt delegated authorization code + PKCE", "scope_source": "live delegated subscriptions", "complete": complete, "queries": metadata, "errors": [x for x in domains if x["state"] != "COLLECTED"]},
        "guardrails": ["Only explicitly requested subscriptions were queried.", "Collection is read-only.", "Collection errors are not findings.", "Failed or unavailable domains remain explicit and are never converted into PASS."],
    }
    if output_dir is not None:
        if not output_dir.is_absolute() or any(part.is_symlink() for part in (output_dir, *output_dir.parents)):
            raise ValueError("Collection destination must be absolute and not symlinked.")
        destination = output_dir.resolve()
    else:
        destination = CANONICAL_DIR
    latest_path = destination / "latest.json"
    destination.mkdir(parents=True, exist_ok=True)
    run_path = destination / f"{run_id}.json"
    payload = json.dumps(document, indent=2, ensure_ascii=False, default=str)
    run_path.write_text(payload, encoding="utf-8")
    if promote and complete:
        latest_path.write_text(payload, encoding="utf-8")
    document["persisted_path"] = str(run_path)
    document["promoted_to_latest"] = bool(promote and complete)
    return document


@router.post("/run")
def api_collect(subscription_id: str | None = None, promote: bool = True):
    return collect_live([subscription_id] if subscription_id else None, promote=promote)


@router.get("/latest")
def api_latest():
    if not LATEST.exists():
        return {"state": "NOT_COLLECTED"}
    return json.loads(LATEST.read_text(encoding="utf-8-sig"))

