"""CloudOpt FinOps Build 5.1: evidence-gated unused-resource discovery.
Provider-neutral candidate contract, Azure canonical adapter. Never deletes or claims savings.
"""
from pathlib import Path
from datetime import datetime,timezone
import json,sys

TYPES={
 'microsoft.compute/disks':'UNATTACHED_DISK',
 'microsoft.compute/snapshots':'ORPHANED_SNAPSHOT_REVIEW',
 'microsoft.network/publicipaddresses':'UNASSOCIATED_PUBLIC_IP',
 'microsoft.network/loadbalancers':'UNUSED_LOAD_BALANCER_REVIEW',
 'microsoft.network/natgateways':'UNUSED_NAT_GATEWAY_REVIEW',
}
def classify(r):
 t=str(r.get('type') or '').lower();kind=TYPES.get(t)
 if not kind:return None
 props=r.get('properties') if isinstance(r.get('properties'),dict) else {}
 evidence=[];state='INSUFFICIENT_EVIDENCE'
 if kind=='UNATTACHED_DISK':
  # Explicit null managedBy plus known disk state is useful evidence, not deletion approval.
  if 'managedBy' in r and r.get('managedBy') is None:
   evidence.append('managedBy=null')
   state='REVIEW_REQUIRED'
 elif kind=='UNASSOCIATED_PUBLIC_IP':
  if 'ipConfiguration' in props and props.get('ipConfiguration') is None:
   evidence.append('properties.ipConfiguration=null')
   state='REVIEW_REQUIRED'
 return {'provider':'azure','resource_id':r['id'],'resource_type':t,'opportunity_class':kind,
  'evidence_state':state,'observations':evidence,'owner_approval':'REQUIRED',
  'dependency_review':'REQUIRED','recovery_review':'REQUIRED' if kind in ('UNATTACHED_DISK','ORPHANED_SNAPSHOT_REVIEW') else 'NOT_APPLICABLE',
  'recommendation':None,'action':'REVIEW_ONLY','current_cost':None,'potential_saving':None}

def run(root):
 root=Path(root);base=root/'backend/data';src=base/'azure_canonical_evidence/latest.json'
 if not src.exists():raise FileNotFoundError(src)
 raw=json.loads(src.read_text(encoding='utf-8-sig'))
 inventory=(raw.get('inventory') or {}).get('resources',[])
 if not isinstance(inventory,list):raise ValueError('Canonical inventory.resources must be a list')
 candidates=[]
 for r in inventory:
  if isinstance(r,dict) and isinstance(r.get('id'),str) and r['id'].lower().startswith('/subscriptions/'):
   x=classify(r)
   if x:candidates.append(x)
 out={'release':'CloudOpt FinOps Unused Resource Detection RC1','generated_utc':datetime.now(timezone.utc).isoformat(),
  'inventory_resources':len(inventory),'candidate_count':len(candidates),
  'review_required':sum(x['evidence_state']=='REVIEW_REQUIRED' for x in candidates),
  'candidates':candidates,'confirmed_deletion_recommendations':[], 'potential_savings_total':None,
  'state':'EVIDENCE_GATED_DISCOVERY','guardrails':['Unattached does not mean safe to delete',
   'Missing association is not zero cost','Owner and dependency checks required','No deletion or savings assertions']}
 dest=base/'cloudopt_finops_unused';dest.mkdir(parents=True,exist_ok=True)
 path=dest/'latest.json';path.write_text(json.dumps(out,indent=2),encoding='utf-8');return path,out
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 5.1 GENERATED');print('INVENTORY:',r['inventory_resources']);print('UNUSED-RESOURCE CANDIDATES:',r['candidate_count']);print('REVIEW REQUIRED:',r['review_required']);print('CONFIRMED DELETION RECOMMENDATIONS: 0');print('SAVINGS: NOT CALCULATED');print('OUTPUT:',p)
