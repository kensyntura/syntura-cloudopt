"""Build 8.3.14 controlled onboarding API, read-only in effect.

Provisioning, consent changes and RBAC mutation deliberately unavailable.
The existing platform Entra JWT validator and exact customer scope grants are reused.
"""
import os
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict
from .authz import (validate_bearer, has_scope_grant, SCOPE_SEGMENT,
                    AuthenticationError, AuthorizationError, ConfigurationError)

router = APIRouter(prefix='/api/v1/scoped/onboarding', tags=['CloudOpt Azure onboarding'])

class ScopeRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    customer: str
    tenant: str
    subscription: str

def _check(authorization, customer, tenant, subscription):
    for value in (customer,tenant,subscription):
        if not isinstance(value,str) or not SCOPE_SEGMENT.fullmatch(value):
            raise HTTPException(422, 'Invalid scope segment')
    try:
        principal=validate_bearer(authorization,
            os.getenv('CLOUDOPT_IDENTITY_TENANT',''),os.getenv('CLOUDOPT_API_AUDIENCE',''))
        if 'CloudOpt.Read' not in principal.permissions:
            raise AuthorizationError('Read permission required')
        if not has_scope_grant(principal,os.getenv('CLOUDOPT_AUTHZ_GRANTS',''),
                               customer,'azure',tenant,subscription,'CloudOpt.Read'):
            raise AuthorizationError('Customer scope not authorized')
        return principal
    except AuthenticationError as exc:
        raise HTTPException(401,'Authentication required') from exc
    except AuthorizationError as exc:
        raise HTTPException(403,'Not authorized for customer scope') from exc
    except ConfigurationError as exc:
        raise HTTPException(503,'Authorization not configured') from exc

@router.get('/{customer}/{tenant}/{subscription}/status')
def status(customer:str,tenant:str,subscription:str,authorization:str|None=Header(default=None)):
    _check(authorization,customer,tenant,subscription)
    return {'customer':customer,'tenant':tenant,'subscription':subscription,
            'state':'PENDING_VERIFICATION','assessment_ready':False,
            'provisioning_enabled':False,
            'reason':'Live administrator approval, Graph consent, Azure RBAC and credential verification not connected'}

@router.post('/plan')
def plan(request:ScopeRequest,authorization:str|None=Header(default=None)):
    _check(authorization,request.customer,request.tenant,request.subscription)
    return {'customer':request.customer,'tenant':request.tenant,'subscription':request.subscription,
            'state':'PLAN_BLOCKED','assessment_ready':False,'provisioning_enabled':False,
            'next':'Verified administrator approval and capability-specific permission manifest required'}
