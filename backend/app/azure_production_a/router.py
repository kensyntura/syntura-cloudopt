from __future__ import annotations
import hashlib,json,shutil,uuid
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel

router=APIRouter(prefix='/api/azure/production-a',tags=['Azure Production Build A'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';ROOT=DATA/'azure_production_a';INDEX=ROOT/'index.json';JOBS=ROOT/'jobs.json'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default):
 if not p.exists():return default
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def safe(v):return ''.join(c for c in str(v) if c.isalnum() or c in '-_')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
def env_root(customer_id,environment_id):return ROOT/'customers'/safe(customer_id)/'environments'/safe(environment_id)
def current_sources():return {'canonical':DATA/'azure_canonical_evidence'/'latest.json','resolution':DATA/'azure_product_resolution'/'latest.json','integrity':DATA/'cloudopt_integrity_gate'/'latest.json','intelligence':DATA/'cloudopt_customer_intelligence'/'latest.json','manifest':DATA/'cloudopt_assessment_runs'/'latest.json'}
def invariants(manifest,resolution,intelligence,canonical):
 results=resolution.get('results')or[];counts={}
 for x in results:counts[str(x.get('state')or'UNKNOWN')]=counts.get(str(x.get('state')or'UNKNOWN'),0)+1
 catalogue=len(results);not_app=counts.get('NOT_APPLICABLE',0);applicable=catalogue-not_app;resolved=counts.get('PASS',0)+counts.get('FAIL',0);partial=counts.get('PARTIAL',0);other=sum(counts.get(k,0) for k in ('NOT_COLLECTED','NOT_VERIFIABLE','PERMISSION_REQUIRED','ERROR'));confirmed=[x for x in intelligence.get('items')or[] if x.get('item_type')=='CONFIRMED_FINDING'];confirmed_ok=all(x.get('evidence_references') for x in confirmed);evidence_run=str((manifest.get('scope')or{}).get('evidence_run_id')or'');canonical_run=str(canonical.get('run_id')or'')
 checks={'catalogue_matches_results':catalogue==len(results),'applicable_reconciles':applicable==resolved+partial+other,'manifest_matches_runtime':int((manifest.get('assessment')or{}).get('applicable')or-1)==applicable,'confirmed_findings_have_evidence':confirmed_ok,'assessment_matches_canonical':evidence_run==canonical_run and evidence_run.startswith('AZLIVE-')}
 return {'checks':checks,'pass':all(checks.values()),'runtime':{'catalogue':catalogue,'applicable':applicable,'resolved':resolved,'partial':partial,'other_unresolved':other,'counts':counts,'confirmed_findings':len(confirmed)}}
class SnapshotIn(BaseModel):customer_id:str;environment_id:str
class JobIn(BaseModel):customer_id:str;environment_id:str;request_id:str|None=None
@router.post('/snapshots')
def snapshot(v:SnapshotIn):
 src=current_sources();docs={k:read(p,{}) for k,p in src.items()};inv=invariants(docs['manifest'],docs['resolution'],docs['intelligence'],docs['canonical'])
 if not inv['pass']:raise HTTPException(409,{'message':'Dynamic invariants failed','invariants':inv})
 run_id=str(docs['manifest'].get('run_id')or'');evidence_run=str(docs['canonical'].get('run_id')or'');dest=env_root(v.customer_id,v.environment_id)/'assessments'/safe(run_id);dest.mkdir(parents=True,exist_ok=False)
 files={}
 for name,p in src.items():target=dest/f'{name}.json';shutil.copy2(p,target);files[name]={'path':str(target),'sha256':digest(target)}
 record={'customer_id':v.customer_id,'environment_id':v.environment_id,'assessment_run_id':run_id,'evidence_run_id':evidence_run,'created_at':now(),'invariants':inv,'files':files};write(dest/'index.json',record);idx=read(INDEX,[]);idx.append(record);write(INDEX,idx);write(env_root(v.customer_id,v.environment_id)/'latest.json',record);return record
@router.get('/snapshots')
def snapshots(customer_id:str,environment_id:str):return {'snapshots':[x for x in read(INDEX,[]) if x.get('customer_id')==customer_id and x.get('environment_id')==environment_id]}
@router.get('/snapshots/{run_id}/workspace')
def snapshot_workspace(run_id:str,customer_id:str,environment_id:str):
 base=env_root(customer_id,environment_id)/'assessments'/safe(run_id)
 if not base.exists():raise HTTPException(404,'Assessment snapshot not found in this customer/environment boundary.')
 rec=read(base/'index.json',{});return {'index':rec,'manifest':read(base/'manifest.json',{}),'resolution':read(base/'resolution.json',{}),'integrity':read(base/'integrity.json',{}),'intelligence':read(base/'intelligence.json',{}),'canonical':read(base/'canonical.json',{})}
@router.post('/jobs')
def create_job(v:JobIn):
 rows=read(JOBS,[]);request_id=v.request_id or 'REQ-'+uuid.uuid4().hex;existing=next((x for x in rows if x.get('customer_id')==v.customer_id and x.get('environment_id')==v.environment_id and x.get('request_id')==request_id),None)
 if existing:return existing
 x={'job_id':'AZJOB-'+uuid.uuid4().hex[:12].upper(),'request_id':request_id,'customer_id':v.customer_id,'environment_id':v.environment_id,'state':'PENDING','stage':'QUEUED','progress':0,'created_at':now(),'updated_at':now(),'error':None,'result_run_id':None};rows.append(x);write(JOBS,rows);return x
@router.get('/jobs/{job_id}')
def get_job(job_id:str):
 x=next((x for x in read(JOBS,[]) if x.get('job_id')==job_id),None)
 if not x:raise HTTPException(404,'Job not found.')
 return x
@router.get('/release-gates')
def release_gates():
 latest=read(DATA/'cloudopt_assessment_runs'/'latest.json',{});res=read(DATA/'azure_product_resolution'/'latest.json',{});intel=read(DATA/'cloudopt_customer_intelligence'/'latest.json',{});canon=read(DATA/'azure_canonical_evidence'/'latest.json',{});inv=invariants(latest,res,intel,canon)
 return {'release':'CloudOpt Azure 1.0 Production Build A','gates':{'G1_customer_journey':{'state':'PARTIAL','detail':'GUI onboarding and run flow exist; durable background execution remains pending.'},'G2_dynamic_architecture':{'state':'PASS' if inv['pass'] else 'BLOCKED','detail':inv},'G3_evidence_quality':{'state':'BLOCKED','detail':'Production threshold is >=90% resolved evidence coverage.'},'G4_truth_assurance':{'state':'PARTIAL','detail':'Confirmed findings require evidence; requirement-level framework assurance remains pending.'},'G5_production_operations':{'state':'BLOCKED','detail':'Persistent encrypted token cache, worker execution, RBAC and audit remain pending.'},'G6_customer_deliverables':{'state':'BLOCKED','detail':'Customer-grade PDF/XLSX renderers remain pending.'}}}
