from __future__ import annotations

from fastapi import APIRouter

from .dynamic_assessment_bridge import run_dynamic_live_assessment

router = APIRouter(prefix="/api/azure/dynamic-assessment", tags=["Azure Dynamic Assessment"])


@router.post("/run")
def run():
    return run_dynamic_live_assessment(persist=True)
