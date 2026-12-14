from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import RedirectResponse

from .models import AuthorizationRequest, AuthorizationStatus, ReadinessUpdate, TenantAuthorization
from .store import consume_state, create_state, load_authorization, load_config, save_authorization

router = APIRouter(prefix="/api/m365/consent", tags=["Microsoft 365 Consent"])

REQUIRED_WORKLOADS=["graph","exchange","sharepoint","teams"]
PERMISSIONS_DISCLOSURE=[
 {"capability":"Core assessment","purpose":"Read directory, policy and tenant configuration evidence.","admin_consent":True},
 {"capability":"Exchange","purpose":"Read Exchange Online and mail-security configuration.","admin_consent":True},
 {"capability":"SharePoint","purpose":"Read tenant sharing, access and governance configuration.","admin_consent":True},
 {"capability":"Teams","purpose":"Read Teams policy and tenant configuration.","admin_consent":True},
 {"capability":"Endpoint","purpose":"Read Intune configuration and managed-device evidence when enabled.","admin_consent":True},
 {"capability":"Defender","purpose":"Read security alert, incident and exposure evidence when enabled.","admin_consent":True},
 {"capability":"Reporting","purpose":"Read Microsoft 365 and Copilot usage reports when enabled.","admin_consent":True},
]


def _status(auth):
    blockers=[]
    if not auth or auth.consent_state!="AUTHORIZED": blockers.append("Customer tenant admin consent has not been verified.")
    if auth:
        for w in REQUIRED_WORKLOADS:
            if auth.workload_readiness.get(w)!="READY": blockers.append(f"Required workload is not ready: {w}")
        if not auth.credential_reference: blockers.append("Unattended credential reference is not configured.")
    return AuthorizationStatus(authorization=auth,can_run_assessment=not blockers,blockers=blockers,required_workloads=REQUIRED_WORKLOADS,permissions_disclosure=PERMISSIONS_DISCLOSURE)

@router.post("/authorize")
def authorize(req: AuthorizationRequest):
    cfg=load_config()
    state=create_state(req.model_dump(), cfg.state_ttl_minutes)
    query=urlencode({"client_id":cfg.client_id,"scope":cfg.scope,"redirect_uri":cfg.redirect_uri,"state":state})
    url=f"{cfg.authority_host.rstrip('/')}/{req.tenant_id}/v2.0/adminconsent?{query}"
    existing=load_authorization(req.customer_id, req.tenant_id)
    auth=existing or TenantAuthorization(customer_id=req.customer_id,tenant_id=req.tenant_id,tenant_domain=req.tenant_domain,application_client_id=cfg.client_id)
    auth.consent_state="PENDING"; save_authorization(auth)
    return {"authorization_url":url,"state_expires_minutes":cfg.state_ttl_minutes,"permissions_disclosure":PERMISSIONS_DISCLOSURE}

@router.get("/callback")
def callback(
    tenant: str=Query(default=""),
    admin_consent: str=Query(default="False"),
    state: str=Query(...),
    error: str|None=None,
    error_description: str|None=None,
):
    try: pending=consume_state(state)
    except ValueError as exc: raise HTTPException(400,str(exc))
    expected=str(pending["tenant_id"])
    if error or admin_consent.lower()!="true":
        cfg=load_config(); auth=load_authorization(pending["customer_id"],expected) or TenantAuthorization(customer_id=pending["customer_id"],tenant_id=expected,tenant_domain=pending.get("tenant_domain"),application_client_id=cfg.client_id)
        auth.consent_state="FAILED"; auth.notes.append(error_description or error or "Admin consent was not granted."); save_authorization(auth)
        return RedirectResponse(url=f"{pending.get('return_path','/')}?m365_consent=failed",status_code=302)
    if tenant.lower()!=expected.lower(): raise HTTPException(400,"Returned tenant does not match the requested tenant")
    cfg=load_config(); auth=load_authorization(pending["customer_id"],expected) or TenantAuthorization(customer_id=pending["customer_id"],tenant_id=expected,tenant_domain=pending.get("tenant_domain"),application_client_id=cfg.client_id)
    now=datetime.now(timezone.utc); auth.consent_state="AUTHORIZED"; auth.consented_at=now; auth.consent_verified_at=now; save_authorization(auth)
    return RedirectResponse(url=f"{pending.get('return_path','/')}?m365_consent=authorized",status_code=302)

@router.get("/status", response_model=AuthorizationStatus)
def status(customer_id: str, tenant_id: str): return _status(load_authorization(customer_id,tenant_id))

@router.post("/readiness", response_model=AuthorizationStatus)
def readiness(customer_id: str, tenant_id: str, update: ReadinessUpdate):
    auth=load_authorization(customer_id,tenant_id)
    if not auth: raise HTTPException(404,"Tenant authorization record not found")
    auth.workload_readiness=update.workload_readiness; auth.credential_reference=update.credential_reference; auth.notes.extend(update.notes); auth.last_connection_test=datetime.now(timezone.utc)
    save_authorization(auth); return _status(auth)

@router.post("/revoke", response_model=AuthorizationStatus)
def revoke(customer_id: str, tenant_id: str):
    auth=load_authorization(customer_id,tenant_id)
    if not auth: raise HTTPException(404,"Tenant authorization record not found")
    auth.consent_state="REVOKED"; auth.workload_readiness={}; auth.credential_reference=None; save_authorization(auth); return _status(auth)


def require_assessment_authorization(customer_id: str, tenant_id: str) -> TenantAuthorization:
    auth=load_authorization(customer_id, tenant_id); result=_status(auth)
    if not result.can_run_assessment: raise RuntimeError("M365 assessment authorization blocked: " + "; ".join(result.blockers))
    return auth
