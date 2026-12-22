"""Fail-closed pending Azure customer registration. No authorization grants or provisioning."""
import json,os,re,uuid
from pathlib import Path
from datetime import datetime,timezone
from fastapi import APIRouter,Header,HTTPException
from pydantic import BaseModel,ConfigDict,Field
from app.cloudopt_execution.authz import validate_bearer,AuthenticationError,AuthorizationError,ConfigurationError

router=APIRouter(prefix='/api/v1/scoped/onboarding',tags=['CloudOpt pending customer registration'])
GUID=re.compile(r'^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$')
SEG=re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$')
class PendingRegistration(BaseModel):
    model_config=ConfigDict(extra='forbid')
    customer:str=Field(min_length=1,max_length=128)
    display_name:str=Field(min_length=1,max_length=160)
    tenant:str

def _admin(authorization):
    try:
        principal=validate_bearer(authorization,os.getenv('CLOUDOPT_IDENTITY_TENANT',''),os.getenv('CLOUDOPT_API_AUDIENCE',''))
    except AuthenticationError as exc:raise HTTPException(401,'Authentication required') from exc
    except (ConfigurationError,) as exc:raise HTTPException(503,'CloudOpt identity not configured') from exc
    except AuthorizationError as exc:raise HTTPException(403,'Forbidden') from exc
    admins={x.strip().lower() for x in os.getenv('CLOUDOPT_ONBOARDING_ADMIN_OIDS','').split(',') if x.strip()}
    if not admins or principal.object_id.lower() not in admins or 'CloudOpt.Execute' not in principal.permissions:
        raise HTTPException(403,'Onboarding administrator approval required')
    return principal

@router.post('/register',status_code=202)
def register_pending(request:PendingRegistration,authorization:str|None=Header(default=None)):
    principal=_admin(authorization)
    if not SEG.fullmatch(request.customer) or not GUID.fullmatch(request.tenant):
        raise HTTPException(422,'Invalid customer key or Azure tenant ID')
    root=os.getenv('CLOUDOPT_ROOT','')
    if not root or not Path(root).is_dir():raise HTTPException(503,'CloudOpt root not configured')
    directory=Path(root).resolve()/'backend'/'config'/'onboarding_pending'
    if directory.is_symlink():raise HTTPException(409,'Unsafe registration directory')
    directory.mkdir(parents=True,exist_ok=True)
    if any(part.is_symlink() for part in (directory,*directory.parents)):
        raise HTTPException(409,'Unsafe registration path')
    # A pending record is never a customer authorization grant.
    registration_id=uuid.uuid4().hex
    record={'schema':'cloudopt.pending-customer.v1','registration_id':registration_id,
        'customer':request.customer,'display_name':request.display_name.strip(),
        'tenant':request.tenant.lower(),'state':'PENDING_ADMIN_VERIFICATION',
        'created_utc':datetime.now(timezone.utc).isoformat(),
        'requested_by_tenant':principal.tenant_id,'requested_by_oid':principal.object_id,
        'consent_verified':False,'rbac_verified':False,'identity_binding_verified':False,
        'authorization_granted':False}
    destination=directory/(registration_id+'.json')
    with destination.open('x',encoding='utf-8') as handle:json.dump(record,handle,indent=2)
    return {'registration_id':registration_id,'customer':request.customer,'tenant':request.tenant.lower(),
            'state':'PENDING_ADMIN_VERIFICATION','authorization_granted':False,
            'next':'Verify external Azure identity, consent, RBAC and exact scope before approval'}
