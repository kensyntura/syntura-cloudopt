from __future__ import annotations
import json, os, subprocess, threading, uuid, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
router=APIRouter(prefix='/api/azure/validated-semantic-metrics',tags=['azure-validated-semantic-metrics'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';MAP=DATA/'azure_monitor_semantic_mapping'/'latest.json';ASSESS=DATA/'azure_production_evidence'/'latest.json';CLOSURE=DATA/'azure_evidence_closure'/'latest.json';ROOT=DATA/'azure_validated_semantic_metrics';LATEST=ROOT/'latest.json';STATUS=ROOT/'status.json';RELEASE='CloudOpt Azure 1.0 Validated Semantic Metric Acquisition v1.1 - Windows Safe Persistence';LOCK=threading.Lock()
class Req(BaseModel):customer_id:str='syntura';environment_id:str='production';lookback_hours:int=24;interval:str='PT1H';max_concurrency:int=6;timeout_seconds:int=20
def now():return datetime.now(timezone.utc).isoformat()
def read(p,d=None):
 if not p.exists():return {} if d is None else d
 return json.loads(p.read_text(encoding='utf-8-sig'))
WRITE_LOCK=threading.RLock()
def write(p,v,nonfatal=False):
 p.parent.mkdir(parents=True,exist_ok=True);payload=json.dumps(v,indent=2,ensure_ascii=False,default=str);last=None
 with WRITE_LOCK:
  for attempt in range(6):
   tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp')
   try:
    tmp.write_text(payload,encoding='utf-8');os.replace(tmp,p);return True
   except PermissionError as e:
    last=e
    try: tmp.unlink(missing_ok=True)
    except Exception: pass
    time.sleep(0.05*(attempt+1))
   except Exception as e:
    last=e
    try: tmp.unlink(missing_ok=True)
    except Exception: pass
    break
 if nonfatal:return False
 raise last if last else RuntimeError('Persistence write failed')
def az(args,timeout):
 exe='az.cmd' if os.name=='nt' else 'az'
 try:p=subprocess.run([exe,*args],capture_output=True,text=True,timeout=timeout,shell=False)
 except subprocess.TimeoutExpired:return None,'TIMEOUT','Azure CLI query timed out.'
 if p.returncode:
  e=(p.stderr or p.stdout).strip();lo=e.lower();st='PERMISSION_REQUIRED' if any(x in lo for x in ('forbidden','authorizationfailed','permission')) else 'NOT_SUPPORTED' if any(x in lo for x in ('badrequest','not found','unsupported','metric')) else 'ERROR';return None,st,e[:1200]
 try:return json.loads(p.stdout),'OK',None
 except Exception:return None,'ERROR','Azure CLI returned non-JSON output.'
def query(item,start,req):
 metric=item['azure_metric']['name'];aggs=item['azure_metric'].get('supported_aggregations') or [];agg=item['azure_metric'].get('primary_aggregation') or (aggs[0] if aggs else 'Average')
 args=['monitor','metrics','list','--resource',item['resource_id'],'--metric',str(metric),'--interval',req.interval,'--start-time',start,'--aggregation',str(agg),'--output','json']
 for attempt in range(2):
  data,st,err=az(args,max(5,min(req.timeout_seconds,60)))
  if st in ('TIMEOUT','ERROR') and attempt==0:time.sleep(.25);continue
  if st!='OK':return {**item,'state':st,'error':err,'values':[],'records':0,'aggregation':agg}
  vals=[]
  for v in (data or {}).get('value') or []:
   for ts in v.get('timeseries') or []:
    for pt in ts.get('data') or []:
     nums={k:pt.get(k) for k in ('average','minimum','maximum','total','count') if isinstance(pt.get(k),(int,float))}
     if nums:vals.append({'timeStamp':pt.get('timeStamp'),**nums})
  return {**item,'state':'COLLECTED' if vals else 'NO_DATA','error':None,'values':vals,'records':len(vals),'aggregation':agg}
def build_plan():
 mapping=read(MAP,{});assessment=read(ASSESS,{})
 allowed={(x.get('semantic_metric'),x.get('resource_type')):x for x in mapping.get('mappings') or [] if x.get('state')=='MAPPED' and float(x.get('confidence') or 0)>=0.5 and x.get('azure_metric')}
 controls=[x for x in assessment.get('results') or [] if x.get('state')=='PARTIAL' and str((x.get('evaluator') or {}).get('type')) in {'metric_percentile','metric_threshold','utilization_threshold'}]
 caps=mapping.get('resource_capabilities') or [];plan={};blocked=[]
 for c in controls:
  a=(c.get('evaluator') or {}).get('args') or {};semantic=str(a.get('metric') or a.get('metric_name') or a.get('name') or '')
  matched=False
  for cap in caps:
   key=(semantic,cap.get('resource_type'));m=allowed.get(key)
   if not m:continue
   rid=cap.get('resource_id');k=(rid+'|'+semantic+'|'+str(m['azure_metric'].get('name'))).lower();plan.setdefault(k,{'key':k,'resource_id':rid,'resource_type':cap.get('resource_type'),'semantic_metric':semantic,'azure_metric':m['azure_metric'],'mapping_confidence':m.get('confidence'),'control_ids':[]});plan[k]['control_ids'].append(c.get('control_id'));matched=True
  if not matched:blocked.append({'control_id':c.get('control_id'),'semantic_metric':semantic,'state':'REVIEW_REQUIRED_MAPPING'})
 return controls,list(plan.values()),blocked
def worker(run_id,req):
 controls,plan,blocked=build_plan();run=ROOT/'runs'/run_id;checkpoint=run/'checkpoint.json';prior=read(checkpoint,{}).get('results',{});pending=[x for x in plan if x['key'] not in prior];status={'release':RELEASE,'run_id':run_id,'state':'RUNNING','started_at':now(),'unresolved_control_count':len(controls),'validated_queries':len(plan),'review_blocked_controls':len(blocked),'completed':len(prior),'pending':len(pending)};write(STATUS,status,nonfatal=True);start=(datetime.now(timezone.utc)-timedelta(hours=max(1,min(req.lookback_hours,168)))).isoformat();results=dict(prior)
 try:
  with ThreadPoolExecutor(max_workers=max(1,min(req.max_concurrency,10))) as ex:
   fs={ex.submit(query,x,start,req):x for x in pending}
   for f in as_completed(fs):
    item=fs[f]
    try:r=f.result()
    except Exception as e:r={**item,'state':'ERROR','error':str(e)[:1200],'values':[],'records':0}
    with LOCK:
     results[item['key']]=r;write(checkpoint,{'run_id':run_id,'results':results,'updated_at':now()});status['completed']=len(results);status['pending']=len(plan)-len(results);status['updated_at']=now();write(STATUS,status,nonfatal=True)
  counts={k:sum(1 for x in results.values() if x.get('state')==k) for k in ['COLLECTED','NO_DATA','NOT_SUPPORTED','PERMISSION_REQUIRED','TIMEOUT','ERROR']};doc={**status,'state':'COMPLETED','completed_at':now(),'states':counts,'metrics':list(results.values()),'blocked':blocked,'truth_guardrail':'Only confidence >=0.5 MAPPED definitions are queried. REVIEW_REQUIRED mappings remain PARTIAL. No synthetic data.'};write(run/'result.json',doc);write(LATEST,doc)
  closure=read(CLOSURE,{'domains':[]});domains=[d for d in closure.get('domains') or [] if str(d.get('name') or '').lower()!='monitor metrics'];col=[x for x in results.values() if x.get('state')=='COLLECTED'];domains.append({'name':'Monitor Metrics','state':'COLLECTED' if col else 'NOT_COLLECTED','records':sum(x.get('records',0) for x in col),'data':{'metrics':col,'validated_semantic_mapping':True,'run_id':run_id,'states':counts},'error':None,'collected_at':doc['completed_at']});closure['domains']=domains;closure['collected_at']=now();write(CLOSURE,closure);write(STATUS,{**status,'state':'COMPLETED','completed_at':doc['completed_at'],'states':counts},nonfatal=True)
 except Exception as e:write(STATUS,{**status,'state':'FAILED','updated_at':now(),'error':str(e)},nonfatal=True)
@router.post('/start')
def start(req:Req):
 st=read(STATUS,{})
 if st.get('state')=='RUNNING':return st
 if not MAP.exists():raise HTTPException(409,'Semantic mapping has not been built.')
 run_id='AZVSM-'+uuid.uuid4().hex[:12].upper();threading.Thread(target=worker,args=(run_id,req),daemon=True).start();return {'release':RELEASE,'run_id':run_id,'state':'STARTED','status_endpoint':'/api/azure/validated-semantic-metrics/status'}
@router.get('/status')
def status():return read(STATUS,{'release':RELEASE,'state':'NOT_STARTED'})
@router.get('/latest')
def latest():
 if not LATEST.exists():raise HTTPException(404,'No completed validated semantic metric run.')
 return read(LATEST)
