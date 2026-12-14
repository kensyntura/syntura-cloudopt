from __future__ import annotations
import json, uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router=APIRouter(prefix='/api/azure/product-experience',tags=['Azure Product Experience'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';ROOT=DATA/'azure_product_experience';REMEDIATION=ROOT/'remediation.json'
def read(p,default=None):
 if not p.exists():return {} if default is None else default
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def now():return datetime.now(timezone.utc).isoformat()
def latest():return read(DATA/'cloudopt_assessment_runs'/'latest.json')
def intelligence():return read(DATA/'cloudopt_customer_intelligence'/'latest.json')
def resolution():return read(DATA/'azure_product_resolution'/'latest.json')
def workflows():return read(DATA/'azure_customer_workflow'/'assessments.json',[])
class RemediationIn(BaseModel):control_id:str;action:str;owner:str|None=None;notes:str|None=None;status:str='OPEN'
@router.get('/workspace')
def workspace():
 run=latest();ci=intelligence();res=resolution();scope=run.get('scope')or{};a=run.get('assessment')or{};c=run.get('customer_intelligence')or{}
 return {'run':run,'summary':{'state':run.get('state'),'catalogue':(run.get('catalogue')or{}).get('available'),'applicable':a.get('applicable'),'resolved':a.get('resolved'),'partial':a.get('partial'),'confirmed_findings':c.get('confirmed_findings'),'verification_queue':c.get('verification_queue'),'assurance_items':c.get('assurance_items'),'resolved_evidence_coverage_pct':a.get('resolved_evidence_coverage_pct'),'evidence_assisted_coverage_pct':a.get('evidence_assisted_coverage_pct')},'confirmed':[x for x in ci.get('items')or[] if x.get('item_type')=='CONFIRMED_FINDING'],'verification':[x for x in ci.get('items')or[] if x.get('item_type')=='VERIFICATION_REQUIRED'][:200],'scope':scope,'lineage':{'assessment_run_id':run.get('run_id'),'evidence_run_id':scope.get('evidence_run_id')}}
@router.get('/framework-assurance')
def framework_assurance():
 run=latest();selected=(run.get('frameworks')or{}).get('selected')or[]
 if not selected:return {'state':'NOT_ASSESSED','selected':[],'message':'No framework was selected for this assessment.'}
 # Framework mappings are versioned and must not invent requirement outcomes. Until requirement-level resolver is present, expose selected scope explicitly as pending assurance.
 return {'state':'ASSESSMENT_PENDING','selected':selected,'message':'Framework selection is recorded. Requirement-level assurance remains pending and is not represented as complete.'}
@router.get('/remediation')
def remediation():return {'items':read(REMEDIATION,[])}
@router.post('/remediation')
def remediation_add(v:RemediationIn):
 rows=read(REMEDIATION,[]);x={'remediation_id':'AZREM-'+uuid.uuid4().hex[:12].upper(),'created_at':now(),**v.model_dump()};rows.append(x);write(REMEDIATION,rows);return x
@router.get('/compare')
def compare():
 rows=workflows();points=[]
 for x in rows:
  s=x.get('summary')or{};a=s.get('assessment')or{};ci=s.get('customer_intelligence')or{};points.append({'assessment_run_id':x.get('assessment_run_id'),'created_at':x.get('created_at'),'state':x.get('state'),'applicable':a.get('applicable'),'resolved':a.get('resolved'),'partial':a.get('partial'),'confirmed_findings':ci.get('confirmed_findings'),'verification_queue':ci.get('verification_queue'),'resolved_evidence_coverage_pct':a.get('resolved_evidence_coverage_pct')})
 return {'assessments':points[-20:]}
@router.get('/report-readiness')
def report_readiness():
 run=latest();a=run.get('assessment')or{};fw=(run.get('frameworks')or{}).get('selected')or[]
 return {'executive':{'state':'READY_WITH_LIMITATIONS','reason':f"Resolved evidence coverage is {a.get('resolved_evidence_coverage_pct')}%."},'technical_findings':{'state':'READY','reason':'Only confirmed evidence-backed findings belong in the primary findings report.'},'verification_register':{'state':'READY'},'evidence_coverage':{'state':'READY'},'remediation':{'state':'READY_WITH_LIMITATIONS','reason':'Primary remediation should contain confirmed findings; verification actions remain separate.'},'optimization':{'state':'NOT_READY','reason':'Cost Management and Azure Monitor metric evidence are required before quantified optimization reporting.'},'framework_assurance':{'state':'READY_WITH_LIMITATIONS' if fw else 'NOT_ASSESSED','selected':fw}}
