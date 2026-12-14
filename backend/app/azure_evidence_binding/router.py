from __future__ import annotations
import json, shutil, uuid
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
from fastapi import APIRouter,HTTPException
import app.azure_native_deterministic.runtime as native
import app.azure_universal_binding.engine as universal
from app.azure_provider.live_dynamic_pipeline import run_live_dynamic_pipeline

router=APIRouter(prefix='/api/azure/evidence-binding',tags=['Azure Evidence Binding'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';CLOSURE=DATA/'azure_evidence_closure'/'latest.json';CANON=DATA/'azure_canonical_evidence'/'latest.json';OUT=DATA/'azure_evidence_binding';LATEST=OUT/'latest.json'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default=None):
 if not p.exists():return {} if default is None else default
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def domain(doc,name):return next((x for x in doc.get('domains')or[] if str(x.get('name')).lower()==name.lower()),{})
def bind():
 closure=read(CLOSURE,{});canon=read(CANON,{})
 if not closure:raise HTTPException(409,'Evidence Closure has not been collected.')
 source_run=str(closure.get('source_run_id')or'');canon_run=str(canon.get('run_id')or'')
 if source_run!=canon_run or not source_run.startswith('AZLIVE-'):raise HTTPException(409,f'Evidence Closure lineage mismatch: {source_run} != {canon_run}')
 rbac=domain(closure,'RBAC');activity=domain(closure,'Activity Log');health=domain(closure,'Resource Health');cost=domain(closure,'Cost Management');diag=domain(closure,'Diagnostic Settings')
 # Native/universal FULL boundary: use current-run, collected evidence only. Keep unsupported domains absent rather than manufacturing data.
 full={'release':'CloudOpt Azure Production B Evidence Binding','source_run_id':source_run,'state':'COLLECTED','collected_at':closure.get('collected_at'),'domains':{}}
 if rbac.get('state')=='COLLECTED':full['domains']['authorization']=rbac.get('data')or[]
 if activity.get('state')=='COLLECTED':full['domains']['activity_log']=activity.get('data')or[]
 if health.get('state')=='COLLECTED':full['domains']['resource_health']=health.get('data')or[]
 if diag.get('state')=='COLLECTED':full['domains']['diagnostics']=diag.get('data')or[]
 write(Path(native.FULL),full)
 # Cost boundary consumed by native and universal binding engines.
 cost_doc={'release':'CloudOpt Azure Production B Cost Evidence','source_run_id':source_run,'state':cost.get('state') or 'NOT_COLLECTED','collected_at':closure.get('collected_at'),'records':cost.get('data')or[],'error':cost.get('error')}
 write(Path(native.COST),cost_doc)
 doc={'release':'CloudOpt Azure 1.0 Production Build B Evidence Binding','binding_run_id':'AZBIND-'+uuid.uuid4().hex[:12].upper(),'source_run_id':source_run,'generated_at':now(),'bindings':{'authorization':len(full['domains'].get('authorization')or[]),'activity_log':len(full['domains'].get('activity_log')or[]),'resource_health':len(full['domains'].get('resource_health')or[]),'diagnostics':len(full['domains'].get('diagnostics')or[]),'cost':len(cost_doc.get('records')or[])},'states':{'RBAC':rbac.get('state'),'Activity Log':activity.get('state'),'Resource Health':health.get('state'),'Diagnostic Settings':diag.get('state'),'Cost Management':cost.get('state')},'truth_guardrail':'Only COLLECTED current-AZLIVE evidence is bound. Missing sources remain absent/explicit and never manufacture PASS or FAIL.'};write(LATEST,doc);return doc
def reassess(persist=True):
 before=read(DATA/'azure_product_resolution'/'latest.json',{}).get('coverage')or{};binding=bind();result=run_live_dynamic_pipeline(persist=persist);after=(result.get('product_resolution')or{}).get('coverage')or{};comparison={'before':{'applicable':before.get('applicable'),'resolved':before.get('resolved'),'partial':before.get('partial'),'resolved_evidence_coverage_pct':before.get('resolved_evidence_coverage_pct')},'after':{'applicable':after.get('applicable'),'resolved':after.get('resolved'),'partial':after.get('partial'),'resolved_evidence_coverage_pct':after.get('resolved_evidence_coverage_pct')},'delta_resolved':(int(after.get('resolved')or 0)-int(before.get('resolved')or 0)),'delta_partial':(int(after.get('partial')or 0)-int(before.get('partial')or 0)),'delta_coverage_pct':round(float(after.get('resolved_evidence_coverage_pct')or 0)-float(before.get('resolved_evidence_coverage_pct')or 0),2)}
 return {'binding':binding,'assessment_run':result.get('assessment_run'),'customer_intelligence':result.get('customer_intelligence',{}).get('summary'),'comparison':comparison,'g3':{'threshold_pct':90.0,'coverage_pct':after.get('resolved_evidence_coverage_pct'),'state':'PASS' if float(after.get('resolved_evidence_coverage_pct')or 0)>=90 else 'BLOCKED'}}
@router.post('/bind')
def bind_api():return bind()
@router.post('/reassess')
def reassess_api():return reassess(persist=True)
@router.get('/latest')
def latest():return read(LATEST,{'state':'NOT_RUN'})
