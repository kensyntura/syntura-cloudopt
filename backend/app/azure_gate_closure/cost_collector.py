from __future__ import annotations
import json, shutil, subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import HTTPException
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';CONNECTION=DATA/'azure_provider'/'connection.json';OUT=DATA/'azure_cost';LATEST=OUT/'latest.json'
API='2025-03-01'
def now():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else {}
def selected():
 d=read(CONNECTION);ids=[str(x) for x in d.get('selected_subscription_ids',[]) if x]
 if not ids:raise HTTPException(409,'No Azure subscriptions are selected.')
 return ids
def query(sub:str)->dict[str,Any]:
 exe=shutil.which('az') or shutil.which('az.cmd')
 if not exe:raise HTTPException(503,'Azure CLI not found.')
 uri=f'https://management.azure.com/subscriptions/{sub}/providers/Microsoft.CostManagement/query?api-version={API}'
 body={'type':'ActualCost','timeframe':'MonthToDate','dataset':{'granularity':'None','aggregation':{'totalCost':{'name':'PreTaxCost','function':'Sum'}},'grouping':[{'type':'Dimension','name':'ResourceId'},{'type':'Dimension','name':'ResourceGroupName'},{'type':'Dimension','name':'ServiceName'}]}}
 cp=subprocess.run([exe,'rest','--method','post','--uri',uri,'--body',json.dumps(body,separators=(',',':')),'--only-show-errors','-o','json'],capture_output=True,text=True,timeout=180)
 if cp.returncode:raise HTTPException(502,(cp.stderr or cp.stdout or 'Cost Management query failed')[-5000:])
 return json.loads(cp.stdout or '{}')
def collect():
 records=[];errors=[]
 for sub in selected():
  try:
   r=query(sub);p=r.get('properties') or {};cols=[x.get('name') for x in p.get('columns',[])];
   for row in p.get('rows',[]):
    item={cols[i]:row[i] for i in range(min(len(cols),len(row)))};item['subscriptionId']=sub;records.append(item)
  except HTTPException as e:errors.append({'subscription_id':sub,'error':str(e.detail)})
 norm=[]
 for x in records:
  norm.append({'subscription_id':x.get('subscriptionId'),'resource_id':x.get('ResourceId'),'resource_group':x.get('ResourceGroupName'),'service':x.get('ServiceName'),'cost':x.get('PreTaxCost'),'currency':x.get('Currency')})
 total=sum(float(x.get('cost') or 0) for x in norm if isinstance(x.get('cost'),(int,float)))
 currencies=sorted({str(x.get('currency')) for x in norm if x.get('currency')})
 doc={'release':'CloudOpt Azure 0.7.2','collected_at':now(),'source':'Azure Cost Management Query API','api_version':API,'scope':'selected subscriptions','period':'MonthToDate','records':norm,'summary':{'record_count':len(norm),'total_cost':round(total,2),'currencies':currencies},'collection':{'complete':not errors,'errors':errors},'guardrails':['ActualCost is source evidence, not verified savings.','Provider recommendations are never represented as CloudOpt-verified savings.']}
 OUT.mkdir(parents=True,exist_ok=True);LATEST.write_text(json.dumps(doc,indent=2),encoding='utf-8');return doc

