from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .service import (
    cancel_job,
    connection_payload,
    get_job,
    list_jobs,
    start_job,
    test_connection,
)

router = APIRouter(prefix="/api/v1/m365", tags=["Microsoft 365 orchestration"])


class AssessmentRequest(BaseModel):
    connection_id: str = "m365-syntura"
    customer_id: str | None = None
    assessment_type: str = "FULL"


@router.get("/connections")
def connections() -> dict[str, Any]:
    return {"connections": [connection_payload()]}


@router.post("/connections/test")
def connections_test() -> dict[str, Any]:
    return test_connection()


@router.get("/assessments")
def assessments() -> dict[str, Any]:
    return {"assessments": list_jobs()}


@router.post("/assessments")
def assessments_start(request: AssessmentRequest) -> dict[str, Any]:
    return start_job(request.connection_id)


@router.get("/assessments/{job_id}")
def assessment(job_id: str) -> dict[str, Any]:
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return job


@router.get("/assessments/{job_id}/progress")
def assessment_progress(job_id: str) -> dict[str, Any]:
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return job


@router.get("/assessments/{job_id}/summary")
def assessment_summary(job_id: str) -> dict[str, Any]:
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return {"id": job_id, "status": job.get("status"), "summary": job.get("summary")}


@router.post("/assessments/{job_id}/cancel")
def assessment_cancel(job_id: str) -> dict[str, Any]:
    job = cancel_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return job
