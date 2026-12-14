from __future__ import annotations
import json, os, subprocess, threading, uuid, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
router=APIRouter(prefix='/api/azure/monitor-expansion-v2',tags=['azure-monitor-expansion-v2'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';ROOT=DATA/'azure_monitor_expansion_v2';ASSESS=DATA/'azure_production_evidence'/'latest.json';CANON=DATA/'azure_canonical_evidence'/'latest.json';CLOSURE=DATA/'azure_evidence_closure'/'latest.json';LATEST=ROOT/'latest.json';STATUS=ROOT/'status.json';RELEASE='CloudOpt Azure 1.0 Monitor Metric Acquisition Expansion v2 - Concurrent + Resumable';LOCK=threading.Lock()
class Req(BaseModel): customer_id:str='syntura';environment_id:str='production';lookback_hours:int=24;interval:str='PT1H';max_concurrency:int=6;timeout_seconds:int=20;resume:bool=True
def now():return datetime.now(timezone.utc).isoformat()
def read(p,d=None):
 if not p.exists():return {} if d is None else d
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8');tmp.replace(p)
def az(args,timeout):
 exe='az.cmd' if os.name=='nt' else 'az'
 try:p=subprocess.run([exe]+args,capture_output=True,text=True,timeout=timeout)
 except subprocess.TimeoutExpired:return None,'TIMEOUT','Azure CLI metrics query timed out.'
 if p.returncode:
  e=(p.stderr or p.stdout).strip();lo=e.lower();st='PERMISSION_REQUIRED' if any(x in lo for x in ['authorizationfailed','forbidden','permission']) else 'NOT_SUPPORTED' if any(x in lo for x in ['badrequest','metric','not found','unsupported']) else 'ERROR';return None,st,e[:1200]
 try:return json.loads(p.stdout),'OK',None
 except Exception:return None,'ERROR','Azure CLI returned non-JSON output.'
def metric_name(c):
 a=(c.get('evaluator') or {}).get('args') or {};return a.get('metric') or a.get('metric_name') or a.get('name')
def resource_hint(pack):return {'virtual_machines':'microsoft.compute/virtualmachines','vm_scale_sets':'microsoft.compute/virtualmachinescalesets','app_service':'microsoft.web/sites','functions':'microsoft.web/sites','sql_database':'microsoft.sql/servers/databases','storage_accounts':'microsoft.storage/storageaccounts','aks':'microsoft.containerservice/managedclusters','cosmos_db':'microsoft.documentdb/databaseaccounts','application_gateway':'microsoft.network/applicationgateways','load_balancer':'microsoft.network/loadbalancers'}.get(str(pack or '').lower())
def build_plan():
 a=read(ASSESS,{});c=read(CANON,{});resources=(c.get('inventory') or {}).get('resources') or [];controls=[x for x in a.get('results') or [] if x.get('state')=='PARTIAL' and str((x.get('evaluator') or {}).get('type')) in {'metric_percentile','metric_threshold','utilization_threshold'}];out={}
 for ctl in controls:
  metric=metric_name(ctl);hint=resource_hint(ctl.get('service_pack'))
  if not metric:continue
  scoped=[r for r in resources if not hint or str(r.get('type') or '').lower().startswith(hint)]
  for r in scoped:
   rid=r.get('id');
   if not rid:continue
   key=rid.lower()+'|'+str(metric).lower();out.setdefault(key,{'key':key,'resource_id':rid,'metric_name':metric,'service_pack':ctl.get('service_pack'),'control_ids':[]});out[key]['control_ids'].append(ctl.get('control_id'))
 return controls,list(out.values())
def definitions(item,timeout):
 data,st,err=az(['monitor','metrics','list-definitions','--resource',item['resource_id'],'-o','json'],timeout)
 if st!='OK':return None,st,err
 defs=data.get('value') if isinstance(data,dict) else data if isinstance(data,list) else [];names={str((x.get('name') or {}).get('value') or x.get('name') or '').lower() for x in defs or []};want=str(item['metric_name']).lower();return (want in names or any(want==n or want in n or n in want for n in names if n)), 'OK', None
def query(item,start,interval,timeout):
 supported,st,err=definitions(item,timeout)
 if st!='OK':return {**item,'state':st,'error':err,'values':[],'records':0}
 if not supported:return {**item,'state':'NOT_SUPPORTED','error':'Metric not present in resource metric definitions.','values':[],'records':0}
 for attempt in range(2):
  data,st,err=az(['monitor','metrics','list','--resource',item['resource_id'],'--metric',str(item['metric_name']),'--interval',interval,'--start-time',start,'-o','json'],timeout)
  if st in {'ERROR','TIMEOUT'} and attempt==0:time.sleep(.25);continue
  if st!='OK':return {**item,'state':st,'error':err,'values':[],'records':0}
  vals=[]
  for v in (data or {}).get('value') or []:
   for ts in v.get('timeseries') or []:
    for pt in ts.get('data') or []:
     nums={k:pt.get(k) for k in ('average','minimum','maximum','total','count') if isinstance(pt.get(k),(int,float))}
     if nums:vals.append({'timeStamp':pt.get('timeStamp'),**nums})
  return {**item,'state':'COLLECTED' if vals else 'NO_DATA','error':None,'values':vals,'records':len(vals)}
def worker(run_id,req):
 controls,plan=build_plan();run=ROOT/'runs'/run_id;checkpoint=run/'checkpoint.json';prior=read(checkpoint,{}).get('results',{}) if req.resume else {};pending=[x for x in plan if x['key'] not in prior];status={'release':RELEASE,'run_id':run_id,'state':'RUNNING','started_at':now(),'updated_at':now(),'unresolved_control_count':len(controls),'planned_queries':len(plan),'completed':len(prior),'pending':len(pending),'max_concurrency':max(1,min(req.max_concurrency,12))};write(STATUS,status);start=(datetime.now(timezone.utc)-timedelta(hours=max(1,min(req.lookback_hours,168)))).isoformat();results=dict(prior)
 try:
  with ThreadPoolExecutor(max_workers=status['max_concurrency']) as ex:
   futures={ex.submit(query,x,start,req.interval,max(5,min(req.timeout_seconds,60))):x for x in pending}
   for fut in as_completed(futures):
    item=futures[fut]
    try:r=fut.result()
    except Exception as e:r={**item,'state':'ERROR','error':str(e)[:1200],'values':[],'records':0}
    with LOCK:
     results[item['key']]=r;write(checkpoint,{'run_id':run_id,'results':results,'updated_at':now()});status['completed']=len(results);status['pending']=len(plan)-len(results);status['updated_at']=now();write(STATUS,status)
  counts={k:sum(1 for x in results.values() if x.get('state')==k) for k in ['COLLECTED','NO_DATA','NOT_SUPPORTED','PERMISSION_REQUIRED','TIMEOUT','ERROR']};doc={**status,'state':'COMPLETED','completed_at':now(),'states':counts,'metrics':list(results.values()),'truth_guardrail':'Concurrent, resumable and incremental. No synthetic samples. Unsupported/no-data/permission/timeout/error never becomes FAIL.'};write(run/'result.json',doc);write(LATEST,doc)
  closure=read(CLOSURE,{'domains':[]});domains=[d for d in closure.get('domains') or [] if str(d.get('name') or '').lower()!='monitor metrics'];col=[x for x in results.values() if x.get('state')=='COLLECTED'];domains.append({'name':'Monitor Metrics','state':'COLLECTED' if col else 'NOT_COLLECTED','records':sum(x.get('records',0) for x in col),'data':{'metrics':col,'acquisition_plan':{'run_id':run_id,'queries':len(plan),'states':counts}},'error':None,'collected_at':doc['completed_at']});closure['domains']=domains;closure['collected_at']=now();write(CLOSURE,closure);write(STATUS,{**status,'state':'COMPLETED','completed_at':doc['completed_at'],'states':counts})
 except Exception as e:write(STATUS,{**status,'state':'FAILED','updated_at':now(),'error':str(e)})
@router.post('/start')
def start(req:Req):
 st=read(STATUS,{});
 if st.get('state')=='RUNNING':return st
 run_id='AZMON2-'+uuid.uuid4().hex[:12].upper();threading.Thread(target=worker,args=(run_id,req),daemon=True).start();return {'release':RELEASE,'run_id':run_id,'state':'STARTED','status_endpoint':'/api/azure/monitor-expansion-v2/status'}
@router.get('/status')
def status():return read(STATUS,{'release':RELEASE,'state':'NOT_STARTED'})
@router.get('/latest')
def latest():
 if not LATEST.exists():raise HTTPException(404,'No completed v2 run.')
 return read(LATEST)
