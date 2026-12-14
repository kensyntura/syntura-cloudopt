from __future__ import annotations
from app.azure_provider.arg_transport import query_all as shared_query_all
import json, shutil, subprocess, tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import HTTPException
from app.azure_provider.collector import selected_scope, CANONICAL_DIR, LATEST, utc_now

ARG_URI="https://management.azure.com/providers/Microsoft.ResourceGraph/resources?api-version=2022-10-01"
ASSIGNMENTS="""PolicyResources | where type =~ 'microsoft.authorization/policyassignments' | project id,name,type,subscriptionId,resourceGroup,properties | order by id asc"""
STATES="""PolicyResources | where type =~ 'microsoft.policyinsights/policystates' | extend complianceState=tostring(properties.complianceState), resourceId=tostring(properties.resourceId), policyAssignmentId=tostring(properties.policyAssignmentId), policyAssignmentScope=tostring(properties.policyAssignmentScope), policyAssignmentName=tostring(properties.policyAssignmentName), policyDefinitionId=tostring(properties.policyDefinitionId), policyDefinitionReferenceId=tostring(properties.policyDefinitionReferenceId) | project id,subscriptionId,resourceId,policyAssignmentId,policyAssignmentScope,policyAssignmentName,policyDefinitionId,policyDefinitionReferenceId,complianceState,properties | order by id asc"""
EXEMPTIONS="""PolicyResources | where type =~ 'microsoft.authorization/policyexemptions' | project id,name,type,subscriptionId,resourceGroup,properties | order by id asc"""

def az_rest(body:dict[str,Any],timeout:int=180)->dict[str,Any]:
 exe=shutil.which('az') or shutil.which('az.cmd')
 if not exe: raise HTTPException(503,'Azure CLI was not found. Install Azure CLI and run az login.')
 with tempfile.NamedTemporaryFile('w',suffix='.json',encoding='utf-8',delete=False) as h:
  json.dump(body,h,ensure_ascii=False); path=Path(h.name)
 try:
  cp=subprocess.run([exe,'rest','--method','post','--uri',ARG_URI,'--body',json.dumps(body,separators=(',',':')),'--only-show-errors','-o','json'],capture_output=True,text=True,timeout=timeout)
 finally:path.unlink(missing_ok=True)
 if cp.returncode: raise HTTPException(502,(cp.stderr or cp.stdout or 'Azure Resource Graph request failed')[-5000:])
 try:return json.loads(cp.stdout or '{}')
 except json.JSONDecodeError as exc: raise HTTPException(502,f'Azure Resource Graph returned invalid JSON: {exc}') from exc

def legacy_query_all(subscriptions:list[str],query:str)->tuple[list[dict[str,Any]],dict[str,Any]]:
 rows=[];token=None;pages=0;reported=None
 while True:
  pages+=1
  if pages>10000:raise HTTPException(500,'Azure Policy paging safety limit exceeded.')
  options={'$top':1000,'resultFormat':'objectArray'}
  if token:options['$skipToken']=token
  r=az_rest({'subscriptions':subscriptions,'query':query,'options':options});data=r.get('data') or []
  if not isinstance(data,list):raise HTTPException(502,'Azure Resource Graph did not return object-array data.')
  rows.extend(x for x in data if isinstance(x,dict))
  if reported is None and r.get('totalRecords') is not None:reported=int(r['totalRecords'])
  token=r.get('$skipToken') or r.get('skipToken')
  if not token:break
 return rows,{'pages':pages,'reported_total':reported,'collected':len(rows),'reconciled':reported is None or reported==len(rows)}

def collect_governance()->dict[str,Any]:
 _,subs=selected_scope()
 if not LATEST.exists():raise HTTPException(409,'Azure canonical inventory is missing. Run 0.6.0-B inventory collection first.')
 doc=json.loads(LATEST.read_text(encoding='utf-8-sig'))
 inventory_scope={str(x.get('subscription_id')) for x in doc.get('subscriptions') or []}
 if set(subs)!=inventory_scope:raise HTTPException(409,'Selected subscription scope changed after inventory collection. Re-run 0.6.0-B inventory before governance collection.')
 errors=[];results={}
 for name,query in [('assignments',ASSIGNMENTS),('states',STATES),('exemptions',EXEMPTIONS)]:
  try:rows,meta=shared_query_all(subs,query)
  except HTTPException as exc:rows=[];meta={'pages':0,'reported_total':None,'collected':0,'reconciled':False};errors.append({'stage':name,'error':str(exc.detail)})
  results[name]=(rows,meta)
 assignments,am=results['assignments'];states,sm=results['states'];exemptions,em=results['exemptions']
 counts=Counter(str(x.get('complianceState') or 'UNKNOWN').upper() for x in states)
 assignment_ids={str(x.get('policyAssignmentId')) for x in states if x.get('policyAssignmentId')}
 resource_ids={str(x.get('resourceId')) for x in states if x.get('resourceId')}
 complete=not errors and all(x['reconciled'] for x in [am,sm,em])
 doc['release']='CloudOpt 0.6.0-C'
 doc['governance']={
  'state':'COLLECTED' if complete else 'COLLECTION_INCOMPLETE',
  'collected_at':utc_now(),
  'policy_assignments':assignments,
  'policy_states':states,
  'policy_exemptions':exemptions,
  'summary':{
   'assignment_count':len(assignments),
   'assignments_with_policy_state':len(assignment_ids),
   'evaluated_resources':len(resource_ids),
   'policy_state_records':len(states),
   'compliant':counts.get('COMPLIANT',0),
   'non_compliant':counts.get('NONCOMPLIANT',0),
   'exempt':counts.get('EXEMPT',0),
   'conflict':counts.get('CONFLICT',0),
   'unknown':sum(v for k,v in counts.items() if k not in {'COMPLIANT','NONCOMPLIANT','EXEMPT','CONFLICT'}),
   'exemption_count':len(exemptions),
  },
  'collection':{'source':'Azure Resource Graph PolicyResources','assignments':am,'states':sm,'exemptions':em,'complete':complete,'errors':errors},
  'guardrails':['Policy evidence is not converted into CloudOpt findings in 0.6.0-C.','EXEMPT remains distinct from COMPLIANT and NONCOMPLIANT.','Collection failures remain evidence limitations.','Governance collection uses the exact subscription scope frozen by the inventory run.']
 }
 doc['collected_at']=utc_now()
 payload=json.dumps(doc,indent=2,ensure_ascii=False,default=str)
 run=CANONICAL_DIR/f"{doc.get('run_id')}-060C.json";run.write_text(payload,encoding='utf-8');LATEST.write_text(payload,encoding='utf-8')
 return doc

def governance_status()->dict[str,Any]:
 if not LATEST.exists():return {'release':'CloudOpt 0.6.0-C','governance':{'state':'NOT_COLLECTED','summary':{},'collection':{'complete':False,'errors':[]}}}
 d=json.loads(LATEST.read_text(encoding='utf-8-sig'))
 return {'release':d.get('release'),'run_id':d.get('run_id'),'tenant_id':d.get('tenant_id'),'governance':d.get('governance') or {'state':'NOT_COLLECTED','summary':{},'collection':{'complete':False,'errors':[]}}}



