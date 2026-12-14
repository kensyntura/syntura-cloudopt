from __future__ import annotations
import json,urllib.request,urllib.error,urllib.parse,uuid
from datetime import datetime,timezone,timedelta
from pathlib import Path
from fastapi import APIRouter,HTTPException
from app.cloudopt_connections.azure import _token

router=APIRouter(prefix='/api/azure/monitor-diagnostics',tags=['Azure Monitor and Diagnostics Evidence'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';CANON=DATA/'azure_canonical_evidence'/'latest.json';CLOSURE=DATA/'azure_evidence_closure'/'latest.json';ROOT=DATA/'azure_monitor_diagnostics';LATEST=ROOT/'latest.json'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default=None):
 if not p.exists():return {} if default is None else default
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def get(url,token):
 req=urllib.request.Request(url,headers={'Authorization':f'Bearer {token}','Accept':'application/json'})
 try:
  with urllib.request.urlopen(req,timeout=120) as r:return r.status,json.loads(r.read().decode())
 except urllib.error.HTTPError as e:return e.code,{'error':e.read().decode(errors='replace')[-2000:]}
def enc(rid):return urllib.parse.quote(str(rid),safe='/')
def collect():
 t=_token()
 if not t:raise HTTPException(401,'Azure delegated connection is not active.')
 token=str(t['access_token']);canon=read(CANON,{});resources=((canon.get('inventory')or{}).get('resources')or[])
 if not str(canon.get('run_id')or'').startswith('AZLIVE-'):raise HTTPException(409,'Canonical evidence is not AZLIVE.')
 metric_resources=[];metric_records=[];diagnostic_records=[];diag_cap=[]
 end=datetime.now(timezone.utc);start=end-timedelta(days=30);timespan=f"{start.strftime('%Y-%m-%dT%H:%M:%SZ')}/{end.strftime('%Y-%m-%dT%H:%M:%SZ')}"
 for r in resources:
  rid=r.get('id');rtype=str(r.get('type')or'').lower()
  if not rid:continue
  erid=enc(rid)
  # Microsoft documents metric definition discovery at resourceUri/providers/Microsoft.Insights/metricDefinitions.
  code,defs=get(f'https://management.azure.com{erid}/providers/Microsoft.Insights/metricDefinitions?api-version=2023-10-01',token)
  if code==200:
   values=defs.get('value')or[];metric_resources.append({'resource_id':rid,'resource_type':rtype,'state':'SUPPORTED','metric_definitions':len(values)})
   # Collect a bounded set of supported metrics. Use definition-provided aggregation and a 30-day time window.
   for md in values[:12]:
    name=((md.get('name')or{}).get('value'));agg=str(md.get('primaryAggregationType')or'Average')
    if not name:continue
    query=urllib.parse.urlencode({'api-version':'2023-10-01','metricnames':name,'timespan':timespan,'interval':'PT1H','aggregation':agg})
    mc,m=get(f'https://management.azure.com{erid}/providers/Microsoft.Insights/metrics?{query}',token)
    if mc!=200:continue
    for series in m.get('value')or[]:
     samples=[]
     for ts in series.get('timeseries')or[]:
      for point in ts.get('data')or[]:
       val=point.get(agg.lower())
       if val is not None:samples.append(val)
     metric_records.append({'resource_id':rid,'resource_type':rtype,'namespace':md.get('namespace'),'metric_name':name,'aggregation':agg,'window':'P30D','start':start.isoformat(),'end':end.isoformat(),'samples':len(samples),'coverage_pct':round(min(100,len(samples)/720*100),2),'value':(sum(samples)/len(samples)) if samples and agg.lower()=='average' else (max(samples) if samples else None),'unit':md.get('unit')})
  elif code in {400,404}:
   metric_resources.append({'resource_id':rid,'resource_type':rtype,'state':'NOT_APPLICABLE','metric_definitions':0})
  elif code in {401,403}:metric_resources.append({'resource_id':rid,'resource_type':rtype,'state':'PERMISSION_REQUIRED','metric_definitions':0})
  else:metric_resources.append({'resource_id':rid,'resource_type':rtype,'state':'ERROR','metric_definitions':0,'error':defs.get('error')})
  # Diagnostic Settings capability and current settings.
  dc,dd=get(f'https://management.azure.com{erid}/providers/microsoft.insights/diagnosticSettings?api-version=2021-05-01-preview',token)
  if dc==200:
   rows=dd.get('value')or[];diag_cap.append({'resource_id':rid,'resource_type':rtype,'state':'SUPPORTED','configured':bool(rows),'settings':len(rows)});diagnostic_records.extend(rows)
  elif dc in {400,404} and 'ResourceTypeNotSupported' in str(dd):diag_cap.append({'resource_id':rid,'resource_type':rtype,'state':'NOT_APPLICABLE','configured':False,'settings':0})
  elif dc in {401,403}:diag_cap.append({'resource_id':rid,'resource_type':rtype,'state':'PERMISSION_REQUIRED','configured':False,'settings':0})
  else:diag_cap.append({'resource_id':rid,'resource_type':rtype,'state':'ERROR','configured':False,'settings':0,'error':dd.get('error')})
 doc={'release':'CloudOpt Azure Production Monitor + Diagnostics Evidence','run_id':'AZMON-'+uuid.uuid4().hex[:12].upper(),'source_run_id':canon.get('run_id'),'collected_at':now(),'monitor':{'state':'COLLECTED' if metric_records else 'NOT_AVAILABLE','resources':metric_resources,'records':metric_records,'record_count':len(metric_records),'supported_resources':sum(x['state']=='SUPPORTED' for x in metric_resources),'not_applicable_resources':sum(x['state']=='NOT_APPLICABLE' for x in metric_resources)},'diagnostics':{'state':'COLLECTED','resources':diag_cap,'records':diagnostic_records,'record_count':len(diagnostic_records),'supported_resources':sum(x['state']=='SUPPORTED' for x in diag_cap),'configured_resources':sum(x.get('configured') is True for x in diag_cap),'not_applicable_resources':sum(x['state']=='NOT_APPLICABLE' for x in diag_cap)},'truth_guardrail':'Unsupported metrics and Diagnostic Settings capability are NOT_APPLICABLE at resource level, never missing evidence or FAIL.'};write(LATEST,doc)
 # Merge only these source domains into Evidence Closure without replacing other collected sources.
 closure=read(CLOSURE,{});domains=closure.get('domains')or[];domains=[x for x in domains if x.get('name') not in {'Monitor Metrics','Diagnostic Settings'}];domains += [{'name':'Monitor Metrics','state':doc['monitor']['state'],'records':doc['monitor']['record_count'],'data':doc['monitor']['records'],'resource_capability':doc['monitor']['resources'],'collected_at':doc['collected_at']},{'name':'Diagnostic Settings','state':doc['diagnostics']['state'],'records':doc['diagnostics']['record_count'],'data':doc['diagnostics']['records'],'resource_capability':doc['diagnostics']['resources'],'collected_at':doc['collected_at']}];closure['domains']=domains;closure['monitor_diagnostics_run_id']=doc['run_id'];write(CLOSURE,closure);return doc
@router.post('/collect')
def collect_api():return collect()
@router.get('/latest')
def latest():return read(LATEST,{'state':'NOT_RUN'})
