"""Authorized run-scoped reporting preview endpoints."""

from __future__ import annotations

import json
import os
import pathlib
import uuid

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from .authz import (
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    authorize_run_access,
    validate_bearer,
)

router = APIRouter(tags=["CloudOpt scoped reporting"])
_ARTIFACTS = {
    "executive_pdf": ("CloudOpt-Executive-Assessment.pdf", "application/pdf"),
    "technical_pdf": ("CloudOpt-Technical-Assessment.pdf", "application/pdf"),
    "technical_docx": (
        "CloudOpt-Technical-Assessment.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    "remediation_tracker": (
        "CloudOpt-Remediation-Tracker.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
}


def _authorized_scope(authorization, permission, scope):
    principal = validate_bearer(
        authorization,
        os.getenv("CLOUDOPT_IDENTITY_TENANT", ""),
        os.getenv("CLOUDOPT_API_AUDIENCE", ""),
    )
    root = os.getenv("CLOUDOPT_ROOT", "")
    if not root or not pathlib.Path(root).is_dir():
        raise ConfigurationError("CloudOpt root unavailable")
    authorize_run_access(
        principal,
        os.getenv("CLOUDOPT_AUTHZ_GRANTS", ""),
        root,
        *scope,
        permission=permission,
    )
    directory = (
        pathlib.Path(root).resolve()
        / "backend"
        / "data"
        / "cloudopt_customers"
    ).joinpath(*scope)
    if any(path.is_symlink() for path in (directory, *directory.parents)):
        raise FileNotFoundError("Run workspace unavailable")
    directory = directory.resolve()
    base = (pathlib.Path(root).resolve() / "backend" / "data" / "cloudopt_customers").resolve()
    if not directory.is_relative_to(base):
        raise FileNotFoundError("Run workspace unavailable")
    return principal, root, directory


def _report_payload(scope, manifest, product):
    return {
        "scope": {
            "customer": scope[0],
            "provider": scope[1],
            "tenant": scope[2],
            "subscription": scope[3],
            "run_id": scope[4],
        },
        "run_state": manifest.get("state"),
        "generated_utc": manifest.get("execution_completed_utc") or manifest.get("created_utc"),
        "inventory": product.get("inventory") or {},
        "assessment": product.get("assessment") or {},
        "findings": product.get("findings") or {},
        "optimization": product.get("optimization") or {},
        "financial": product.get("financial") or {},
        "evidence": product.get("evidence") or {},
        "limitations": [
            "Assessment posture is not inferred from evidence availability.",
            "Billing reconciliation and verified savings are not established by historical cost data.",
            "Optimization candidates are not confirmed savings.",
        ],
    }


def _write_artifact(directory, filename, content):
    target = directory / filename
    if target.is_symlink():
        raise PermissionError("Scoped report artifact cannot be a symbolic link")
    temporary = directory / f".{uuid.uuid4().hex}"
    try:
        with temporary.open("xb") as output:
            output.write(content)
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return target


def _generate_artifacts(directory, report):
    from app.reports import (
        scoped_pdf_report,
        scoped_remediation_xlsx,
        scoped_report_html,
        scoped_technical_docx,
    )

    content = {
        "executive_pdf": scoped_pdf_report(report),
        "technical_pdf": scoped_pdf_report(report, technical=True),
        "technical_docx": scoped_technical_docx(report),
        "remediation_tracker": scoped_remediation_xlsx(report),
    }
    for key, body in content.items():
        filename, _ = _ARTIFACTS[key]
        _write_artifact(directory, filename, body)
    _write_artifact(
        directory,
        "product_reporting_preview.html",
        scoped_report_html(report).encode("utf-8"),
    )
    return [
        {
            "key": key,
            "filename": _ARTIFACTS[key][0],
            "media_type": _ARTIFACTS[key][1],
            "ready": True,
            "download_url": f"reports/download/{key}",
        }
        for key in _ARTIFACTS
    ]


@router.post(
    "/api/v1/scoped/runs/{customer}/{provider}/{tenant}/{subscription}/{run_id}/reports/preview"
)
def generate_scoped_preview(
    customer: str,
    provider: str,
    tenant: str,
    subscription: str,
    run_id: str,
    authorization: str | None = Header(default=None),
):
    scope = (customer, provider, tenant, subscription, run_id)
    try:
        principal, root, directory = _authorized_scope(authorization, "CloudOpt.Execute", scope)
        manifest = directory / "manifest.json"
        if manifest.is_symlink() or not manifest.is_file():
            raise FileNotFoundError("Run manifest unavailable")
        from .assessment_reporting import build
        from .product_view import product_view

        handoff = build(root, manifest)
        manifest_data = json.loads(manifest.read_text(encoding="utf-8-sig"))
        product = product_view(
            principal,
            os.getenv("CLOUDOPT_AUTHZ_GRANTS", ""),
            root,
            *scope,
        )
        report_data = _report_payload(scope, manifest_data, product)
        artifacts = _generate_artifacts(directory, report_data)
        return {
            "run_id": run_id,
            "status": handoff.get("customer_report_readiness", "UNKNOWN"),
            "preview_available": (directory / "product_reporting_preview.html").is_file(),
            "certified_report": False,
            "billing_reconciled": False,
            "savings_verified": False,
            "artifacts": artifacts,
        }
    except AuthenticationError:
        raise HTTPException(status_code=401, detail="Authentication required")
    except AuthorizationError:
        raise HTTPException(status_code=403, detail="Not authorized to generate this run's report")
    except ConfigurationError:
        raise HTTPException(status_code=503, detail="Authorization or CloudOpt root not configured")
    except (FileNotFoundError, PermissionError):
        raise HTTPException(status_code=404, detail="Scoped reporting inputs unavailable")
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail="Scoped reporting inputs are incomplete") from exc


