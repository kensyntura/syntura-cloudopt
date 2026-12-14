"""Authorized, read-only assessment plan. Never executes the frozen Assessment."""
import os
from fastapi import APIRouter, Header, HTTPException
from .authz import validate_bearer, authorize, AuthenticationError, AuthorizationError, ConfigurationError

router=APIRouter(tags=['CloudOpt assessment planning'])
DOMAINS={'azure':{'security','compliance','finops','infrastructure','performance','resilience','governance','sustainability'},'m365':{'security','compliance','finops','governance','licensing'},'aws':{'security','compliance','finops','infrastructure','performance','resilience','governance','sustainability'},'gcp':{'security','compliance','finops','infrastructure','performance','resilience','governance','sustainability'}}
DEPTH={'quick','standard','deep','custom'}

def plan_for_scope(principal,grants,customer,provider,tenant,subscription,run_id,assessment_type,depth,domains):
    authorize(principal,grants,customer,provider,tenant,subscription,run_id)
    allowed=DOMAINS.get(provider)
    if allowed is None or depth not in DEPTH:raise ValueError('Unsupported provider or depth')
    if assessment_type=='comprehensive':selected=sorted(allowed)
    elif depth=='custom':selected=sorted(set(domains))
    else:selected=[assessment_type]
    if not selected or any(d not in allowed for d in selected):raise ValueError('Unsupported assessment domains')
    return {'customer':customer,'provider':provider,'tenant':tenant,'subscription':subscription,'run_id':run_id,'assessment_type':assessment_type,'depth':depth,'domains':selected,'state':'AUTHORIZED_PLAN_ONLY','execution_enabled':False,'assessment_executed':False,'savings_verified':False,'message':'Authorized selection verified. Existing assessment orchestration not yet connected.'}

@router.post('/api/v1/scoped/assessment-plan')
def assessment_plan(payload:dict,authorization:str|None=Header(default=None)):
    try:
        principal=validate_bearer(authorization,os.getenv('CLOUDOPT_IDENTITY_TENANT',''),os.getenv('CLOUDOPT_API_AUDIENCE',''))
        required=('customer','provider','tenant','subscription','run_id','assessment_type','depth')
        if any(not isinstance(payload.get(k),str) or not payload[k] for k in required):raise ValueError('Missing scope')
        domains=payload.get('domains',[])
        if not isinstance(domains,list) or any(not isinstance(d,str) for d in domains):raise ValueError('Invalid domains')
        return plan_for_scope(principal,os.getenv('CLOUDOPT_AUTHZ_GRANTS',''),*(payload[k] for k in required[:5]),payload['assessment_type'],payload['depth'],domains)
    except AuthenticationError:raise HTTPException(401,'Authentication required')
    except AuthorizationError:raise HTTPException(403,'Not authorized for this assessment run')
    except ConfigurationError:raise HTTPException(503,'Authorization not configured')
    except ValueError as exc:raise HTTPException(422,str(exc))
