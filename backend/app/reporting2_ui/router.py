from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.m365_customer_v11.engine import build


router = APIRouter(
    prefix="/api/m365/reporting2",
    tags=["Reporting 2.0 UI"],
)

ROOT = Path(r"C:\CloudOpt\cloudopt-0.2.0-alpha")
BACKEND = ROOT / "backend"
REPORTS = Path(r"C:\CloudOpt\reports")
EXPORTER = ROOT / "scripts" / "Export-CloudOpt-Reporting2.py"
PYTHON = BACKEND / ".venv" / "Scripts" / "python.exe"

FILES = {
    "executive": "CloudOpt-M365-Executive-Assessment-2.0.pdf",
    "technical": "CloudOpt-M365-Technical-Findings-2.0.pdf",
    "copilot": "CloudOpt-Copilot-AI-Readiness-2.0.pdf",
    "word": "CloudOpt-M365-Customer-Assessment-2.0.docx",
    "excel": "CloudOpt-M365-Customer-Workbook-2.0.xlsx",
}

TITLES = {
    "executive": "Executive Assessment",
    "technical": "Technical Findings",
    "copilot": "Copilot & AI Readiness",
    "word": "Editable Customer Assessment",
    "excel": "Customer Workbook",
}

DESCRIPTIONS = {
    "executive": (
        "Executive posture, priority risks and 90-day remediation roadmap."
    ),
    "technical": (
        "Finding-oriented technical report with evidence and control traceability."
    ),
    "copilot": (
        "Copilot and AI readiness, blockers, governance and rollout sequence."
    ),
    "word": (
        "Editable customer assessment for consultant commentary and delivery."
    ),
    "excel": (
        "Dashboard, findings, remediation, optimization and technical registers."
    ),
}


def canonical_assessment() -> dict[str, Any]:
    """
    Return the same Customer Intelligence 1.1 model used by the report exporter.

    Reporting must never independently select an older FINAL1 publication.
    """
    try:
        assessment = build()
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to build canonical Customer Intelligence 1.1 assessment: {exc}",
        ) from exc

    if not isinstance(assessment, dict):
        raise HTTPException(
            status_code=500,
            detail="Customer Intelligence 1.1 returned an invalid assessment model.",
        )

    publication_id = str(assessment.get("publication_id") or "").strip()

    if not publication_id:
        raise HTTPException(
            status_code=500,
            detail="Canonical assessment does not contain a publication_id.",
        )

    if publication_id.upper().endswith("-FINAL1"):
        raise HTTPException(
            status_code=409,
            detail=(
                "Reporting refused obsolete FINAL1 publication "
                f"{publication_id}. Customer Intelligence 1.1 must expose "
                "the canonical assessment publication."
            ),
        )

    return assessment


def publication_id() -> str:
    return str(canonical_assessment()["publication_id"])


def report_folder(publication: str | None = None) -> Path:
    selected = publication or publication_id()
    return REPORTS / selected / "Reporting-2.0"


def reporting_status() -> dict[str, Any]:
    assessment = canonical_assessment()
    publication = str(assessment["publication_id"])
    output = report_folder(publication)

    reports: list[dict[str, Any]] = []

    for key, filename in FILES.items():
        report_file = output / filename
        file_status = report_file.stat() if report_file.exists() else None

        reports.append(
            {
                "key": key,
                "name": filename,
                "title": TITLES[key],
                "description": DESCRIPTIONS[key],
                "format": report_file.suffix.replace(".", "").upper(),
                "ready": file_status is not None,
                "size_bytes": file_status.st_size if file_status else 0,
                "generated_at": (
                    datetime.fromtimestamp(
                        file_status.st_mtime,
                        tz=timezone.utc,
                    ).isoformat()
                    if file_status
                    else None
                ),
            }
        )

    overview = assessment.get("overview") or {}

    return {
        "publication_id": publication,
        "reporting_source": "m365_customer_v11.engine.build",
        "model": "Customer Intelligence 1.1",
        "assessment_state": (
            assessment.get("assessment_state")
            or assessment.get("state")
            or overview.get("assessment_state")
        ),
        "evidence_coverage": overview.get("evidence_coverage"),
        "critical_evidence": overview.get("critical_evidence"),
        "limitation_count": len(assessment.get("limitations") or []),
        "output": str(output),
        "ready_count": sum(1 for report in reports if report["ready"]),
        "reports": reports,
    }


@router.get("/status")
def get_status() -> dict[str, Any]:
    return reporting_status()


@router.post("/generate")
def generate() -> dict[str, Any]:
    expected_publication = publication_id()

    if not EXPORTER.exists():
        raise HTTPException(
            status_code=500,
            detail=f"Reporting 2.0 exporter is not installed: {EXPORTER}",
        )

    if not PYTHON.exists():
        raise HTTPException(
            status_code=500,
            detail=f"CloudOpt backend Python runtime was not found: {PYTHON}",
        )

    try:
        completed = subprocess.run(
            [
                str(PYTHON),
                str(EXPORTER),
                "--output",
                str(REPORTS),
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=300,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(
            status_code=504,
            detail="Reporting 2.0 generation exceeded the 300-second timeout.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to start Reporting 2.0 exporter: {exc}",
        ) from exc

    if completed.returncode != 0:
        details = completed.stderr[-5000:] or completed.stdout[-5000:]
        raise HTTPException(
            status_code=500,
            detail=details or "Reporting 2.0 exporter failed without diagnostic output.",
        )

    refreshed = reporting_status()
    generated_publication = str(refreshed["publication_id"])

    if generated_publication != expected_publication:
        raise HTTPException(
            status_code=409,
            detail=(
                "Reporting publication changed during generation. "
                f"Expected {expected_publication}, received {generated_publication}."
            ),
        )

    if refreshed["ready_count"] != len(FILES):
        raise HTTPException(
            status_code=500,
            detail=(
                "Reporting generation completed but only "
                f"{refreshed['ready_count']} of {len(FILES)} reports are ready."
            ),
        )

    return {
        "message": "Reporting 2.0 generated successfully",
        "publication_id": generated_publication,
        "log": completed.stdout[-5000:],
        "status": refreshed,
    }


@router.get("/download/{key}")
def download(key: str):
    if key not in FILES:
        raise HTTPException(status_code=404, detail="Unknown report.")

    selected_publication = publication_id()
    report_file = report_folder(selected_publication) / FILES[key]

    if not report_file.exists():
        raise HTTPException(
            status_code=404,
            detail=(
                f"{TITLES[key]} has not been generated for publication "
                f"{selected_publication}."
            ),
        )

    return FileResponse(
        path=report_file,
        filename=report_file.name,
    )
