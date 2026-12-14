"""CloudOpt Cost Optimization RC1.4: canonical inventory binding, no financial claims."""
from pathlib import Path
from datetime import datetime,timezone
import json,re,sys

RID=re.compile(r'^/subscriptions/[^/]+/resourcegroups/[^/]+/providers/[^/]+/.+',re.I)
def key(x):return str(x or '').strip().rstrip('/').lower()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def rid(row):
 if not isinstance(row,dict):return None
 for f in ('resource_id','resourceId','id','key'):
  v=row.get(f)
  if isinstance(v,str) and RID.match(v):return v
 return None
def sku(row):
 s=row.get('sku')
 if isinstance(s,dict):return s.get('name') or None
 if isinstance(s,str):return s or None
 return row.get('skuName') or row.get('vmSize') or None

def run(root):
 root=Path(root);data=root/'backend'/'data'
 p=data/'azure_canonical_evidence'/'latest.json'
 if not p.is_file():raise FileNotFoundError('Canonical Azure inventory not found: '+str(p))
 source=read(p);inv=source.get('inventory',{})
 rows=inv.get('resources',[]) if isinstance(inv,dict) else []
 if not isinstance(rows,list):raise ValueError('Canonical inventory.resources must be an array')
 resources={};invalid=0
 for row in rows:
  r=rid(row)
  if not r:invalid+=1;continue
  k=key(r)
  if k in resources:continue
  resources[k]={'resource_id':r,'name':row.get('name') or r.split('/')[-1],
    'subscription_id':row.get('subscriptionId') or r.split('/')[2],
    'resource_group':row.get('resourceGroup') or r.split('/')[4],
    'resource_type':row.get('type'),'location':row.get('location'),
    'current_sku':sku(row),'inventory_provenance':'azure_canonical_evidence/latest.json'}
 monitor=data/'azure_monitor_expansion_v2'/'latest.json';linked=set();usable={};unsupported=0
 if monitor.is_file():
  m=read(monitor)
  for row in m.get('metrics',[]) if isinstance(m.get('metrics'),list) else []:
   r=rid(row)
   if not r:continue
   k=key(r);linked.add(k)
   state=str(row.get('state','')).upper()
   if state in ('NOT_SUPPORTED','ERROR','FAILED','PERMISSION_REQUIRED'):unsupported+=1;continue
   values=row.get('values');points=values if isinstance(values,list) else []
   numeric=[x for x in points if isinstance(x,(int,float)) and not isinstance(x,bool)]
   if state in ('COLLECTED','SUCCESS','SUCCEEDED') and numeric and row.get('metric_name') and row.get('unit') and row.get('aggregation'):
    usable.setdefault(k,[]).append({'metric':row['metric_name'],'points':len(numeric),'unit':row['unit'],'aggregation':row['aggregation']})
 output=[]
 for k,v in sorted(resources.items()):
  missing=[]
  if not v['current_sku']:missing.append('CURRENT_SKU')
  if not v['location']:missing.append('LOCATION')
  if not usable.get(k):missing.append('USABLE_UTILIZATION')
  missing.extend(['RESOURCE_COST','COMPARABLE_TARGET_PRICE','SKU_COMPATIBILITY'])
  output.append({**v,'monitor_identity_linked':k in linked,'usable_metrics':usable.get(k,[]),
    'missing_evidence':missing,'readiness':'ADDITIONAL_EVIDENCE_REQUIRED',
    'recommended_sku':None,'potential_monthly_saving':None,'potential_annual_saving':None})
 result={'release':'CloudOpt Azure Cost Optimization Foundation RC1.4','generated_utc':datetime.now(timezone.utc).isoformat(),
  'canonical_inventory_count':len(rows),'verified_resource_count':len(resources),'invalid_inventory_ids':invalid,
  'sku_populated_count':sum(bool(x['current_sku']) for x in resources.values()),
  'location_populated_count':sum(bool(x['location']) for x in resources.values()),
  'monitor_linked_resource_count':sum(x['monitor_identity_linked'] for x in output),
  'usable_utilization_resource_count':sum(bool(x['usable_metrics']) for x in output),
  'unsupported_monitor_observations':unsupported,'resources':output,'recommendations':[],'savings_total':None,
  'state':'CANONICAL_INVENTORY_BOUND','financial_state':'NOT_ESTABLISHED',
  'guardrails':['Full resource IDs required','Canonical inventory is the only verified inventory source',
    'Monitor IDs are correlation signals, not proof of utilization','No inferred cost, SKU candidate or saving']}
 dest=data/'azure_cost_optimization_foundation';dest.mkdir(parents=True,exist_ok=True)
 path=dest/'latest.json';path.write_text(json.dumps(result,indent=2),encoding='utf-8')
 return path,result
if __name__=='__main__':
 p,r=run(Path(sys.argv[1]));print('CLOUDOPT COST FOUNDATION RC1.4 GENERATED');print('CANONICAL INVENTORY:',r['canonical_inventory_count']);print('VERIFIED RESOURCES:',r['verified_resource_count']);print('CURRENT SKU POPULATED:',r['sku_populated_count']);print('MONITOR LINKED:',r['monitor_linked_resource_count']);print('USABLE UTILIZATION:',r['usable_utilization_resource_count']);print('NO SKU RECOMMENDATIONS OR SAVINGS');print('OUTPUT:',p)
