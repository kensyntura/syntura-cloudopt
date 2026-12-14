from __future__ import annotations
import json,shutil,subprocess,time
from datetime import datetime,timezone
from pathlib import Path
from fastapi import HTTPException
from app.azure_provider.arg_transport import query_all
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';CONNECTION=DATA/'azure_provider'/'connection.json';OUT=DATA/'azure_final_evidence';LATEST=OUT/'latest.json';WORKLOADS=DATA/'azure_completion'/'workload_profiles.json'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else ({} if default is None else default)
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def subs():return [str(x) for x in read(CONNECTION).get('selected_subscription_ids',[]) if x]
def az_json(args):
 exe=shutil.which('az') or shutil.which('az.cmd')
 if not exe:raise RuntimeError('Azure CLI not found')
 for attempt,delay in enumerate((0,3,10),1):
  if delay:time.sleep(delay)
  cp=subprocess.run([exe]+args+['--only-show-errors','-o','json'],capture_output=True,text=True,timeout=180)
  if cp.returncode==0:return json.loads(cp.stdout or 'null')
  err=cp.stderr or cp.stdout or ''
  if '429' not in err and 'Too Many Requests' not in err:break
 raise RuntimeError(err[-5000:] or 'Azure CLI command failed')
def graph(endpoint):return az_json(['rest','--method','get','--uri','https://graph.microsoft.com/v1.0'+endpoint])
def collect():
 selected=subs();errors=[];e={}
 # ARM / ARG sources
 queries={
 'locks':"Resources | where type =~ 'microsoft.authorization/locks' | project id,name,type,subscriptionId,resourceGroup,properties",
 'management_groups':"ResourceContainers | where type =~ 'microsoft.management/managementgroups' | project id,name,type,properties",
 'subscriptions':"ResourceContainers | where type =~ 'microsoft.resources/subscriptions' | project id,name,type,subscriptionId,properties",
 'network_rules':"Resources | where type =~ 'microsoft.network/networksecuritygroups' or type =~ 'microsoft.network/routetables' or type =~ 'microsoft.network/privateendpoints' | project id,name,type,subscriptionId,resourceGroup,properties",
 'autoscale':"Resources | where type =~ 'microsoft.insights/autoscalesettings' | project id,name,type,subscriptionId,resourceGroup,properties",
 }
 for k,q in queries.items():
  try:e[k]=query_all(selected,q)[0]
  except Exception as ex:e[k]=[];errors.append({'domain':k,'error':str(ex)})
 # Defender pricing/plans per subscription
 plans=[]
 for s in selected:
  try:
   rows=az_json(['rest','--method','get','--uri',f'https://management.azure.com/subscriptions/{s}/providers/Microsoft.Security/pricings?api-version=2024-01-01']) or {};plans.extend([{**x,'subscriptionId':s} for x in rows.get('value',[])])
  except Exception as ex:errors.append({'domain':'defender_plans','subscription_id':s,'error':str(ex)})
 e['defender_plans']=plans
 # Microsoft Graph final identity evidence. Permissions may legitimately be blocked; retain exact error.
 graph_calls={
  'service_principals':'/servicePrincipals?$select=id,displayName,appId,servicePrincipalType,accountEnabled,passwordCredentials,keyCredentials',
  'applications':'/applications?$select=id,displayName,appId,passwordCredentials,keyCredentials',
  'conditional_access':'/identity/conditionalAccess/policies?$select=id,displayName,state,conditions,grantControls',
 }
 for k,ep in graph_calls.items():
  try:r=graph(ep) or {};e[k]=r.get('value',[])
  except Exception as ex:e[k]=[];errors.append({'domain':k,'error':str(ex)})
 # Workload context is CloudOpt customer evidence, never inferred.
 e['workloads']=(read(WORKLOADS,{'profiles':[]}).get('profiles') or [])
 doc={'release':'CloudOpt Azure 0.7.5','collected_at':now(),'evidence':e,'collection':{'complete':not errors,'errors':errors},'guardrails':['Microsoft Entra facts are collected from Microsoft Graph and are never inferred from Azure RBAC.','Business RTO/RPO/restore evidence comes from CloudOpt workload profiles and is never fabricated.','Collection failures remain blockers until resolved or the control is evidence-backed NOT_APPLICABLE.']};save(LATEST,doc);return doc


