from __future__ import annotations

import os
from urllib.parse import urlencode

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import RedirectResponse

from .azure import begin_authorization, complete_authorization, connection_status, disconnect, principal_session, subscriptions
from app.cloudopt_execution.authz import (
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    Principal,
    authorize_run_creation,
    validate_bearer,
)

router = APIRouter(prefix="/api/connections/azure", tags=["CloudOpt Azure Connection"])
scoped_router = APIRouter(prefix="/api/v1/scoped/azure", tags=["CloudOpt scoped Azure connection"])


@router.get("/status")
def status():
    return connection_status()


@router.get("/authorize")
def authorize():
    try:
        return RedirectResponse(begin_authorization(), status_code=302)
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/callback")
def callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
):
    frontend = os.getenv("CLOUDOPT_FRONTEND_URI", "http://localhost:5173").rstrip("/")
    if error:
        return RedirectResponse(f"{frontend}/?azure_connection=error&{urlencode({'detail': error_description or error})}", status_code=302)
    if not code or not state:
        raise HTTPException(status_code=400, detail="Azure callback did not contain code and state.")
    try:
        complete_authorization(code, state)
    except Exception as exc:
        return RedirectResponse(f"{frontend}/?azure_connection=error&{urlencode({'detail': str(exc)})}", status_code=302)
    return RedirectResponse(f"{frontend}/?azure_connection=connected", status_code=302)


@router.get("/subscriptions")
def list_subscriptions():
    try:
        return {"subscriptions": subscriptions()}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/disconnect")
def disconnect_azure():
    return disconnect()


def _scoped_principal(authorization: str | None, customer: str, tenant: str, subscription: str) -> Principal:
    principal = validate_bearer(
        authorization,
        os.getenv("CLOUDOPT_IDENTITY_TENANT", ""),
        os.getenv("CLOUDOPT_API_AUDIENCE", ""),
    )
    authorize_run_creation(
        principal,
        os.getenv("CLOUDOPT_AUTHZ_GRANTS", ""),
        customer,
        "azure",
        tenant,
        subscription,
    )
    return principal


@scoped_router.get("/{customer}/{tenant}/{subscription}/connection")
def scoped_connection_status(
    customer: str,
    tenant: str,
    subscription: str,
    authorization: str | None = Header(default=None),
):
    try:
        principal = _scoped_principal(authorization, customer, tenant, subscription)
        session_id = principal_session(principal.tenant_id, principal.object_id)
        status = connection_status(session_id)
        subscriptions_for_scope = [
            item
            for item in status.get("subscriptions") or []
            if str(item.get("subscription_id", "")).lower() == subscription.lower()
            and str(item.get("tenant_id", "")).lower() == tenant.lower()
        ]
        connected = bool(status.get("connected") and subscriptions_for_scope)
        return {
            "provider": "azure",
            "state": "CONNECTED" if connected else "SCOPE_NOT_VISIBLE" if status.get("connected") else status.get("state"),
            "connected": connected,
            "tenant_id": tenant if connected else None,
            "subscription": (
                {
                    "subscription_id": subscription,
                    "state": subscriptions_for_scope[0].get("state"),
                }
                if connected
                else None
            ),
            "authorization_url": (
                f"/api/v1/scoped/azure/{customer}/{tenant}/{subscription}/connection/authorize"
                if not connected and status.get("state") != "CONFIGURATION_REQUIRED"
                else None
            ),
            "pkce_required": True,
            "frontend_secret_allowed": False,
        }
    except AuthenticationError:
        raise HTTPException(status_code=401, detail="Authentication required")
    except AuthorizationError:
        raise HTTPException(status_code=403, detail="Not authorized for this Azure scope")
    except ConfigurationError:
        raise HTTPException(status_code=503, detail="CloudOpt authorization not configured")
@scoped_router.get("/{customer}/{tenant}/{subscription}/connection/authorize")
def scoped_authorize_azure(
    customer: str,
    tenant: str,
    subscription: str,
    authorization: str | None = Header(default=None),
):
    try:
        principal = _scoped_principal(authorization, customer, tenant, subscription)
        return {
            "authorization_url": begin_authorization(
                principal_session(principal.tenant_id, principal.object_id)
            )
        }
    except AuthenticationError:
        raise HTTPException(status_code=401, detail="Authentication required")
    except AuthorizationError:
        raise HTTPException(status_code=403, detail="Not authorized for this Azure scope")
    except ConfigurationError:
        raise HTTPException(status_code=503, detail="CloudOpt authorization not configured")
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail="Azure connection configuration unavailable") from exc


@scoped_router.post("/{customer}/{tenant}/{subscription}/connection/disconnect")
def scoped_disconnect_azure(
    customer: str,
    tenant: str,
    subscription: str,
    authorization: str | None = Header(default=None),
):
    try:
        principal = _scoped_principal(authorization, customer, tenant, subscription)
        return disconnect(principal_session(principal.tenant_id, principal.object_id))
    except AuthenticationError:
        raise HTTPException(status_code=401, detail="Authentication required")
    except AuthorizationError:
        raise HTTPException(status_code=403, detail="Not authorized for this Azure scope")
    except ConfigurationError:
        raise HTTPException(status_code=503, detail="CloudOpt authorization not configured")
