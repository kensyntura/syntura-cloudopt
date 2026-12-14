from __future__ import annotations
import json, urllib.request, urllib.error, urllib.parse, uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.cloudopt_connections.azure import _token, connection_status
from app.azure_provider.collector import LATEST as CANON

router=APIRouter(prefix='/api/azure/evidence-closure',tags=['Azure Evidence Closure'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';ROOT=DATA/'azure_evidence_closure';LATEST=ROOT/'latest.json';ATTEST=ROOT/'customer_evidence.json'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default=None):
 if not p.exists():return {} if default is None else default
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def http_json(url:str,token:str):
 req=urllib.request.Request(url,headers={'Authorization':f'Bearer {token}','Accept':'application/json'})
 try:
  with urllib.request.urlopen(req,timeout=120) as r:return json.loads(r.read().decode('utf-8'))
 except urllib.error.HTTPError as e:
  detail=e.read().decode('utf-8',errors='replace');raise HTTPException(e.code,detail[-3000:])
def classify(exc:HTTPException):return 'PERMISSION_REQUIRED' if exc.status_code in {401,403} else 'NOT_AVAILABLE' if exc.status_code in {400,404} else 'ERROR'
def item(name,state,records=0,error=None,data=None):return {'name':name,'state':state,'records':records,'error':error,'data':data}
def collect():
 t=_token();
 if not t:raise HTTPException(401,'Azure delegated connection is not active.')
 access=str(t['access_token']);c=connection_status();subs=c.get('subscriptions')or[];canon=read(Path(CANON),{});resources=((canon.get('inventory')or{}).get('resources')or[]);out=[]
 # RBAC via ARM, per subscription
 rbac=[]
 try:
  for s in subs:
   sid=s.get('subscription_id');d=http_json(f'https://management.azure.com/subscriptions/{sid}/providers/Microsoft.Authorization/roleAssignments?api-version=2022-04-01',access);rbac.extend(d.get('value')or[])
  out.append(item('RBAC','COLLECTED',len(rbac),data=rbac))
 except HTTPException as e:out.append(item('RBAC',classify(e),error=str(e.detail)))
 # Activity Log: 30-day subscription history
 activity=[];start=(datetime.now(timezone.utc)-timedelta(days=30)).strftime('%Y-%m-%dT%H:%M:%SZ');flt=urllib.parse.quote(f"eventTimestamp ge '{start}'")
 try:
  for s in subs:
   sid=s.get('subscription_id');d=http_json(f'https://management.azure.com/subscriptions/{sid}/providers/microsoft.insights/eventtypes/management/values?api-version=2015-04-01&$filter={flt}',access);activity.extend(d.get('value')or[])
  out.append(item('Activity Log','COLLECTED',len(activity),data=activity[:5000]))
 except HTTPException as e:out.append(item('Activity Log',classify(e),error=str(e.detail)))
 # Diagnostic settings per resource. Honest partial collection on individual unsupported resources.
 diagnostics=[];diag_errors=[]
 for r in resources[:500]:
  rid=r.get('id')
  if not rid:continue
  try:
   encoded_rid=urllib.parse.quote(str(rid),safe='/');d=http_json(f'https://management.azure.com{encoded_rid}/providers/microsoft.insights/diagnosticSettings?api-version=2021-05-01-preview',access);diagnostics.extend(d.get('value')or[])
  except HTTPException as e:diag_errors.append({'resource_id':rid,'state':classify(e),'error':str(e.detail)})
 out.append(item('Diagnostic Settings','COLLECTED' if diagnostics or not resources else 'NOT_AVAILABLE',len(diagnostics),error=diag_errors[:100],data=diagnostics))
 # Resource Health availability statuses
 health=[]
 try:
  for s in subs:
   sid=s.get('subscription_id');d=http_json(f'https://management.azure.com/subscriptions/{sid}/providers/Microsoft.ResourceHealth/availabilityStatuses?api-version=2022-10-01',access);health.extend(d.get('value')or[])
  out.append(item('Resource Health','COLLECTED',len(health),data=health))
 except HTTPException as e:out.append(item('Resource Health',classify(e),error=str(e.detail)))
 # Cost: query actual cost 30d. If provider/permission not available keep explicit.
 costs=[]
 try:
  end=datetime.now(timezone.utc).date();startd=end-timedelta(days=30)
  body=json.dumps({'type':'ActualCost','timeframe':'Custom','timePeriod':{'from':startd.isoformat()+'T00:00:00Z','to':end.isoformat()+'T23:59:59Z'},'dataset':{'granularity':'Daily','aggregation':{'totalCost':{'name':'PreTaxCost','function':'Sum'}},'grouping':[{'type':'Dimension','name':'ResourceId'},{'type':'Dimension','name':'ServiceName'}]}}).encode()
  for s in subs:
   sid=s.get('subscription_id');url=f'https://management.azure.com/subscriptions/{sid}/providers/Microsoft.CostManagement/query?api-version=2023-03-01';req=urllib.request.Request(url,data=body,method='POST',headers={'Authorization':f'Bearer {access}','Content-Type':'application/json'});resp=json.loads(urllib.request.urlopen(req,timeout=180).read().decode());props=resp.get('properties')or{};cols=[x.get('name') for x in props.get('columns')or[]];costs += [dict(zip(cols,row)) for row in props.get('rows')or[]]
  out.append(item('Cost Management','COLLECTED',len(costs),data=costs))
 except urllib.error.HTTPError as e:out.append(item('Cost Management','PERMISSION_REQUIRED' if e.code in {401,403} else 'ERROR',error=e.read().decode(errors='replace')[-3000:]))
 except Exception as e:out.append(item('Cost Management','ERROR',error=str(e)))
 # Monitor metrics is per-resource and metric namespace dependent; expose accurate acquisition readiness rather than fabricate data.
 out.append(item('Monitor Metrics','NOT_COLLECTED',0,error='Metric namespace discovery and metric-definition binding are required before collection.'))
 # Entra/PIM require Microsoft Graph tokens/scopes, not the ARM token used here.
 out.append(item('Entra','PERMISSION_REQUIRED',0,error='Microsoft Graph delegated/application permissions and a Graph token are required.'))
 out.append(item('PIM','PERMISSION_REQUIRED',0,error='Microsoft Graph role-management permissions are required.'))
 # Backup is provider-specific and requires protected item discovery by vault type. Keep honest pending state.
 out.append(item('Backup','NOT_COLLECTED',0,error='Recovery Services/Backup vault discovery and protected-item collectors are required.'))
 doc={'release':'CloudOpt Azure 1.0 Production Build B','run_id':'AZEVC-'+uuid.uuid4().hex[:12].upper(),'source_run_id':canon.get('run_id'),'collected_at':now(),'tenant_id':c.get('tenant_id'),'subscriptions':subs,'domains':out,'summary':{'counts':{}},'truth_guardrail':'Unavailable or uncollected evidence never becomes FAIL.'}
 for x in out:doc['summary']['counts'][x['state']]=doc['summary']['counts'].get(x['state'],0)+1
 write(LATEST,doc);return doc
class EvidenceIn(BaseModel):customer_id:str;environment_id:str;control_id:str;requirement:str;evidence_type:str;value:str;valid_until:str|None=None
@router.post('/customer-evidence')
def add_customer_evidence(v:EvidenceIn):
 rows=read(ATTEST,[]);x={'evidence_id':'AZCE-'+uuid.uuid4().hex[:12].upper(),'created_at':now(),'state':'SUBMITTED',**v.model_dump()};rows.append(x);write(ATTEST,rows);return x
@router.get('/customer-evidence')
def customer_evidence(customer_id:str,environment_id:str):return {'evidence':[x for x in read(ATTEST,[]) if x.get('customer_id')==customer_id and x.get('environment_id')==environment_id]}
@router.post('/collect')
def collect_api():return collect()
@router.get('/latest')
def latest():return read(LATEST,{'state':'NOT_RUN','domains':[]})
@router.get('/gate')
def gate():
 res=read(DATA/'azure_product_resolution'/'latest.json',{});cov=res.get('coverage')or{};resolved=float(cov.get('resolved_evidence_coverage_pct')or 0);return {'gate':'G3_evidence_quality','threshold_pct':90.0,'resolved_evidence_coverage_pct':resolved,'state':'PASS' if resolved>=90 else 'BLOCKED','remaining_pct':max(0,round(90-resolved,2)),'dynamic':True}

