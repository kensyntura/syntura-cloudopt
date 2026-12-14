"""CloudOpt FinOps Build 6.3: database optimization evidence readiness.
Provider-neutral rule contracts with Azure service-specific classification.
Read-only, no invented targets, savings, or unsupported utilization.
"""
import json,sys
from pathlib import Path
from datetime import datetime,timezone

SERVICES={
 'microsoft.sql/servers/databases':'AZURE_SQL_DATABASE',
 'microsoft.sql/managedinstances':'AZURE_SQL_MANAGED_INSTANCE',
 'microsoft.dbforpostgresql/flexibleservers':'AZURE_POSTGRESQL_FLEXIBLE',
 'microsoft.dbformysql/flexibleservers':'AZURE_MYSQL_FLEXIBLE',
}
RULES={
 'COMPUTE_RIGHTSIZE':['compute_utilization','memory_pressure','performance_window','service_tier','vcores','availability_constraints','current_cost','target_price'],
 'STORAGE_CAPACITY':['provisioned_storage','used_storage','growth_trend','backup_retention','storage_limits','current_cost','target_price'],
 'SERVICE_TIER':['current_tier','feature_compatibility','performance_slo','availability_requirements','licensing','current_cost','target_price'],
 'SERVERLESS_ELIGIBILITY':['service_support','workload_activity_pattern','minimum_capacity','auto_pause_compatibility','connection_requirements','current_cost','target_price'],
 'HIGH_AVAILABILITY_REVIEW':['ha_configuration','rpo_rto','replication_requirements','business_approval','current_cost','target_price'],
}
def service_type(r):
 t=str(r.get('type') or '').lower()
 return SERVICES.get(t)
def run(root):
 root=Path(root);base=root/'backend/data';p=base/'azure_canonical_evidence/latest.json'
 if not p.exists():raise FileNotFoundError('Canonical Azure inventory missing')
 source=json.loads(p.read_text(encoding='utf-8-sig'))
 resources=(source.get('inventory') or {}).get('resources',[])
 if not isinstance(resources,list):raise ValueError('inventory.resources must be a list')
 databases=[];candidates=[]
 for r in resources:
  if not isinstance(r,dict):continue
  service=service_type(r)
  if not service:continue
  rid=r.get('id')
  if not isinstance(rid,str) or not rid.lower().startswith('/subscriptions/'):continue
  databases.append(rid)
  sku=r.get('sku');current=sku.get('name') if isinstance(sku,dict) else sku if isinstance(sku,str) else None
  for rule,required in RULES.items():
   candidates.append({'provider':'azure','resource_id':rid,'service':service,
    'resource_type':str(r.get('type') or '').lower(),'region':r.get('location'),
    'current_sku':current,'opportunity_class':rule,'required_evidence':required,
    'verified_evidence':[],'missing_evidence':required,
    'eligibility':'NOT_VERIFIED','readiness':'ADDITIONAL_EVIDENCE_REQUIRED',
    'implementation_risk':'NOT_EVALUATED','target_tier':None,'target_vcores':None,
    'target_storage':None,'current_cost':None,'projected_cost':None,
    'potential_savings':None,'recommended_action':None})
 result={'release':'CloudOpt FinOps Database Optimization RC1',
  'generated_utc':datetime.now(timezone.utc).isoformat(),
  'canonical_resources':len(resources),'database_resources':len(databases),
  'candidate_count':len(candidates),'candidates':candidates,
  'confirmed_recommendations':[],'savings_total':None,
  'state':'EVIDENCE_GATED_DATABASE_DISCOVERY',
  'guardrails':['No service-tier change without compatibility and feature checks',
   'No vCore reduction without workload and memory evidence',
   'Serverless requires explicit service and workload eligibility',
   'High availability and RPO/RTO requirements cannot be overridden by savings',
   'No projected savings without comparable effective prices',
   'Azure Assessment remains frozen']}
 dest=base/'cloudopt_finops_database';dest.mkdir(parents=True,exist_ok=True)
 out=dest/'latest.json';out.write_text(json.dumps(result,indent=2),encoding='utf-8')
 return out,result
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 6.3 GENERATED');print('CANONICAL RESOURCES:',r['canonical_resources']);print('DATABASE RESOURCES:',r['database_resources']);print('DATABASE CANDIDATES:',r['candidate_count']);print('CONFIRMED RECOMMENDATIONS: 0');print('SAVINGS: NOT CALCULATED');print('OUTPUT:',p)
