from __future__ import annotations
from app.azure_provider.arg_transport import query_all as shared_query_all
import json, shutil, subprocess, tempfile
from collections import Counter
from pathlib import Path
from typing import Any
from fastapi import HTTPException
from app.azure_provider.collector import selected_scope, CANONICAL_DIR, LATEST, utc_now

ARG_URI="https://management.azure.com/providers/Microsoft.ResourceGraph/resources?api-version=2022-10-01"
SECURITY_QUERY="""SecurityResources | project id,name,type,subscriptionId,resourceGroup,location,properties | order by id asc"""

def az_rest(body:dict[str,Any],timeout:int=180)->dict[str,Any]:
 exe=shutil.which('az') or shutil.which('az.cmd')
 if not exe:raise HTTPException(503,'Azure CLI was not found. Install Azure CLI and run az login.')
 with tempfile.NamedTemporaryFile('w',suffix='.json',encoding='utf-8',delete=False) as h:
  json.dump(body,h,ensure_ascii=False);path=Path(h.name)
 try:
  cp=subprocess.run([exe,'rest','--method','post','--uri',ARG_URI,'--body',json.dumps(body,separators=(',',':')),'--only-show-errors','-o','json'],capture_output=True,text=True,timeout=timeout)
 finally:path.unlink(missing_ok=True)
 if cp.returncode:raise HTTPException(502,(cp.stderr or cp.stdout or 'Azure Resource Graph request failed')[-5000:])
 try:return json.loads(cp.stdout or '{}')
 except json.JSONDecodeError as exc:raise HTTPException(502,f'Azure Resource Graph returned invalid JSON: {exc}') from exc

def legacy_query_all(subscriptions:list[str])->tuple[list[dict[str,Any]],dict[str,Any]]:
 rows=[];token=None;pages=0;reported=None
 while True:
  pages+=1
  if pages>10000:raise HTTPException(500,'Defender paging safety limit exceeded.')
  options={'$top':1000,'resultFormat':'objectArray'}
  if token:options['$skipToken']=token
  r=az_rest({'subscriptions':subscriptions,'query':SECURITY_QUERY,'options':options});data=r.get('data') or []
  if not isinstance(data,list):raise HTTPException(502,'Azure Resource Graph did not return object-array data.')
  rows.extend(x for x in data if isinstance(x,dict))
  if reported is None and r.get('totalRecords') is not None:reported=int(r['totalRecords'])
  token=r.get('$skipToken') or r.get('skipToken')
  if not token:break
 return rows,{'pages':pages,'reported_total':reported,'collected':len(rows),'reconciled':reported is None or reported==len(rows)}

def nested(d:Any,*keys,default=None):
 for k in keys:
  if not isinstance(d,dict):return default
  d=d.get(k)
 return default if d is None else d

def norm(v:Any,default='UNKNOWN')->str:return str(v or default).strip().upper().replace(' ','_')

