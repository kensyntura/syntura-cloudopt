from __future__ import annotations
import json, uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.cloudopt_connections.azure import connection_status
from app.azure_provider.live_collector import collect_live
from app.azure_provider.live_dynamic_pipeline import run_live_dynamic_pipeline
from app.azure_reporting.router import generate_reports

router=APIRouter(prefix='/api/azure/customer-workflow',tags=['Azure Customer Workflow'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';ROOT=DATA/'azure_customer_workflow';CUSTOMERS=ROOT/'customers.json';ENVIRONMENTS=ROOT/'environments.json';ASSESSMENTS=ROOT/'assessments.json'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default):
 if not p.exists():return default
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
class CustomerIn(BaseModel):name:str;reference:str|None=None;primary_contact:str|None=None;region:str|None=None;notes:str|None=None
class EnvironmentIn(BaseModel):customer_id:str;name:str;provider:str='azure';description:str|None=None
class AssessmentIn(BaseModel):environment_id:str;subscription_ids:list[str];frameworks:list[str]=[];objectives:list[str]=['Security','Governance','Reliability','Operational Excellence','Cost Optimization','Data Protection']
@router.get('/customers')
def customers():return {'customers':read(CUSTOMERS,[])}
@router.post('/customers')
def create_customer(v:CustomerIn):
 rows=read(CUSTOMERS,[]);x={'customer_id':'CUS-'+uuid.uuid4().hex[:10].upper(),'created_at':now(),**v.model_dump()};rows.append(x);write(CUSTOMERS,rows);return x
@router.get('/environments')
def environments(customer_id:str|None=None):
 rows=read(ENVIRONMENTS,[]);return {'environments':[x for x in rows if not customer_id or x.get('customer_id')==customer_id]}
@router.post('/environments')
def create_environment(v:EnvironmentIn):
 if v.provider.lower()!='azure':raise HTTPException(409,'Customer-Ready Build currently supports Azure environments only.')
 rows=read(ENVIRONMENTS,[]);x={'environment_id':'ENV-'+uuid.uuid4().hex[:10].upper(),'created_at':now(),'state':'NOT_CONNECTED',**v.model_dump()};rows.append(x);write(ENVIRONMENTS,rows);return x
@router.get('/preflight')
def preflight(environment_id:str):
 env=next((x for x in read(ENVIRONMENTS,[]) if x.get('environment_id')==environment_id),None)
 if not env:raise HTTPException(404,'Environment not found.')
 c=connection_status();return {'environment':env,'connection':{'state':c.get('state'),'connected':c.get('connected'),'tenant_id':c.get('tenant_id'),'subscriptions':c.get('subscriptions')or[]},'permission_domains':c.get('permissions')or[],'can_run':bool(c.get('connected') and c.get('subscriptions'))}
@router.post('/assessments/run')
def run_assessment(v:AssessmentIn):
 env=next((x for x in read(ENVIRONMENTS,[]) if x.get('environment_id')==v.environment_id),None)
 if not env:raise HTTPException(404,'Environment not found.')
 c=connection_status();visible={x.get('subscription_id') for x in c.get('subscriptions')or[]};bad=[x for x in v.subscription_ids if x not in visible]
 if not c.get('connected'):raise HTTPException(409,'Azure is not connected. Connect Microsoft Azure before running an assessment.')
 if bad:raise HTTPException(409,f'Subscriptions are not visible to the connected account: {bad}')
 stages=[]
 def stage(name,state='PASS',detail=None):stages.append({'name':name,'state':state,'detail':detail or {}})
 stage('connection',detail={'tenant_id':c.get('tenant_id')});stage('scope',detail={'subscriptions':v.subscription_ids,'frameworks':v.frameworks,'objectives':v.objectives})
 live=collect_live(v.subscription_ids,promote=True);stage('collection',live.get('state'),{'run_id':live.get('run_id'),'domains':live.get('domains')})
 if live.get('state')!='COLLECTED':
  record={'workflow_run_id':'AZWF-'+uuid.uuid4().hex[:12],'environment_id':v.environment_id,'created_at':now(),'state':'COLLECTION_INCOMPLETE','stages':stages};rows=read(ASSESSMENTS,[]);rows.append(record);write(ASSESSMENTS,rows);return record
 stage('canonical_evidence',detail={'run_id':live.get('run_id')});result=run_live_dynamic_pipeline(persist=True);stage('dynamic_assessment',detail={'run_id':result.get('assessment_run',{}).get('run_id'),'reconciled':result.get('reconciled')})
 record={'workflow_run_id':'AZWF-'+uuid.uuid4().hex[:12].upper(),'environment_id':v.environment_id,'created_at':now(),'state':result.get('assessment_run',{}).get('state'),'assessment_run_id':result.get('assessment_run',{}).get('run_id'),'evidence_run_id':result.get('source_run_id'),'stages':stages,'summary':result.get('assessment_run')};rows=read(ASSESSMENTS,[]);rows.append(record);write(ASSESSMENTS,rows);return record
@router.get('/assessments/history')
def history(environment_id:str):return {'assessments':[x for x in read(ASSESSMENTS,[]) if x.get('environment_id')==environment_id]}
@router.post('/reports/generate')
def reports():return generate_reports()
