"""CloudOpt Azure Cost Optimization Foundation RC1. Read-only evidence correlation.
No recommendation or saving is generated without resource identity, telemetry, cost and price evidence.
"""
from __future__ import annotations
import csv,json,re
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict

RESOURCE_RE=re.compile(r'^/subscriptions/[^/]+/resourcegroups/[^/]+/providers/[^/]+/.+',re.I)

def norm_id(x):return str(x or '').strip().rstrip('/').lower()
def value(row,*keys):
 d={re.sub('[^a-z0-9]','',str(k).lower()):v for k,v in row.items()}
 for key in keys:
  v=d.get(re.sub('[^a-z0-9]','',key.lower()))
  if v is not None and str(v).strip():return str(v).strip()
 return ''
def rows(path):
 try:
  if path.suffix.lower()=='.csv':
   with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))[:250000]
  x=json.loads(path.read_text(encoding='utf-8-sig'))
  if isinstance(x,list):return [i for i in x if isinstance(i,dict)][:250000]
  if isinstance(x,dict):
   for k in ('records','items','value','data','resources','results'):
    if isinstance(x.get(k),list):return [i for i in x[k] if isinstance(i,dict)][:250000]
 except (OSError,ValueError,UnicodeError):pass
 return []
def collect(root):
 root=Path(root);base=root/'backend'/'data'
 if not base.exists():raise FileNotFoundError(base)
 # Restrict discovery to collected evidence; never scan secrets, backups, or arbitrary tenant files.
 patterns={'resource':['azure_resource_graph','azure_resources','azure_inventory'],
           'cost':['azure_cost','cost_management'],
           'metrics':['azure_monitor','azure_metrics','azure_validated_semantic_metrics'],
           'sku':['azure_sku','azure_compute_skus','azure_vm_skus'],
           'price':['azure_prices','azure_retail_prices','azure_pricing']}
 sources={k:[] for k in patterns}
 for kind,dirs in patterns.items():
  for name in dirs:
   d=base/name
   if d.is_dir():
    for f in sorted(d.glob('latest.*'))+sorted(d.glob('*.csv')):
     if f.suffix.lower() in ('.json','.csv') and f.stat().st_size<=25_000_000 and f not in sources[kind]:sources[kind].append(f)
 return sources

def build(root):
 root=Path(root);sources=collect(root);items={k:[] for k in sources}
 for k,files in sources.items():
  for p in files:
   for r in rows(p):items[k].append((r,p.name))
 inventory={}
 for r,source in items['resource']:
  rid=value(r,'id','resourceId','azureResourceId')
  if not RESOURCE_RE.match(rid):continue
  key=norm_id(rid)
  inventory[key]={'resource_id':rid,'name':value(r,'name','resourceName') or rid.split('/')[-1],
   'type':value(r,'type','resourceType'),'region':value(r,'location','region'),
   'current_sku':value(r,'sku.name','skuName','vmSize','size','sku'),
   'resource_evidence_source':source}
 cost=defaultdict(list);metrics=defaultdict(list)
 for kind,target in [('cost',cost),('metrics',metrics)]:
  for r,source in items[kind]:
   rid=value(r,'resourceId','resource_id','id')
   if RESOURCE_RE.match(rid):target[norm_id(rid)].append({'source':source,'record':r})
 output=[]
 for rid,item in sorted(inventory.items()):
  c=cost.get(rid,[]);m=metrics.get(rid,[])
  missing=[]
  if not item['current_sku']:missing.append('CURRENT_SKU')
  if not item['region']:missing.append('REGION')
  if not c:missing.append('RESOURCE_COST')
  if not m:missing.append('RESOURCE_METRICS')
  # SKU/price feeds must be explicitly correlated before target-SKU readiness.
  missing.extend(['TARGET_SKU_COMPATIBILITY','TARGET_SKU_PRICE'])
  output.append({**item,'cost_records':len(c),'metric_records':len(m),
   'correlation_state':'EVIDENCE_INCOMPLETE' if missing else 'CORRELATED',
   'missing_requirements':missing,'recommended_sku':None,'potential_monthly_saving':None,
   'potential_annual_saving':None,'readiness':'ADDITIONAL_EVIDENCE_REQUIRED'})
 result={'release':'CloudOpt Azure Cost Optimization Foundation RC1',
  'generated_utc':datetime.now(timezone.utc).isoformat(),
  'separate_from_assessment':True,'sources':{k:[str(p.relative_to(root)) for p in v] for k,v in sources.items()},
  'source_records':{k:len(v) for k,v in items.items()},
  'resource_count':len(output),'resources':output,
  'recommendations':[],'savings_total':None,
  'status':'EVIDENCE_CORRELATION_ONLY','limitations':[
   'No target SKU is recommended without current SKU, utilization, workload constraints, SKU compatibility and comparable pricing.',
   'No potential or realized savings are calculated from record counts or provider guidance alone.',
   'This flow is separate from Azure assessment and does not change the frozen 28/3/25 recommendation population.']}
 out=root/'backend'/'data'/'azure_cost_optimization_foundation';out.mkdir(parents=True,exist_ok=True)
 path=out/'latest.json';path.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
 return path,result
if __name__=='__main__':
 import sys
 p,r=build(Path(sys.argv[1]));print('CLOUDOPT COST FOUNDATION RC1 GENERATED');print('RESOURCES:',r['resource_count']);print('SOURCE RECORDS:',r['source_records']);print('SAVINGS: NOT CALCULATED');print('OUTPUT:',p)
