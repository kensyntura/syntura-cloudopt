from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/azure/live-state", tags=["Azure Live State"])
BACKEND = Path(__file__).resolve().parents[2]
DATA = BACKEND / "data"
PATHS = {
    "run": DATA / "cloudopt_assessment_runs" / "latest.json",
    "resolution": DATA / "azure_product_resolution" / "latest.json",
    "integrity": DATA / "cloudopt_integrity_gate" / "latest.json",
    "intelligence": DATA / "cloudopt_customer_intelligence" / "latest.json",
    "canonical": DATA / "azure_canonical_evidence" / "latest.json",
}


def _read(name: str) -> dict[str, Any]:
    path = PATHS[name]
    if not path.exists():
        raise HTTPException(409, f"Required live Azure state is missing: {path}")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _assert_lineage(run: dict[str, Any], canonical: dict[str, Any]) -> str:
    evidence_run = str((run.get("scope") or {}).get("evidence_run_id") or "")
    canonical_run = str(canonical.get("run_id") or "")
    if not evidence_run.startswith("AZLIVE-"):
        raise HTTPException(409, "Latest assessment run is not a live AZLIVE-backed run.")
    if evidence_run != canonical_run:
        raise HTTPException(409, f"Assessment/evidence lineage mismatch: {evidence_run} != {canonical_run}")
    return evidence_run


@router.get("/summary")
def summary() -> dict[str, Any]:
    run = _read("run"); resolution = _read("resolution"); integrity = _read("integrity"); intelligence = _read("intelligence"); canonical = _read("canonical")
    evidence_run = _assert_lineage(run, canonical)
    assessment = run.get("assessment") or {}
    ci = run.get("customer_intelligence") or {}
    estate = canonical.get("summary") or {}
    subscriptions = canonical.get("subscriptions") or []
    domains = canonical.get("domains") or []
    return {
        "provider": "azure", "state": run.get("state"), "reconciled": run.get("reconciled"),
        "run_id": run.get("run_id"), "evidence_run_id": evidence_run, "generated_at": run.get("generated_at"),
        "catalogue": (run.get("catalogue") or {}).get("available"), "assessment": assessment,
        "customer_intelligence": ci, "integrity": integrity.get("technical") or {},
        "estate": {**estate, "subscriptions": subscriptions},
        "evidence": {"domains": domains, "collection": canonical.get("collection") or {}},
        "lineage": {"collector_mode": (run.get("scope") or {}).get("collector_mode"), "baseline_file_used": False},
    }


@router.get("/assessment")
def assessment(
    state: str | None = Query(default=None),
    search: str | None = Query(default=None),
    applicable_only: bool = Query(default=True),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=1000),
) -> dict[str, Any]:
    run = _read("run"); canonical = _read("canonical"); _assert_lineage(run, canonical)
    doc = _read("resolution"); rows = doc.get("results") or []
    if applicable_only: rows = [x for x in rows if str(x.get("state")) != "NOT_APPLICABLE"]
    if state: rows = [x for x in rows if str(x.get("state") or "").upper() == state.upper()]
    if search:
        term = search.lower(); rows = [x for x in rows if term in json.dumps(x, ensure_ascii=False).lower()]
    return {"total": len(rows), "skip": skip, "limit": limit, "results": rows[skip:skip+limit]}


@router.get("/intelligence")
def intelligence(
    item_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=1000),
) -> dict[str, Any]:
    run = _read("run"); canonical = _read("canonical"); _assert_lineage(run, canonical)
    doc = _read("intelligence"); rows = doc.get("items") or []
    if item_type: rows = [x for x in rows if str(x.get("item_type") or "").upper() == item_type.upper()]
    if search:
        term = search.lower(); rows = [x for x in rows if term in json.dumps(x, ensure_ascii=False).lower()]
    return {"summary": doc.get("summary") or {}, "total": len(rows), "skip": skip, "limit": limit, "items": rows[skip:skip+limit]}
