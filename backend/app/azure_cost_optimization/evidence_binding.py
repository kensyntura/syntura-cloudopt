"""CloudOpt Azure cost evidence contract binding RC1.3. Read-only, fail closed."""
from __future__ import annotations
import csv,json,re,sys
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict

RID=re.compile(r'^/subscriptions/[^/]+/resourcegroups/[^/]+/providers/[^/]+/.+',re.I)
SOURCES={
 'resource_inventory':['azure_resource_graph/latest.json','azure_resource_graph/latest.csv','azure_inventory/latest.json','azure_provider/latest.json'],
 'cost':['azure_cost/latest.json','azure_metrics_cost_closure_rc1/latest.json'],
 'utilization':['azure_monitor_expansion_v2/latest.json','azure_metrics_native_closure/metrics.json','azure_metrics_native_closure/latest.json'],
 'assessment_identity':['azure_metrics_native_closure/latest.json'],
 'semantic_binding':['azure_native_metric_bindings/latest.json'],
}

def norm(s):return str(s or '').strip().rstrip('/').lower()
def field(r,*keys):
 if not isinstance(r,dict):return None
 d={re.sub('[^a-z0-9]','',str(k).lower()):v for k,v in r.items()}
 for key in keys:
  v=d.get(re.sub('[^a-z0-9]','',key.lower()))
  if v is not None and str(v).strip():return v
 return None

def objects(p):
 if not p.exists() or p.stat().st_size>30_000_000:return [],'MISSING_OR_OVERSIZE'
 try:
  if p.suffix=='.csv':
   with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))[:50000],'CSV'
  obj=json.loads(p.read_text(encoding='utf-8-sig'))
  if isinstance(obj,list):return [x for x in obj if isinstance(x,dict)][:50000],'LIST'
  if isinstance(obj,dict):
   for k in ('resources','records','results','metrics','items','value','data'):
    if isinstance(obj.get(k),list):return [x for x in obj[k] if isinstance(x,dict)][:50000],k
   return [],'METADATA_ONLY'
 except (OSError,ValueError,UnicodeError) as e:return [],'INVALID_'+type(e).__name__
 return [],'NO_RECORDS'

def resource_id(r):
 x=field(r,'resource_id','resourceId','azureResourceId','id','key')
 return str(x) if x and RID.match(str(x)) else None

def metric_values(r):
 # Values are accepted only as actual numeric measurements, never control outcomes.
 v=field(r,'values','timeseries','dataPoints','measurements')
 if isinstance(v,list):
  valid=[x for x in v if isinstance(x,(int,float)) and not isinstance(x,bool)]
  valid.extend(x for x in v if isinstance(x,dict) and isinstance(field(x,'average','maximum','minimum','value'),(int,float)))
  return len(valid)
 return 0

def run(root):
 root=Path(root);base=root/'backend'/'data';out=base/'azure_cost_optimization_foundation'
 if not base.exists():raise FileNotFoundError(base)
 inventory={};assessment_ids=set();cost=defaultdict(list);metrics=defaultdict(list);catalog=[]
 for kind,relpaths in SOURCES.items():
  for rel in relpaths:
   p=base/rel;records,contract=objects(p)
   stat={'kind':kind,'path':rel,'contract':contract,'record_count':len(records),'resource_ids':0,'accepted_measurements':0}
   for r in records:
    rid=resource_id(r)
    if not rid:continue
    stat['resource_ids']+=1;key=norm(rid)
    if kind=='resource_inventory':
     # Only a genuine inventory record can establish current SKU/region.
     inventory[key]={'resource_id':rid,'resource_name':str(field(r,'name','resourceName') or rid.split('/')[-1]),
      'resource_type':field(r,'type','resourceType'), 'region':field(r,'location','region'),
      'current_sku':field(r,'skuName','vmSize','sku','size'), 'source':rel}
    elif kind=='assessment_identity':assessment_ids.add(key)
    elif kind=='cost':
     amount=field(r,'cost','actualCost','pretaxCost','costInBillingCurrency','amount')
     currency=field(r,'currency','billingCurrency','currencyCode')
     period=field(r,'billingPeriod','date','usageDate','periodStart')
     if isinstance(amount,(int,float)) and currency and period:cost[key].append({'amount':amount,'currency':currency,'period':period,'source':rel})
    elif kind=='utilization':
     state=str(field(r,'state','status','collectionState') or '').upper()
     count=metric_values(r)
     metric=field(r,'metric_name','metricName','name')
     unit=field(r,'unit');aggregation=field(r,'aggregation','timeAggregation')
     if state in ('COLLECTED','SUCCESS','SUCCEEDED','PASS') and count and metric and unit and aggregation:
      metrics[key].append({'metric':metric,'unit':unit,'aggregation':aggregation,'points':count,'source':rel})
      stat['accepted_measurements']+=count
   catalog.append(stat)
 keys=sorted(set(inventory)|assessment_ids|set(cost)|set(metrics))
 resources=[]
 for key in keys:
  inv=inventory.get(key);missing=[]
  if not inv:missing.append('INVENTORY_NOT_PROVEN')
  if not inv or not inv.get('current_sku'):missing.append('CURRENT_SKU')
  if not inv or not inv.get('region'):missing.append('REGION')
  if not cost[key]:missing.append('RESOURCE_COST')
  if not metrics[key]:missing.append('USABLE_UTILIZATION')
  missing.extend(['SKU_COMPATIBILITY_CATALOGUE','COMPARABLE_TARGET_PRICE'])
  resources.append({'resource_id':(inv or {}).get('resource_id',key),'inventory':inv,
   'assessment_identity_only':key in assessment_ids and not inv,
   'verified_cost_records':len(cost[key]),'usable_metric_series':len(metrics[key]),
   'missing_evidence':missing,'readiness':'ADDITIONAL_EVIDENCE_REQUIRED',
   'recommended_sku':None,'potential_monthly_saving':None,'potential_annual_saving':None})
 result={'release':'CloudOpt Azure Cost Optimization Foundation RC1.3','generated_utc':datetime.now(timezone.utc).isoformat(),
  'state':'EVIDENCE_CONTRACT_BOUND','source_contracts':catalog,
  'inventory_resources':len(inventory),'assessment_only_resource_ids':len(assessment_ids-set(inventory)),
  'resource_count':len(resources),'resources':resources,'recommendations':[],'savings_total':None,
  'guardrails':['Control results are not utilization metrics','Unsupported metric states excluded','Cost requires amount, currency and period','No target SKU or saving without compatible SKU and pricing evidence']}
 out.mkdir(parents=True,exist_ok=True);p=out/'latest.json';p.write_text(json.dumps(result,indent=2,default=str),encoding='utf-8')
 return p,result
if __name__=='__main__':
 p,r=run(Path(sys.argv[1]));print('CLOUDOPT COST FOUNDATION RC1.3 GENERATED');print('INVENTORY RESOURCES:',r['inventory_resources']);print('ASSESSMENT-ONLY RESOURCE IDS:',r['assessment_only_resource_ids']);print('CORRELATION CANDIDATES:',r['resource_count']);print('SOURCE CONTRACTS:',len(r['source_contracts']));print('NO TARGET SKU OR SAVINGS');print('OUTPUT:',p)
