from __future__ import annotations
import json, shutil, subprocess, time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import HTTPException
from app.azure_provider.arg_transport import query_all as shared_query_all
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';CONNECTION=DATA/'azure_provider'/'connection.json';CANON=DATA/'azure_canonical_evidence'/'latest.json';COST=DATA/'azure_cost'/'latest.json';WORKLOADS=DATA/'azure_completion'/'workload_profiles.json';OUT=DATA/'azure_full_evidence';LATEST=OUT/'latest.json'
ARG_URI='https://management.azure.com/providers/Microsoft.ResourceGraph/resources?api-version=2022-10-01'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else ({} if default is None else default)
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def selected():
 d=read(CONNECTION);ids=[str(x) for x in d.get('selected_subscription_ids',[]) if x]
 if not ids:raise HTTPException(409,'No Azure subscriptions selected.')
 return ids
def arg(subs, query):
    rows, meta = shared_query_all(subs, query)
    return rows, meta
QUERIES={
 'authorization':"AuthorizationResources | where type in~ ('microsoft.authorization/roleassignments','microsoft.authorization/roledefinitions','microsoft.authorization/classicadministrators') | project id,name,type,subscriptionId,properties",
 'network':"Resources | where type startswith 'microsoft.network/' | project id,name,type,subscriptionId,resourceGroup,location,properties,tags",
 'diagnostics':"Resources | where type =~ 'microsoft.insights/diagnosticsettings' or type =~ 'microsoft.insights/metricalerts' or type =~ 'microsoft.insights/activitylogalerts' or type =~ 'microsoft.insights/actiongroups' | project id,name,type,subscriptionId,resourceGroup,properties",
 'continuity':"AzureBusinessContinuityResources | project id,name,type,subscriptionId,resourceGroup,properties",
 'recovery':"Resources | where type startswith 'microsoft.recoveryservices/' or type startswith 'microsoft.dataprotection/' | project id,name,type,subscriptionId,resourceGroup,properties",
 'keyvault':"Resources | where type =~ 'microsoft.keyvault/vaults' | project id,name,type,subscriptionId,resourceGroup,properties,tags",
 'compute':"Resources | where type =~ 'microsoft.compute/virtualmachines' or type =~ 'microsoft.compute/virtualmachinescalesets' | project id,name,type,subscriptionId,resourceGroup,location,properties,tags",
 'storage':"Resources | where type =~ 'microsoft.storage/storageaccounts' | project id,name,type,subscriptionId,resourceGroup,location,properties,tags",
 'appservice_config':"AppServiceResources | where type =~ 'microsoft.web/sites/config' | project id,name,type,subscriptionId,resourceGroup,properties",
 'alerts':"AlertsManagementResources | project id,name,type,properties",
}
def collect():
 subs=selected();domains={};errors=[];meta={}
 for name,q in QUERIES.items():
  try:rows,m=arg(subs,q);domains[name]=rows;meta[name]=m
  except HTTPException as e:domains[name]=[];meta[name]={'complete':False};errors.append({'domain':name,'error':str(e.detail)})
 c=read(CANON);profiles=(read(WORKLOADS,{'profiles':[]}).get('profiles') or []);cost=read(COST)
 doc={'release':'CloudOpt Azure 0.7.3','collected_at':now(),'subscription_ids':subs,'domains':domains,'canonical':{'release':c.get('release'),'inventory_present':bool(c)},'workload_context':profiles,'cost':cost,'collection':{'complete':not errors,'errors':errors,'meta':meta},'guardrails':['Full evidence closure uses collected evidence to determine applicability.','Missing evidence triggers collection/error management and is never converted to PASS or FAIL.','NOT_APPLICABLE requires an evidence-backed tenant reason.']}
 save(LATEST,doc);return doc

