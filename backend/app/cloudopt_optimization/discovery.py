"""CloudOpt shared optimization opportunity discovery RC1, Azure adapter.
Read-only evidence candidates, no asserted savings or unsupported findings.
"""
import json,sys
from pathlib import Path
from datetime import datetime,timezone

DOMAINS={
 'compute':['microsoft.compute/virtualmachines','microsoft.compute/virtualmachinescalesets'],
 'storage':['microsoft.storage/storageaccounts','microsoft.compute/disks','microsoft.compute/snapshots'],
 'database':['microsoft.sql/servers','microsoft.sql/servers/databases','microsoft.dbforpostgresql/flexibleservers','microsoft.dbformysql/flexibleservers'],
 'application':['microsoft.web/serverfarms','microsoft.web/sites','microsoft.app/containerapps','microsoft.containerservice/managedclusters'],
 'network':['microsoft.network/publicipaddresses','microsoft.network/loadbalancers','microsoft.network/applicationgateways','microsoft.network/natgateways'],
}
CLASSES={'compute':['RIGHTSIZE','IDLE_OR_SCHEDULE','RESERVATION_ELIGIBILITY'],
 'storage':['UNATTACHED_DISK','ACCESS_TIER','LIFECYCLE','CAPACITY'],
 'database':['SERVICE_TIER','COMPUTE_CAPACITY','STORAGE_CAPACITY'],
 'application':['PLAN_SIZE','WORKER_COUNT','AUTOSCALE'],
 'network':['UNUSED_RESOURCE','CAPACITY'],
 'other':['SERVICE_SPECIFIC_REVIEW']}

def domain(typ):
 t=str(typ or '').lower()
 for k,values in DOMAINS.items():
  if any(t==v or t.startswith(v+'/') for v in values):return k
 return 'other'

def run(root):
 root=Path(root);base=root/'backend/data';src=base/'azure_cost_optimization_foundation/latest.json'
 if not src.exists():raise FileNotFoundError('Run accepted RC1.4 canonical inventory binding first')
 data=json.loads(src.read_text(encoding='utf-8-sig'))
 if data.get('release')!='CloudOpt Azure Cost Optimization Foundation RC1.4':raise ValueError('Expected RC1.4 canonical baseline')
 resources=data.get('resources',[]);out=[]
 for r in resources:
  d=domain(r.get('resource_type'))
  for kind in CLASSES[d]:
   out.append({'provider':'azure','resource_id':r['resource_id'],'resource_type':r.get('resource_type'),
    'domain':d,'opportunity_class':kind,'current_sku':r.get('current_sku'),
    'evidence_state':'DISCOVERY_CANDIDATE','recommendation_readiness':'ADDITIONAL_EVIDENCE_REQUIRED',
    'recommendation':None,'target_sku':None,'current_monthly_cost':None,'projected_monthly_cost':None,
    'potential_monthly_saving':None,'validation_required':['RESOURCE_SPECIFIC_USAGE','COST','COMPATIBILITY','PRICE']})
 result={'release':'CloudOpt Optimization Opportunity Discovery RC1','provider':'azure',
  'generated_utc':datetime.now(timezone.utc).isoformat(),'resource_count':len(resources),
  'domain_resource_counts':{d:sum(domain(r.get('resource_type'))==d for r in resources) for d in [*DOMAINS,'other']},
  'opportunity_candidates':out,'candidate_count':len(out),'confirmed_recommendations':[],
  'potential_savings_total':None,'state':'CANDIDATES_ONLY',
  'architecture':{'shared_contract':'provider-neutral optimization opportunity','provider_adapter':'azure',
   'future_adapters':['aws','gcp','m365-applicable-capabilities']}}
 dest=base/'cloudopt_optimization_discovery';dest.mkdir(parents=True,exist_ok=True)
 p=dest/'latest.json';p.write_text(json.dumps(result,indent=2),encoding='utf-8');return p,result
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT BUILD 4.3 OPPORTUNITY DISCOVERY GENERATED');print('RESOURCES:',r['resource_count']);print('CANDIDATES:',r['candidate_count']);print('DOMAINS:',r['domain_resource_counts']);print('CONFIRMED RECOMMENDATIONS: 0');print('SAVINGS: NOT CALCULATED');print('OUTPUT:',p)
