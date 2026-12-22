"""Authorized, read-only assessment plan. Never executes the frozen Assessment."""
import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Header, HTTPException
from pathlib import Path
from pydantic import BaseModel, Field
from .authz import validate_bearer, authorize, authorize_run_access, authorize_run_creation, AuthenticationError, AuthorizationError, ConfigurationError
from .execution_foundation import create as create_run

router=APIRouter(tags=['CloudOpt assessment planning'])
DOMAINS={'azure':{'security','compliance','finops','infrastructure','performance','resilience','governance','sustainability'},'m365':{'security','compliance','finops','governance','licensing'},'aws':{'security','compliance','finops','infrastructure','performance','resilience','governance','sustainability'},'gcp':{'security','compliance','finops','infrastructure','performance','resilience','governance','sustainability'}}
DEPTH={'quick','standard','deep','custom'}

class RunCreateRequest(BaseModel):
    customer:str
    provider:str
    tenant:str
    subscription:str
    workloads:list[str]=Field(default_factory=lambda:['assessment','finops'])

def plan_for_scope(principal,grants,customer,provider,tenant,subscription,run_id,assessment_type,depth,domains,root=None):
    if root:
        authorize_run_access(principal,grants,root,customer,provider,tenant,subscription,run_id)
    else:
        authorize(principal,grants,customer,provider,tenant,subscription,run_id)
    allowed=DOMAINS.get(provider)
    if allowed is None or depth not in DEPTH:raise ValueError('Unsupported provider or depth')
    if assessment_type=='comprehensive':selected=sorted(allowed)
    elif depth=='custom':selected=sorted(set(domains))
    else:selected=[assessment_type]
    if not selected or any(d not in allowed for d in selected):raise ValueError('Unsupported assessment domains')
    return {'customer':customer,'provider':provider,'tenant':tenant,'subscription':subscription,'run_id':run_id,'assessment_type':assessment_type,'depth':depth,'domains':selected,'status':'AUTHORIZED_PLAN_ONLY','execution_enabled':False,'assessment_executed':False,'savings_verified':False,'message':'Authorized selection verified. Existing assessment orchestration not yet connected.'}

@router.post('/api/v1/scoped/assessment-plan')
def assessment_plan(payload:dict,authorization:str|None=Header(default=None)):
    try:
        principal=validate_bearer(authorization,os.getenv('CLOUDOPT_IDENTITY_TENANT',''),os.getenv('CLOUDOPT_API_AUDIENCE',''))
        required=('customer','provider','tenant','subscription','run_id','assessment_type','depth')
        if any(not isinstance(payload.get(k),str) or not payload[k] for k in required):raise ValueError('Missing scope')
        domains=payload.get('domains',[])
        if not isinstance(domains,list) or any(not isinstance(d,str) for d in domains):raise ValueError('Invalid domains')
        return plan_for_scope(principal,os.getenv('CLOUDOPT_AUTHZ_GRANTS',''),*(payload[k] for k in required[:5]),payload['assessment_type'],payload['depth'],domains,os.getenv('CLOUDOPT_ROOT',''))
    except AuthenticationError:raise HTTPException(401,'Authentication required')
    except AuthorizationError:raise HTTPException(403,'Not authorized for this assessment run')
    except ConfigurationError:raise HTTPException(503,'Authorization not configured')
    except ValueError as exc:raise HTTPException(422,str(exc))

@router.post('/api/v1/scoped/runs',status_code=201)
def create_scoped_run(payload:RunCreateRequest,authorization:str|None=Header(default=None)):
    try:
        principal=validate_bearer(authorization,os.getenv('CLOUDOPT_IDENTITY_TENANT',''),os.getenv('CLOUDOPT_API_AUDIENCE',''))
        root=os.getenv('CLOUDOPT_ROOT','')
        if not root or not Path(root).is_dir():raise ConfigurationError('CloudOpt root unavailable')
        grants=os.getenv('CLOUDOPT_AUTHZ_GRANTS','')
        authorize_run_creation(principal,grants,payload.customer,payload.provider,payload.tenant,payload.subscription)
        _,manifest=create_run(root,payload.customer,payload.provider,payload.tenant,payload.subscription,payload.workloads,created_by=principal)
        return {key:manifest[key] for key in ('schema','run_id','customer_key','provider','tenant_key','subscription_key','state','evidence_state','financial_state','requested_engines')}
    except AuthenticationError:raise HTTPException(401,'Authentication required')
    except AuthorizationError:raise HTTPException(403,'Not authorized to create a run for this customer scope')
    except ConfigurationError:raise HTTPException(503,'Authorization or CloudOpt root not configured')
    except ValueError as exc:raise HTTPException(422,str(exc))
    except OSError as exc:raise HTTPException(409,'Could not create an isolated run workspace') from exc


