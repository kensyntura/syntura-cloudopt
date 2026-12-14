from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

BACKEND = Path(__file__).resolve().parents[2]
DATA = BACKEND / "data"
OUT = DATA / "azure_evidence_federation"
LATEST = OUT / "latest.json"

VALID_STATES = {
    "COLLECTED", "PARTIAL", "NOT_COLLECTED", "NOT_VERIFIABLE",
    "PERMISSION_REQUIRED", "ERROR", "NOT_APPLICABLE",
    "COLLECTION_INCOMPLETE", "API_NOT_AVAILABLE", "PREREQUISITE_REQUIRED",
}

SOURCE_PATHS: dict[str, list[Path]] = {
    "resource_graph": [DATA / "azure_canonical_evidence" / "latest.json"],
    "advisor": [DATA / "azure_canonical_evidence" / "latest.json"],
    "policy": [DATA / "azure_canonical_evidence" / "latest.json"],
    "defender_score": [DATA / "azure_canonical_evidence" / "latest.json", DATA / "azure_full_evidence" / "latest.json"],
    "defender_assessments": [DATA / "azure_canonical_evidence" / "latest.json", DATA / "azure_full_evidence" / "latest.json"],
    "cost": [DATA / "azure_cost" / "latest.json", DATA / "azure_full_evidence" / "latest.json"],
    "rbac": [DATA / "azure_full_evidence" / "latest.json", DATA / "azure_final_evidence" / "latest.json"],
    "monitor_alerts": [DATA / "azure_full_evidence" / "latest.json"],
    "resource_health": [DATA / "azure_full_evidence" / "latest.json"],
    "backup": [DATA / "azure_full_evidence" / "latest.json", DATA / "azure_final_evidence" / "latest.json"],
    "network_watcher": [DATA / "azure_full_evidence" / "latest.json"],
    "sentinel": [DATA / "azure_full_evidence" / "latest.json"],
    "activity_log": [DATA / "azure_full_evidence" / "latest.json"],
    "diagnostic_settings": [DATA / "azure_full_evidence" / "latest.json"],
    "entra": [DATA / "azure_final_evidence" / "latest.json"],
    "pim": [DATA / "azure_full_evidence" / "latest.json", DATA / "azure_final_evidence" / "latest.json"],
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def rows(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for key in ("data", "rows", "records", "resources", "items", "value"):
            if isinstance(value.get(key), list):
                return value[key]
    return []


def canonical_resources(doc: dict[str, Any]) -> list[Any]:
    inv = doc.get("inventory") or {}
    return rows(inv.get("resources") or doc.get("resources") or (doc.get("evidence") or {}).get("resources"))


def section(doc: dict[str, Any], name: str) -> Any:
    aliases = {
        "advisor": ("advisor",),
        "policy": ("governance", "policy"),
        "defender_score": ("defender", "defender_score", "secure_scores"),
        "defender_assessments": ("defender", "defender_assessments", "assessments"),
        "cost": ("cost", "cost_management"),
        "rbac": ("rbac", "authorization", "role_assignments"),
        "monitor_alerts": ("monitor_alerts", "alerts"),
        "resource_health": ("resource_health",),
        "backup": ("backup", "recovery"),
        "network_watcher": ("network_watcher", "network"),
        "sentinel": ("sentinel", "security_insights"),
        "activity_log": ("activity_log", "activity"),
        "diagnostic_settings": ("diagnostic_settings", "diagnostics"),
        "entra": ("entra", "identity"),
        "pim": ("pim", "privileged_identity_management"),
    }
    for key in aliases.get(name, (name,)):
        if key in doc:
            return doc[key]
        domains = doc.get("domains") or {}
        if key in domains:
            return domains[key]
        evidence = doc.get("evidence") or {}
        if key in evidence:
            return evidence[key]
    return None


def normalize_state(raw: Any, has_data: bool, path_exists: bool) -> str:
    state = str(raw or "").upper().strip()
    mapping = {
        "LIVE": "COLLECTED", "READY": "COLLECTED", "AVAILABLE": "COLLECTED",
        "EVIDENCE_LIMITED": "PARTIAL", "COLLECTION_ERROR": "ERROR",
        "INSUFFICIENT_OR_UNAVAILABLE": "PERMISSION_REQUIRED",
    }
    state = mapping.get(state, state)
    if state in VALID_STATES:
        return state
    if has_data:
        return "COLLECTED"
    return "NOT_COLLECTED" if path_exists else "NOT_COLLECTED"


def count_data(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, list):
        return len(value)
    if isinstance(value, dict):
        for key in ("records", "resources", "items", "rows", "data", "assessments", "recommendations", "policy_states"):
            if isinstance(value.get(key), list):
                return len(value[key])
        summary = value.get("summary") or {}
        for key in ("count", "resource_count", "assessment_count", "recommendation_count", "records"):
            if isinstance(summary.get(key), int):
                return summary[key]
        return 1 if value else 0
    return 1


def scope_from_documents(canon: dict[str, Any], final: dict[str, Any]) -> dict[str, Any]:
    selected = canon.get("selected_subscription_ids") or canon.get("subscription_ids") or []
    if not selected:
        selected = [x.get("subscription_id") or x.get("subscriptionId") or x.get("id") for x in canon.get("subscriptions", []) if isinstance(x, dict)]
    selected = [str(x) for x in selected if x]
    return {
        "tenant_id": canon.get("tenant_id") or final.get("tenant_id") or (final.get("scope") or {}).get("tenant_id"),
        "subscription_ids": sorted(set(selected)),
        "subscription_count": len(set(selected)),
    }


def extract_source(name: str, documents: dict[Path, dict[str, Any]]) -> dict[str, Any]:
    paths = SOURCE_PATHS[name]
    available_paths = [p for p in paths if p.exists()]
    selected_path: Path | None = None
    selected_doc: dict[str, Any] = {}
    value: Any = None

    for path in paths:
        doc = documents.get(path) or {}
        candidate = canonical_resources(doc) if name == "resource_graph" else section(doc, name)
        if candidate not in (None, {}, []):
            selected_path, selected_doc, value = path, doc, candidate
            break
        if path.exists() and selected_path is None:
            selected_path, selected_doc = path, doc

    state_container = value if isinstance(value, dict) else selected_doc
    raw_state = (state_container or {}).get("state") if isinstance(state_container, dict) else None
    errors = []
    if isinstance(state_container, dict):
        collection = state_container.get("collection") or {}
        errors = collection.get("errors") or state_container.get("errors") or []
    state = normalize_state(raw_state, count_data(value) > 0, bool(available_paths))
    if errors and state == "COLLECTED":
        state = "PARTIAL"

    reason_code = None
    reason = None
    if state != "COLLECTED":
        reason_code = state
        if errors:
            reason = str(errors[0].get("error") if isinstance(errors[0], dict) else errors[0])[:1000]
        elif not available_paths:
            reason = "No installed Azure evidence artifact was found for this source."
        else:
            reason = "The installed Azure artifact does not currently contain collected evidence for this source."

    return {
        "provider": "azure",
        "key": name,
        "state": state,
        "source": "cloudopt.azure." + name,
        "data": value if value is not None else [],
        "record_count": count_data(value),
        "confidence": 100 if state == "COLLECTED" else (75 if state == "PARTIAL" else 0),
        "reason_code": reason_code,
        "reason": reason,
        "errors": errors,
        "provenance": {
            "path": str(selected_path) if selected_path else None,
            "candidate_paths": [str(p) for p in paths],
            "artifact_exists": bool(available_paths),
        },
        "contract_version": "1.0",
    }


def integrity_counts() -> dict[str, int]:
    checks = {
        "complete": (DATA / "azure_complete_control_library" / "library.json", "controls"),
        "promoted": (DATA / "azure_mass_promotion" / "promoted_library.json", "controls"),
        "bindings": (DATA / "azure_universal_binding" / "bindings.json", "bindings"),
    }
    result: dict[str, int] = {}
    for name, (path, key) in checks.items():
        doc = read_json(path)
        result[name] = len(doc.get(key) or [])
    return result


def build_federation() -> dict[str, Any]:
    documents = {p: read_json(p) for paths in SOURCE_PATHS.values() for p in paths}
    canon = read_json(DATA / "azure_canonical_evidence" / "latest.json")
    final = read_json(DATA / "azure_final_evidence" / "latest.json")
    envelopes = [extract_source(name, documents) for name in SOURCE_PATHS]
    counts = Counter(x["state"] for x in envelopes)
    integrity = integrity_counts()
    generated_at = now()
    scope = scope_from_documents(canon, final)
    seed = generated_at + json.dumps(scope, sort_keys=True)
    run_id = "AZFED-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + hashlib.sha256(seed.encode()).hexdigest()[:8]
    reconciled = sum(counts.values()) == len(envelopes)
    frozen_ok = integrity == {"complete": 4144, "promoted": 4144, "bindings": 4144}
    doc = {
        "release": "CloudOpt Azure 1.0 Build 2 Canonical Evidence Federation",
        "run_id": run_id,
        "generated_at": generated_at,
        "provider": "azure",
        "contract_version": "1.0",
        "scope": scope,
        "evidence": envelopes,
        "summary": {
            "sources": len(envelopes),
            "counts": dict(counts),
            "collected": counts.get("COLLECTED", 0),
            "partial": counts.get("PARTIAL", 0),
            "unavailable": sum(counts.get(x, 0) for x in ("NOT_COLLECTED", "PERMISSION_REQUIRED", "ERROR", "API_NOT_AVAILABLE", "PREREQUISITE_REQUIRED", "COLLECTION_INCOMPLETE")),
            "reconciled": reconciled,
        },
        "frozen_azure_assets": integrity,
        "readiness": {
            "state": "PASS" if reconciled and frozen_ok else "FAIL",
            "frozen_assets_preserved": frozen_ok,
            "truth_guardrail": "Unavailable, partial, permission-limited, or errored evidence remains explicit and is never converted to PASS or FAIL.",
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "history").mkdir(parents=True, exist_ok=True)
    text = json.dumps(doc, indent=2, ensure_ascii=False, default=str)
    LATEST.write_text(text, encoding="utf-8")
    (OUT / "history" / f"{run_id}.json").write_text(text, encoding="utf-8")
    return doc


def status() -> dict[str, Any]:
    if not LATEST.exists():
        return {
            "release": "CloudOpt Azure 1.0 Build 2 Canonical Evidence Federation",
            "state": "NOT_COLLECTED",
            "latest": None,
        }
    doc = read_json(LATEST)
    return {
        "release": doc.get("release"),
        "state": (doc.get("readiness") or {}).get("state"),
        "run_id": doc.get("run_id"),
        "generated_at": doc.get("generated_at"),
        "scope": doc.get("scope"),
        "summary": doc.get("summary"),
        "frozen_azure_assets": doc.get("frozen_azure_assets"),
        "readiness": doc.get("readiness"),
    }
