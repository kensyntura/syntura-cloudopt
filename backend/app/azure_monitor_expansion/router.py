from __future__ import annotations
import json, os, subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
router=APIRouter(prefix='/api/azure/monitor-expansion',tags=['azure-monitor-expansion'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';ASSESS=DATA/'azure_production_evidence'/'latest.json';CANON=DATA/'azure_canonical_evidence'/'latest.json';CLOSURE=DATA/'azure_evidence_closure'/'latest.json';LATEST=DATA/'azure_monitor_expansion'/'latest.json';RELEASE='CloudOpt Azure 1.0 Monitor Metric Acquisition Expansion'
class Req(BaseModel): customer_id:str='syntura'; environment_id:str='production'; lookback_hours:int=24; interval:str='PT1H'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,d=None):
 if not p.exists():return {} if d is None else d
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def az(args,timeout=90):
 exe='az.cmd' if os.name=='nt' else 'az';p=subprocess.run([exe]+args,capture_output=True,text=True,timeout=timeout)
 if p.returncode:return None,(p.stderr or p.stdout).strip()
 try:return json.loads(p.stdout),None
 except Exception:return p.stdout.strip(),None
def metric_name(c):
 a=(c.get('evaluator') or {}).get('args') or {};return a.get('metric') or a.get('metric_name') or a.get('name')
def resources_for(pack,resources):
 p=str(pack or '').lower()
 hints={'virtual_machines':'microsoft.compute/virtualmachines','vm_scale_sets':'microsoft.compute/virtualmachinescalesets','app_service':'microsoft.web/sites','functions':'microsoft.web/sites','sql_database':'microsoft.sql/servers/databases','storage_accounts':'microsoft.storage/storageaccounts','aks':'microsoft.containerservice/managedclusters','cosmos_db':'microsoft.documentdb/databaseaccounts','application_gateway':'microsoft.network/applicationgateways','load_balancer':'microsoft.network/loadbalancers'}
 h=hints.get(p);return [r for r in resources if h and str(r.get('type') or '').lower().startswith(h)] if h else resources
def collect(req:Req):
 assessment=read(ASSESS,{});canon=read(CANON,{});resources=(canon.get('inventory') or {}).get('resources') or []
 controls=[r for r in assessment.get('results') or [] if r.get('state')=='PARTIAL' and str((r.get('evaluator') or {}).get('type')) in {'metric_percentile','metric_threshold','utilization_threshold'}]
 plan=[];seen=set()
 for c in controls:
  m=metric_name(c)
  if not m:continue
  for r in resources_for(c.get('service_pack'),resources):
   rid=r.get('id')
   if rid and (rid,m) not in seen:seen.add((rid,m));plan.append({'resource_id':rid,'metric_name':m,'service_pack':c.get('service_pack'),'control_id':c.get('control_id')})
 start=(datetime.now(timezone.utc)-timedelta(hours=max(1,min(req.lookback_hours,168)))).isoformat();rows=[];states={'COLLECTED':0,'NOT_SUPPORTED':0,'ERROR':0}
 for item in plan:
  data,err=az(['monitor','metrics','list','--resource',item['resource_id'],'--metric',str(item['metric_name']),'--interval',req.interval,'--start-time',start,'-o','json'])
  if err:
   st='NOT_SUPPORTED' if any(x in err.lower() for x in ['not found','unsupported','could not find','badrequest','metric']) else 'ERROR';states[st]+=1;rows.append({**item,'state':st,'error':err[:1000],'values':[]});continue
  values=[]
  for v in (data or {}).get('value') or []:
   for ts in v.get('timeseries') or []:
    for pt in ts.get('data') or []:
     vals={k:pt.get(k) for k in ('average','minimum','maximum','total','count') if isinstance(pt.get(k),(int,float))}
     if vals:values.append({'timeStamp':pt.get('timeStamp'),**vals})
  st='COLLECTED' if values else 'NOT_SUPPORTED';states[st]+=1;rows.append({**item,'state':st,'values':values,'records':len(values),'error':None})
 doc={'release':RELEASE,'customer_id':req.customer_id,'environment_id':req.environment_id,'created_at':now(),'lookback_hours':req.lookback_hours,'interval':req.interval,'unresolved_control_count':len(controls),'planned_queries':len(plan),'states':states,'metrics':rows,'truth_guardrail':'Assessment-driven acquisition only. Unsupported or empty metrics remain unresolved; no synthetic samples.'};write(LATEST,doc)
 closure=read(CLOSURE,{'domains':[]});domains=[d for d in closure.get('domains') or [] if str(d.get('name') or '').lower()!='monitor metrics'];collected=[x for x in rows if x['state']=='COLLECTED'];domains.append({'name':'Monitor Metrics','state':'COLLECTED' if collected else 'NOT_COLLECTED','records':sum(x.get('records',0) for x in collected),'data':{'metrics':collected,'acquisition_plan':{'queries':len(plan),'states':states}},'error':None,'collected_at':doc['created_at']});closure['domains']=domains;closure['collected_at']=now();write(CLOSURE,closure);return doc
@router.post('/collect')
def api_collect(req:Req):return collect(req)
@router.get('/latest')
def latest():
 if not LATEST.exists():raise HTTPException(404,'No Monitor expansion run exists.')
 return read(LATEST)