@router.get(
    "/api/v1/scoped/runs/{customer}/{provider}/{tenant}/{subscription}/{run_id}/reports/preview",
    response_class=HTMLResponse,
)
def read_scoped_preview(
    customer: str,
    provider: str,
    tenant: str,
    subscription: str,
    run_id: str,
    authorization: str | None = Header(default=None),
):
    scope = (customer, provider, tenant, subscription, run_id)
    try:
        _, _, directory = _authorized_scope(authorization, "CloudOpt.Read", scope)
        preview = directory / "product_reporting_preview.html"
        if preview.is_symlink() or not preview.is_file() or not preview.resolve().is_relative_to(directory):
            raise FileNotFoundError("Scoped report preview unavailable")
        return HTMLResponse(
            preview.read_text(encoding="utf-8"),
            headers={
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'self'",
                "X-Content-Type-Options": "nosniff",
            },
        )
    except AuthenticationError:
        raise HTTPException(status_code=401, detail="Authentication required")
    except AuthorizationError:
        raise HTTPException(status_code=403, detail="Not authorized to read this run's report")
    except ConfigurationError:
        raise HTTPException(status_code=503, detail="Authorization or CloudOpt root not configured")
    except (FileNotFoundError, PermissionError):
        raise HTTPException(status_code=404, detail="Scoped report preview unavailable")


@router.get(
    "/api/v1/scoped/runs/{customer}/{provider}/{tenant}/{subscription}/{run_id}/reports/download/{artifact}"
)
def download_scoped_report(
    customer: str,
    provider: str,
    tenant: str,
    subscription: str,
    run_id: str,
    artifact: str,
    authorization: str | None = Header(default=None),
):
    scope = (customer, provider, tenant, subscription, run_id)
    try:
        _, _, directory = _authorized_scope(authorization, "CloudOpt.Read", scope)
        if artifact not in _ARTIFACTS:
            raise HTTPException(status_code=404, detail="Scoped report artifact unavailable")
        filename, media_type = _ARTIFACTS[artifact]
        path = directory / filename
        if (
            path.is_symlink()
            or not path.is_file()
            or not path.resolve().is_relative_to(directory)
        ):
            raise FileNotFoundError("Scoped report artifact unavailable")
        return FileResponse(
            path,
            media_type=media_type,
            filename=filename,
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )
    except AuthenticationError:
        raise HTTPException(status_code=401, detail="Authentication required")
    except AuthorizationError:
        raise HTTPException(status_code=403, detail="Not authorized to read this run's report")
    except ConfigurationError:
        raise HTTPException(status_code=503, detail="Authorization or CloudOpt root not configured")
    except (FileNotFoundError, PermissionError):
        raise HTTPException(status_code=404, detail="Scoped report artifact unavailable")
