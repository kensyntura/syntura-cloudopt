"""CloudOpt FinOps Build 6.2: read-only storage optimization evidence and readiness.
Shared evidence-gated contract; Azure canonical adapter. No invented savings.
"""
import json,sys
from pathlib import Path
from datetime import datetime,timezone

RULES={
 'microsoft.compute/disks':['DISK_ATTACHMENT','DISK_TIER','DISK_CAPACITY','DISK_IOPS_THROUGHPUT'],
 'microsoft.compute/snapshots':['SNAPSHOT_RETENTION','SNAPSHOT_ORPHAN_REVIEW'],
 'microsoft.storage/storageaccounts':['BLOB_ACCESS_TIER','BLOB_LIFECYCLE','STORAGE_CAPACITY'],
}
REQUIRED={
 'DISK_ATTACHMENT':['attachment_state','owner_approval','dependency_review','recovery_requirements','resource_cost'],
 'DISK_TIER':['current_tier','observed_iops','observed_throughput','latency_requirements','target_tier_compatibility','comparable_prices'],
 'DISK_CAPACITY':['provisioned_capacity','used_capacity','growth_window','resize_constraints','comparable_prices'],
 'DISK_IOPS_THROUGHPUT':['provisioned_iops','observed_iops','observed_throughput','performance_requirements','comparable_prices'],
 'SNAPSHOT_RETENTION':['creation_time','retention_policy','recovery_dependencies','owner_approval','resource_cost'],
 'SNAPSHOT_ORPHAN_REVIEW':['source_resource','dependency_review','recovery_requirements','owner_approval'],
 'BLOB_ACCESS_TIER':['blob_access_distribution','retention_policy','retrieval_cost','tier_compatibility','comparable_prices'],
 'BLOB_LIFECYCLE':['access_history','lifecycle_policy','legal_hold','retention_requirements','owner_approval'],
 'STORAGE_CAPACITY':['used_capacity','capacity_trend','service_constraints','comparable_prices'],
}
def run(root):
 root=Path(root);base=root/'backend'/'data';p=base/'azure_canonical_evidence'/'latest.json'
 if not p.exists():raise FileNotFoundError('Canonical Azure evidence missing')
 doc=json.loads(p.read_text(encoding='utf-8-sig'))
 resources=(doc.get('inventory') or {}).get('resources',[])
 if not isinstance(resources,list):raise ValueError('inventory.resources must be an array')
 output=[];storage=[]
 for r in resources:
  if not isinstance(r,dict):continue
  typ=str(r.get('type') or '').lower()
  if typ not in RULES:continue
  rid=r.get('id')
  if not isinstance(rid,str) or not rid.lower().startswith('/subscriptions/'):continue
  storage.append(rid)
  sku=r.get('sku');current_sku=sku.get('name') if isinstance(sku,dict) else sku if isinstance(sku,str) else None
  for rule in RULES[typ]:
   observations=[]
   if rule=='DISK_ATTACHMENT' and 'managedBy' in r:
    observations.append({'field':'managedBy','state':'NULL' if r['managedBy'] is None else 'POPULATED'})
   output.append({'provider':'azure','resource_id':rid,'resource_type':typ,'current_sku':current_sku,
    'opportunity_class':rule,'observations':observations,'required_evidence':REQUIRED[rule],
    'evidence_state':'ADDITIONAL_EVIDENCE_REQUIRED','recommendation_readiness':'NOT_VERIFIED',
    'owner_approval':'REQUIRED','target_tier':None,'target_capacity':None,
    'current_cost':None,'projected_cost':None,'potential_savings':None,'recommended_action':None})
 result={'release':'CloudOpt FinOps Storage Optimization RC1','generated_utc':datetime.now(timezone.utc).isoformat(),
  'canonical_resources':len(resources),'storage_resources':len(storage),'opportunity_candidates':len(output),
  'candidates':output,'confirmed_recommendations':[],'savings_total':None,'state':'EVIDENCE_GATED_STORAGE_DISCOVERY',
  'guardrails':['Unattached is not deletion approval','No inferred storage access or capacity usage',
   'No target tier without performance, retention and compatibility','No savings without comparable prices and actual usage',
   'No changes to frozen Azure Assessment']}
 dest=base/'cloudopt_finops_storage';dest.mkdir(parents=True,exist_ok=True)
 out=dest/'latest.json';out.write_text(json.dumps(result,indent=2),encoding='utf-8');return out,result
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 6.2 GENERATED');print('CANONICAL RESOURCES:',r['canonical_resources']);print('STORAGE RESOURCES:',r['storage_resources']);print('STORAGE CANDIDATES:',r['opportunity_candidates']);print('CONFIRMED RECOMMENDATIONS: 0');print('SAVINGS: NOT CALCULATED');print('OUTPUT:',p)
