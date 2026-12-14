from __future__ import annotations
from app.azure_provider.arg_transport import query_all as shared_query_all
import json, shutil, subprocess, tempfile
from collections import Counter
from pathlib import Path
from typing import Any
from fastapi import HTTPException
from app.azure_provider.collector import selected_scope, CANONICAL_DIR, LATEST, utc_now

ARG_URI="https://management.azure.com/providers/Microsoft.ResourceGraph/resources?api-version=2022-10-01"
ADVISOR_QUERY="""
advisorresources
| project id, name, type, subscriptionId, resourceGroup, properties
| order by id asc
""".strip()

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
  if pages>10000:raise HTTPException(500,'Azure Advisor paging safety limit exceeded.')
  options={'$top':1000,'resultFormat':'objectArray'}
  if token:options['$skipToken']=token
  r=az_rest({'subscriptions':subscriptions,'query':ADVISOR_QUERY,'options':options});data=r.get('data') or []
  if not isinstance(data,list):raise HTTPException(502,'Azure Resource Graph did not return object-array data.')
  rows.extend(x for x in data if isinstance(x,dict))
  if reported is None and r.get('totalRecords') is not None:reported=int(r['totalRecords'])
  token=r.get('$skipToken') or r.get('skipToken')
  if not token:break
 return rows,{'pages':pages,'reported_total':reported,'collected':len(rows),'reconciled':reported is None or reported==len(rows)}

def norm(value:Any,default='UNKNOWN')->str:
 text=str(value or default).strip()
 return text.upper().replace(' ','_')

def collect_advisor()->dict[str,Any]:
 _,subs=selected_scope()
 if not LATEST.exists():raise HTTPException(409,'Azure canonical evidence is missing. Run inventory and governance collection first.')
 doc=json.loads(LATEST.read_text(encoding='utf-8-sig'))
 frozen={str(x.get('subscription_id')) for x in doc.get('subscriptions') or []}
 if set(subs)!=frozen:raise HTTPException(409,'Selected subscription scope changed after inventory collection. Re-run inventory before Advisor collection.')
 gov=doc.get('governance') or {}
 if gov.get('state') not in {'COLLECTED','COLLECTION_INCOMPLETE'}:raise HTTPException(409,'Azure governance evidence is missing. Run 0.6.0-C governance collection first.')
 errors=[]
 try:records,meta=shared_query_all(subs,ADVISOR_QUERY)
 except HTTPException as exc:records=[];meta={'pages':0,'reported_total':None,'collected':0,'reconciled':False};errors.append({'stage':'advisorresources','error':str(exc.detail)})
 recommendations=[];scores=[];configurations=[];metadata=[];other=[]
 for row in records:
  typ=str(row.get('type') or '').lower()
  props=row.get('properties') or {}
  if typ=='microsoft.advisor/recommendations':
   status=norm(props.get('recommendationStatus') or 'New')
   recommendations.append({**row,'recommendation_status':status,'category':norm(props.get('category') or props.get('recommendationCategory')),'impact':norm(props.get('impact') or props.get('recommendationImpact')),'affected_resource_id':props.get('resourceMetadata',{}).get('resourceId') if isinstance(props.get('resourceMetadata'),dict) else None,'recommendation_type_id':props.get('recommendationTypeId')})
  elif typ=='microsoft.advisor/advisorscore':scores.append(row)
  elif typ=='microsoft.advisor/configurations':configurations.append(row)
  elif typ=='microsoft.advisor/metadata':metadata.append(row)
  else:other.append(row)
 status_counts=Counter(x['recommendation_status'] for x in recommendations)
 category_counts=Counter(x['category'] for x in recommendations if x['recommendation_status'] in {'NEW','INPROGRESS','IN_PROGRESS'})
 impact_counts=Counter(x['impact'] for x in recommendations if x['recommendation_status'] in {'NEW','INPROGRESS','IN_PROGRESS'})
 affected={str(x.get('affected_resource_id')) for x in recommendations if x.get('affected_resource_id') and x['recommendation_status'] in {'NEW','INPROGRESS','IN_PROGRESS'}}
 active=sum(status_counts.get(x,0) for x in ['NEW','INPROGRESS','IN_PROGRESS'])
 complete=not errors and meta['reconciled']
 doc['release']='CloudOpt 0.6.0-D'
 doc['advisor']={'state':'COLLECTED' if complete else 'COLLECTION_INCOMPLETE','collected_at':utc_now(),'recommendations':recommendations,'scores':scores,'configurations':configurations,'metadata':metadata,'other_records':other,'summary':{'record_count':len(records),'recommendation_count':len(recommendations),'active_recommendations':active,'affected_resources':len(affected),'scores':len(scores),'configurations':len(configurations),'metadata_records':len(metadata),'by_status':dict(sorted(status_counts.items())),'active_by_category':dict(sorted(category_counts.items())),'active_by_impact':dict(sorted(impact_counts.items()))},'collection':{'source':'Azure Resource Graph AdvisorResources','complete':complete,'query':meta,'errors':errors},'guardrails':['Advisor recommendations are optimization evidence, not CloudOpt findings.','Advisor cost recommendations are not verified savings.','Recommendation lifecycle uses properties.recommendationStatus.','Completed, postponed, and dismissed recommendations remain distinct from active recommendations.','Collection failures remain evidence limitations.']}
 doc['collected_at']=utc_now();payload=json.dumps(doc,indent=2,ensure_ascii=False,default=str)
 run=CANONICAL_DIR/f"{doc.get('run_id')}-060D.json";run.write_text(payload,encoding='utf-8');LATEST.write_text(payload,encoding='utf-8')
 return doc

def advisor_status()->dict[str,Any]:
 if not LATEST.exists():return {'release':'CloudOpt 0.6.0-D','advisor':{'state':'NOT_COLLECTED','summary':{},'collection':{'complete':False,'errors':[]}}}
 d=json.loads(LATEST.read_text(encoding='utf-8-sig'))
 return {'release':d.get('release'),'run_id':d.get('run_id'),'tenant_id':d.get('tenant_id'),'advisor':d.get('advisor') or {'state':'NOT_COLLECTED','summary':{},'collection':{'complete':False,'errors':[]}}}




