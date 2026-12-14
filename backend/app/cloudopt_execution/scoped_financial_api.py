"""Authorized run-scoped import for existing CloudOpt financial engines."""

from __future__ import annotations

import json
import os
import pathlib
import uuid

from fastapi import APIRouter, Header, HTTPException, Request

from .authz import (
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    authorize_run_access,
    validate_bearer,
)

router = APIRouter(tags=["CloudOpt scoped financial evidence"])
_MAX_UPLOAD_BYTES = 25 * 1024 * 1024
_CSV_CONTENT_TYPES = {
    "text/csv",
    "application/csv",
    "application/vnd.ms-excel",
    "application/octet-stream",
}


@router.post(
    "/api/v1/scoped/runs/{customer}/{provider}/{tenant}/{subscription}/{run_id}/financial-evidence"
)
async def import_financial_evidence(
    customer: str,
    provider: str,
    tenant: str,
    subscription: str,
    run_id: str,
    request: Request,
    authorization: str | None = Header(default=None),
):
    source_path: pathlib.Path | None = None
    upload_directory: pathlib.Path | None = None
    upload_directory_created = False
    source_created = False
    try:
        principal = validate_bearer(
            authorization,
            os.getenv("CLOUDOPT_IDENTITY_TENANT", ""),
            os.getenv("CLOUDOPT_API_AUDIENCE", ""),
        )
        root = os.getenv("CLOUDOPT_ROOT", "")
        if not root or not pathlib.Path(root).is_dir():
            raise ConfigurationError("CloudOpt root unavailable")
        grants = os.getenv("CLOUDOPT_AUTHZ_GRANTS", "")
        scope = (customer, provider, tenant, subscription, run_id)
        authorize_run_access(
            principal,
            grants,
            root,
            *scope,
            permission="CloudOpt.Execute",
        )

        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type not in _CSV_CONTENT_TYPES:
            raise HTTPException(status_code=415, detail="Upload a CSV financial export")
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > _MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Financial export exceeds the upload limit")
        content = bytearray()
        async for chunk in request.stream():
            if len(content) + len(chunk) > _MAX_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="Financial export exceeds the upload limit")
            content.extend(chunk)
        if not content:
            raise HTTPException(status_code=400, detail="Financial export is empty")

        base = pathlib.Path(root).resolve() / "backend" / "data" / "cloudopt_customers"
        run_directory = base.joinpath(*scope)
        if any(path.is_symlink() for path in (base, *base.parents, run_directory, *run_directory.parents)):
            raise HTTPException(status_code=404, detail="Scoped run workspace unavailable")
        run_directory = run_directory.resolve()
        if not run_directory.is_relative_to(base.resolve()):
            raise HTTPException(status_code=404, detail="Scoped run workspace unavailable")
        manifest_path = run_directory / "manifest.json"
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise HTTPException(status_code=404, detail="Scoped run manifest unavailable")

        upload_directory = run_directory / ".financial-uploads"
        try:
            upload_directory.mkdir(exist_ok=False)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail="A financial import is already in progress") from exc
        upload_directory_created = True
        source_path = upload_directory / f"{uuid.uuid4().hex}.csv"
        with source_path.open("xb") as source:
            source_created = True
            source.write(content)

        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        if manifest.get("state") != "EXECUTED":
            raise HTTPException(status_code=409, detail="Financial evidence requires a completed run")

        from .financial_analytics import analytics
        from .scoped_financial import execute

        imported = execute(root, manifest_path, source_path)
        analytics_result = None
        if imported.get("schema") == "cloudopt.financial.monthly.v1":
            analytics_result = analytics(root, manifest_path)

        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        manifest.update(
            financial_state="HISTORICAL_UNRECONCILED",
            financial_evidence_state=imported.get("state", "IMPORTED_UNRECONCILED"),
            billing_reconciled=False,
            savings_verified=False,
        )
        temporary = manifest_path.with_name(f".{uuid.uuid4().hex}")
        try:
            with temporary.open("x", encoding="utf-8") as destination:
                json.dump(manifest, destination, indent=2)
            os.replace(temporary, manifest_path)
        finally:
            if temporary.exists():
                temporary.unlink()

        return {
            "run_id": run_id,
            "state": imported.get("state", "IMPORTED_UNRECONCILED"),
            "financial_state": manifest["financial_state"],
            "month_count": analytics_result.get("month_count") if analytics_result else imported.get("month_count"),
            "currency": analytics_result.get("currency") if analytics_result else imported.get("currency"),
            "historical_total": analytics_result.get("historical_total") if analytics_result else None,
            "billing_reconciled": False,
            "savings": None,
        }
    except AuthenticationError:
        raise HTTPException(status_code=401, detail="Authentication required")
    except AuthorizationError:
        raise HTTPException(status_code=403, detail="Not authorized to import evidence for this run")
    except ConfigurationError:
        raise HTTPException(status_code=503, detail="Authorization or CloudOpt root not configured")
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail="Financial export does not match this run scope") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Financial export could not be validated") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=422, detail="Financial export schema or source is unsupported") from exc
    finally:
        if source_created and source_path is not None and source_path.exists():
            source_path.unlink()
        if upload_directory_created and upload_directory is not None and upload_directory.exists():
            upload_directory.rmdir()