def collect_defender()->dict[str,Any]:
 _,subs=selected_scope()
 if not LATEST.exists():raise HTTPException(409,'Azure canonical evidence is missing. Run earlier Azure evidence stages first.')
 doc=json.loads(LATEST.read_text(encoding='utf-8-sig'))
 frozen={str(x.get('subscription_id')) for x in doc.get('subscriptions') or []}
 if set(subs)!=frozen:raise HTTPException(409,'Selected subscription scope changed. Re-run inventory before Defender collection.')
 if (doc.get('advisor') or {}).get('state') not in {'COLLECTED','COLLECTION_INCOMPLETE'}:raise HTTPException(409,'Azure Advisor evidence is missing. Run 0.6.0-D first.')
 errors=[]
 try:records,meta=shared_query_all(subs,SECURITY_QUERY)
 except HTTPException as exc:records=[];meta={'pages':0,'reported_total':None,'collected':0,'reconciled':False};errors.append({'stage':'securityresources','error':str(exc.detail)})
 assessments=[];scores=[];controls=[];alerts=[];regulatory=[];other=[]
 for row in records:
  typ=str(row.get('type') or '').lower();p=row.get('properties') or {}
  if typ=='microsoft.security/assessments':
   code=norm(nested(p,'status','code',default=p.get('status')))
   rid=nested(p,'resourceDetails','Id',default=nested(p,'resourceDetails','id'))
   assessments.append({**row,'assessment_status':code,'affected_resource_id':rid,'severity':norm(nested(p,'metadata','severity',default=p.get('severity'))),'display_name':nested(p,'displayName',default=nested(p,'metadata','displayName'))})
  elif typ=='microsoft.security/securescores':scores.append(row)
  elif typ=='microsoft.security/securescores/securescorecontrols':controls.append(row)
  elif typ=='microsoft.security/locations/alerts':alerts.append({**row,'alert_status':norm(p.get('Status') or p.get('status')),'severity':norm(p.get('Severity') or p.get('severity'))})
  elif 'regulatorycompliancestandards' in typ:regulatory.append(row)
  else:other.append(row)
 states=Counter(x['assessment_status'] for x in assessments);sevs=Counter(x['severity'] for x in assessments if x['assessment_status'] in {'UNHEALTHY','NONCOMPLIANT','NON_COMPLIANT'})
 affected={str(x.get('affected_resource_id')) for x in assessments if x.get('affected_resource_id') and x['assessment_status'] in {'UNHEALTHY','NONCOMPLIANT','NON_COMPLIANT'}}
 active=[x for x in alerts if x['alert_status']=='ACTIVE'];alert_sev=Counter(x['severity'] for x in active)
 complete=not errors and meta['reconciled']
 doc['release']='CloudOpt 0.6.0-E'
 doc['defender']={'state':'COLLECTED' if complete else 'COLLECTION_INCOMPLETE','collected_at':utc_now(),'score_model':'Azure Resource Graph SecurityResources (classic Defender for Cloud evidence; not CloudOpt posture score)','assessments':assessments,'secure_scores':scores,'secure_score_controls':controls,'alerts':alerts,'regulatory_compliance':regulatory,'other_security_records':other,'summary':{'record_count':len(records),'assessment_count':len(assessments),'healthy':states.get('HEALTHY',0),'unhealthy':states.get('UNHEALTHY',0)+states.get('NONCOMPLIANT',0)+states.get('NON_COMPLIANT',0),'not_applicable':states.get('NOTAPPLICABLE',0)+states.get('NOT_APPLICABLE',0),'unknown':sum(v for k,v in states.items() if k not in {'HEALTHY','UNHEALTHY','NONCOMPLIANT','NON_COMPLIANT','NOTAPPLICABLE','NOT_APPLICABLE'}),'affected_resources':len(affected),'unhealthy_by_severity':dict(sorted(sevs.items())),'secure_score_records':len(scores),'secure_score_controls':len(controls),'alert_count':len(alerts),'active_alerts':len(active),'active_alerts_by_severity':dict(sorted(alert_sev.items())),'regulatory_records':len(regulatory)},'collection':{'source':'Azure Resource Graph SecurityResources','complete':complete,'query':meta,'errors':errors},'guardrails':['Defender assessments are security evidence, not CloudOpt findings.','Unhealthy assessment state requires applicability and evidence correlation before confirmation.','Not applicable remains distinct from unhealthy.','Secure Score is retained as Defender evidence and is not CloudOpt posture.','Collection failures remain evidence limitations.']}
 doc['collected_at']=utc_now();payload=json.dumps(doc,indent=2,ensure_ascii=False,default=str)
 (CANONICAL_DIR/f"{doc.get('run_id')}-060E.json").write_text(payload,encoding='utf-8');LATEST.write_text(payload,encoding='utf-8');return doc

def defender_status()->dict[str,Any]:
 if not LATEST.exists():return {'release':'CloudOpt 0.6.0-E','defender':{'state':'NOT_COLLECTED','summary':{},'collection':{'complete':False,'errors':[]}}}
 d=json.loads(LATEST.read_text(encoding='utf-8-sig'));return {'release':d.get('release'),'run_id':d.get('run_id'),'tenant_id':d.get('tenant_id'),'defender':d.get('defender') or {'state':'NOT_COLLECTED','summary':{},'collection':{'complete':False,'errors':[]}}}




