from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.azure_universal_binding.engine import run_assessment as run_registry_assessment
from app.cloudopt_integrity_gate.engine import run_gate
from app.cloudopt_assessment_runs.engine import build_manifest
from app.azure_provider.collector import LATEST as CANONICAL_LATEST


def _read(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise HTTPException(409, f"Promoted Azure canonical evidence is missing: {path}")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _assert_live(evidence: dict[str, Any]) -> None:
    run_id = str(evidence.get("run_id") or "")
    if not run_id.startswith("AZLIVE-"):
        raise HTTPException(409, f"Dynamic live assessment requires promoted AZLIVE evidence; received {run_id or 'no run_id'}.")
    if evidence.get("state") != "COLLECTED":
        raise HTTPException(409, f"AZLIVE evidence is not fully collected: {evidence.get('state')}.")
    if not bool((evidence.get("collection") or {}).get("complete")):
        raise HTTPException(409, "AZLIVE evidence collection is not complete and cannot be promoted into dynamic assessment.")


def run_dynamic_live_assessment(*, frameworks: list[str] | None = None, persist: bool = True) -> dict[str, Any]:
    evidence = _read(CANONICAL_LATEST)
    _assert_live(evidence)

    # The existing universal-binding engine is the authoritative dynamic Azure
    # registry evaluator. It reads the currently promoted canonical evidence.
    registry_result = run_registry_assessment()
    if not isinstance(registry_result, dict):
        raise HTTPException(500, "Dynamic Azure registry assessment returned an invalid result.")

    # Reuse the established integrity gate and Build 10 persisted-run contract.
    integrity = run_gate(provider="azure")
    scope = {
        "provider": "azure",
        "collector_mode": "LIVE",
        "evidence_run_id": evidence.get("run_id"),
        "tenant_id": evidence.get("tenant_id"),
        "subscription_ids": [x.get("subscription_id") for x in evidence.get("subscriptions") or [] if x.get("subscription_id")],
    }
    manifest = build_manifest(scope=scope, frameworks=frameworks, persist=persist)

    return {
        "release": "CloudOpt Azure Dynamic Live Assessment Bridge RC1",
        "provider": "azure",
        "collector_mode": "LIVE",
        "canonical_evidence": {
            "run_id": evidence.get("run_id"),
            "release": evidence.get("release"),
            "state": evidence.get("state"),
            "tenant_id": evidence.get("tenant_id"),
            "subscriptions": evidence.get("subscriptions") or [],
            "summary": evidence.get("summary") or {},
        },
        "dynamic_registry": registry_result,
        "integrity": integrity,
        "assessment_run": manifest,
        "baseline_file_used": False,
        "reconciled": bool((integrity or {}).get("reconciled")),
    }
