from __future__ import annotations
import json,os,subprocess,threading,uuid
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
from pathlib import Path
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel
router=APIRouter(prefix='/api/azure/monitor-semantic-mapping',tags=['azure-monitor-semantic-mapping'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';CANON=DATA/'azure_canonical_evidence'/'latest.json';ASSESS=DATA/'azure_production_evidence'/'latest.json';ROOT=DATA/'azure_monitor_semantic_mapping';LATEST=ROOT/'latest.json';STATUS=ROOT/'status.json';RELEASE='CloudOpt Azure 1.0 Monitor Metric Capability + Semantic Mapping Engine';LOCK=threading.Lock()
SEMANTICS={
'cpu_headroom':['percentage cpu','cpu usage','cpu utilization'],
'memory_headroom':['available memory bytes','memory usage','memory utilization','working set'],
'response_time':['response time','duration','latency','server response time'],
'transactions':['transactions','requests','request count','total requests'],
'queue_depth':['queue length','queue depth','messages'],
'io_performance':['disk read bytes','disk write bytes','read operations/sec','write operations/sec','iops'],
'storage_capacity':['used capacity','storage used','disk used percentage','capacity'],
'connection_saturation':['connections','active connections','connection count'],
'database_utilization':['dtu percentage','cpu percent','cpu percentage','vcore utilization'],
'instance_capacity':['instance count','capacity','workers'],
'idle_resource_detection':['percentage cpu','cpu percent','requests','transactions'],
'rightsizing':['percentage cpu','cpu percent','available memory bytes','memory utilization'],
'sku_efficiency':['percentage cpu','cpu percent','dtu percentage','requests']}
class Req(BaseModel):customer_id:str='syntura';environment_id:str='production';max_concurrency:int=6;timeout_seconds:int=20
def now():return datetime.now(timezone.utc).isoformat()
def read(p,d=None):
 if not p.exists():return {} if d is None else d
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8');tmp.replace(p)
def az_json(args,timeout):
 # shell=False avoids the Windows cmd.exe '-o was unexpected' parsing defect.
 exe='az.cmd' if os.name=='nt' else 'az'
 try:p=subprocess.run([exe,*args],capture_output=True,text=True,timeout=timeout,shell=False)
 except subprocess.TimeoutExpired:return None,'TIMEOUT','Azure CLI command timed out.'
 if p.returncode:
  e=(p.stderr or p.stdout).strip();lo=e.lower();st='PERMISSION_REQUIRED' if any(x in lo for x in ('forbidden','authorizationfailed','permission')) else 'ERROR';return None,st,e[:1200]
 try:return json.loads(p.stdout),'COLLECTED',None
 except Exception:return None,'ERROR','Azure CLI returned non-JSON output.'
def discover(r,timeout):
 rid=r.get('id');rtype=str(r.get('type') or '').lower()
 data,st,err=az_json(['monitor','metrics','list-definitions','--resource',rid,'--output','json'],timeout)
 if st!='COLLECTED':return {'resource_id':rid,'resource_type':rtype,'state':st,'error':err,'definitions':[]}
 defs=[]
 for x in (data or {}).get('value',[]) if isinstance(data,dict) else (data or []):
  n=x.get('name') or {};defs.append({'name':n.get('value') if isinstance(n,dict) else n,'display_name':n.get('localizedValue') if isinstance(n,dict) else n,'namespace':x.get('namespace'),'primary_aggregation':x.get('primaryAggregationType'),'supported_aggregations':x.get('supportedAggregationTypes') or []})
 return {'resource_id':rid,'resource_type':rtype,'state':'COLLECTED','error':None,'definitions':defs}
def normalize(x):return ''.join(ch.lower() if ch.isalnum() else ' ' for ch in str(x)).split()
def similarity(a,b):
 aa=set(normalize(a));bb=set(normalize(b));return len(aa&bb)/max(1,len(aa|bb))
def build(req):
 canon=read(CANON,{});assessment=read(ASSESS,{});resources=(canon.get('inventory') or {}).get('resources') or [];wanted=sorted({str(((x.get('evaluator') or {}).get('args') or {}).get('metric') or ((x.get('evaluator') or {}).get('args') or {}).get('metric_name') or ((x.get('evaluator') or {}).get('args') or {}).get('name') or '') for x in assessment.get('results') or [] if x.get('state')=='PARTIAL' and str((x.get('evaluator') or {}).get('type')) in {'metric_percentile','metric_threshold','utilization_threshold'}}- {''})
 unique={r.get('id'):r for r in resources if r.get('id')};status={'release':RELEASE,'state':'RUNNING','resources':len(unique),'completed':0,'started_at':now()};write(STATUS,status);caps=[]
 with ThreadPoolExecutor(max_workers=max(1,min(req.max_concurrency,10))) as ex:
  fs=[ex.submit(discover,r,max(5,min(req.timeout_seconds,60))) for r in unique.values()]
  for f in as_completed(fs):
   caps.append(f.result());status['completed']=len(caps);status['updated_at']=now();write(STATUS,status)
 mappings=[]
 for semantic in wanted:
  aliases=SEMANTICS.get(semantic,[semantic.replace('_',' ')])
  bytype={}
  for cap in caps:
   if cap['state']!='COLLECTED':continue
   scored=[]
   for d in cap['definitions']:
    best=max([similarity(a,d.get('name')) for a in aliases]+[similarity(a,d.get('display_name')) for a in aliases])
    if best>0:scored.append((best,d))
   if scored:
    score,d=max(scored,key=lambda x:x[0]);cur=bytype.get(cap['resource_type'])
    if cur is None or score>cur['score']:bytype[cap['resource_type']]={'score':round(score,3),'metric':d}
  for rtype,x in bytype.items():mappings.append({'semantic_metric':semantic,'resource_type':rtype,'state':'MAPPED' if x['score']>=0.5 else 'REVIEW_REQUIRED','confidence':x['score'],'azure_metric':x['metric']})
  if not bytype:mappings.append({'semantic_metric':semantic,'resource_type':'*','state':'UNMAPPED','confidence':0,'azure_metric':None})
 doc={'release':RELEASE,'generated_at':now(),'customer_id':req.customer_id,'environment_id':req.environment_id,'semantic_metrics':wanted,'resource_capabilities':caps,'mappings':mappings,'summary':{'resources':len(unique),'definitions':sum(len(x['definitions']) for x in caps),'mapped':sum(x['state']=='MAPPED' for x in mappings),'review_required':sum(x['state']=='REVIEW_REQUIRED' for x in mappings),'unmapped':sum(x['state']=='UNMAPPED' for x in mappings),'errors':sum(x['state']!='COLLECTED' for x in caps)},'truth_guardrail':'Only discovered Azure metric definitions can become mappings. Similarity below 0.5 is REVIEW_REQUIRED and must not drive PASS/FAIL.'};write(LATEST,doc);write(STATUS,{'release':RELEASE,'state':'COMPLETED','completed_at':now(),**doc['summary']});return doc
@router.post('/build')
def api_build(req:Req):return build(req)
@router.get('/latest')
def latest():
 if not LATEST.exists():raise HTTPException(404,'No semantic mapping exists.')
 return read(LATEST)
@router.get('/status')
def status():return read(STATUS,{'release':RELEASE,'state':'NOT_STARTED'})