def _write_manifest(path:Path,manifest:dict):
    temporary=path.with_name(f'.{uuid.uuid4().hex}')
    try:
        with temporary.open('x',encoding='utf-8') as stream:json.dump(manifest,stream,indent=2)
        os.replace(temporary,path)
    finally:
        if temporary.exists():temporary.unlink()


def _worker_environment(data_root:Path)->dict[str,str]:
    required=('PATH','SYSTEMROOT','WINDIR','TEMP','TMP','PATHEXT')
    environment={name:os.environ[name] for name in required if name in os.environ}
    environment['CLOUDOPT_DATA_ROOT']=str(data_root)
    return environment


@router.post('/api/v1/scoped/runs/{customer}/{provider}/{tenant}/{subscription}/{run_id}/execute')
def execute_scoped_run(customer:str,provider:str,tenant:str,subscription:str,run_id:str,authorization:str|None=Header(default=None)):
    lock_fd=None
    lock_path=None
    manifest_path=None
    manifest=None
    try:
        principal=validate_bearer(authorization,os.getenv('CLOUDOPT_IDENTITY_TENANT',''),os.getenv('CLOUDOPT_API_AUDIENCE',''))
        root=os.getenv('CLOUDOPT_ROOT','')
        if not root or not Path(root).is_dir():raise ConfigurationError('CloudOpt root unavailable')
        grants=os.getenv('CLOUDOPT_AUTHZ_GRANTS','')
        authorize_run_access(principal,grants,root,customer,provider,tenant,subscription,run_id,'CloudOpt.Execute')
        if provider!='azure':raise ValueError('This execution adapter supports Azure only')

        from app.cloudopt_connections.azure import _token, connection_status, principal_session
        session_id=principal_session(principal.tenant_id,principal.object_id)
        status=connection_status(session_id)
        if not status.get('connected'):raise HTTPException(status_code=409,detail='Azure connection unavailable for this principal')
        visible=[
            item for item in status.get('subscriptions') or []
            if str(item.get('subscription_id','')).lower()==subscription.lower()
            and str(item.get('tenant_id','')).lower()==tenant.lower()
        ]
        token=_token(session_id,minimum_ttl_seconds=900)
        if token and str(token.get('tenant_id') or '').lower()!=tenant.lower():
            raise HTTPException(status_code=409,detail='Azure connection tenant does not match authorized run')
        if not visible or not token:raise HTTPException(status_code=409,detail='Authorized Azure subscription is not visible to this connection')

        scope=(customer,provider,tenant,subscription,run_id)
        base=Path(root).resolve()/'backend'/'data'/'cloudopt_customers'
        run_directory=base.joinpath(*scope)
        if any(part.is_symlink() for part in (base,*base.parents,run_directory,*run_directory.parents)):
            raise HTTPException(status_code=404,detail='Scoped run workspace unavailable')
        run_directory=run_directory.resolve()
        if not run_directory.is_relative_to(base.resolve()):
            raise HTTPException(status_code=404,detail='Scoped run workspace unavailable')
        manifest_path=run_directory/'manifest.json'
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise HTTPException(status_code=404,detail='Scoped run manifest unavailable')
        manifest=json.loads(manifest_path.read_text(encoding='utf-8-sig'))
        if tuple(manifest.get(key) for key in ('customer_key','provider','tenant_key','subscription_key','run_id'))!=scope:
            raise HTTPException(status_code=404,detail='Scoped run manifest mismatch')
        if manifest.get('state')!='CREATED_NOT_EXECUTED':
            raise HTTPException(status_code=409,detail='Run is not available for execution')

        lock_path=run_directory/'.execution.lock'
        try:
            lock_fd=os.open(lock_path,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
        except FileExistsError as exc:
            raise HTTPException(status_code=409,detail='Run execution is already in progress') from exc

        engine_data_root=run_directory/'engine-data'
        if engine_data_root.exists():
            raise HTTPException(status_code=409,detail='Run workspace already contains engine data')
        manifest['state']='EXECUTING'
        manifest['execution_started_utc']=datetime.now(timezone.utc).isoformat()
        _write_manifest(manifest_path,manifest)
        request={
            'scope':{'customer':customer,'provider':provider,'tenant':tenant,'subscription':subscription,'run_id':run_id},
            'session_id':session_id,
            'access_token':token['access_token'],
            'expires_at':int(token.get('expires_at') or 0),
            'azure_tenant_id':str(token.get('tenant_id') or ''),
        }
        backend_root=Path(__file__).resolve().parents[2]
        completed=subprocess.run(
            [sys.executable,'-m','app.cloudopt_execution.azure_worker',str(run_directory)],
            input=json.dumps(request),
            text=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=backend_root,
            env=_worker_environment(engine_data_root),
            timeout=1800,
            check=False,
        )
        if completed.returncode!=0:raise RuntimeError('Azure worker failed')
        result_path=run_directory/'azure_live_result.json'
        if result_path.is_symlink() or not result_path.is_file():raise RuntimeError('Azure worker result unavailable')
        result=json.loads(result_path.read_text(encoding='utf-8-sig'))
        if (result.get('run_id')!=run_id
            or str(result.get('tenant_id') or '').lower()!=tenant.lower()
            or str(result.get('subscription_id') or '').lower()!=subscription.lower()):
            raise RuntimeError('Azure worker result scope mismatch')
        manifest.update({
            # EXECUTED means the worker returned a valid scoped result, not that
            # assessment evidence or savings have passed quality gates.
            'state':'EXECUTED',
            'evidence_state':result.get('collection_state','UNKNOWN'),
            'assessment_state':result.get('assessment_state','UNKNOWN'),
            'integrity_state':result.get('integrity_state'),
            'finops_state':result.get('finops_state','UNKNOWN'),
            'financial_state':'NOT_VERIFIED',
            'assessment_quality_state':result.get('assessment_state') or 'UNKNOWN',
            'evidence_complete':bool(result.get('collection_state')=='COLLECTED' and result.get('reconciled') is True),
            'assessment_mutated':False,
            'execution_completed_utc':datetime.now(timezone.utc).isoformat(),
            'execution_result_file':'azure_live_result.json',
        })
        _write_manifest(manifest_path,manifest)
        return {key:manifest.get(key) for key in ('schema','run_id','customer_key','provider','tenant_key','subscription_key','state','evidence_state','assessment_state','integrity_state','finops_state','financial_state')}
    except AuthenticationError:raise HTTPException(status_code=401,detail='Authentication required')
    except AuthorizationError:raise HTTPException(status_code=403,detail='Not authorized to execute this run')
    except ConfigurationError:raise HTTPException(status_code=503,detail='Authorization or CloudOpt root not configured')
    except ValueError as exc:raise HTTPException(status_code=422,detail=str(exc))
    except subprocess.TimeoutExpired as exc:
        if manifest is not None and manifest_path is not None:
            manifest.update(state='EXECUTION_FAILED',execution_error_code='WORKER_TIMEOUT',execution_completed_utc=datetime.now(timezone.utc).isoformat())
            _write_manifest(manifest_path,manifest)
        raise HTTPException(status_code=504,detail='Scoped Azure execution timed out; create a new run to retry') from exc
    except (OSError,RuntimeError,json.JSONDecodeError) as exc:
        if manifest is not None and manifest_path is not None:
            manifest.update(state='EXECUTION_FAILED',execution_error_code='WORKER_FAILED',execution_completed_utc=datetime.now(timezone.utc).isoformat())
            _write_manifest(manifest_path,manifest)
        raise HTTPException(status_code=502,detail='Scoped Azure execution failed; create a new run to retry') from exc
    finally:
        if lock_fd is not None:os.close(lock_fd)
        if lock_path is not None and lock_path.exists():lock_path.unlink()
