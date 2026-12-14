"""CloudOpt FinOps 5.1.1: read-only canonical relationship evidence verification.
No Azure mutation, no financial or deletion claims.
"""
import json,sys
from pathlib import Path
from datetime import datetime,timezone

def normalized(x):return str(x or '').strip().rstrip('/').lower()
def relation(resource,kind):
 p=resource.get('properties') if isinstance(resource.get('properties'),dict) else {}
 checks=[];state='INSUFFICIENT_EVIDENCE'
 if kind=='UNATTACHED_DISK':
  if 'managedBy' in resource:
   v=resource['managedBy'];checks.append({'field':'managedBy','value':v,'source':'canonical_inventory'})
   state='REVIEW_REQUIRED' if v is None or v=='' else 'ASSOCIATED'
  if resource.get('managedByExtended'):
   checks.append({'field':'managedByExtended','value':'NONEMPTY','source':'canonical_inventory'})
   state='ASSOCIATED'
 elif kind=='UNASSOCIATED_PUBLIC_IP':
  if 'ipConfiguration' in p:
   v=p['ipConfiguration'];checks.append({'field':'properties.ipConfiguration','value':v,'source':'canonical_inventory'})
   state='REVIEW_REQUIRED' if v is None else 'ASSOCIATED'
 elif kind=='UNUSED_LOAD_BALANCER_REVIEW':
  for f in ('backendAddressPools','frontendIPConfigurations','loadBalancingRules','inboundNatRules'):
   if f in p:checks.append({'field':'properties.'+f,'count':len(p[f]) if isinstance(p[f],list) else None})
 elif kind=='UNUSED_NAT_GATEWAY_REVIEW':
  for f in ('subnets','publicIpAddresses','publicIpPrefixes'):
   if f in p:checks.append({'field':'properties.'+f,'count':len(p[f]) if isinstance(p[f],list) else None})
 elif kind=='ORPHANED_SNAPSHOT_REVIEW':
  if 'creationData' in p:checks.append({'field':'properties.creationData','state':'PRESENT'})
 return state,checks

def run(root):
 root=Path(root);base=root/'backend'/'data'
 inventory=json.loads((base/'azure_canonical_evidence/latest.json').read_text(encoding='utf-8-sig'))
 resources=(inventory.get('inventory') or {}).get('resources',[])
 if not isinstance(resources,list):raise ValueError('Canonical inventory resources invalid')
 source=base/'cloudopt_finops_unused/latest.json'
 if not source.exists():raise FileNotFoundError('Run accepted Build 5.1 discovery first')
 previous=json.loads(source.read_text(encoding='utf-8-sig'))
 if previous.get('release')!='CloudOpt FinOps Unused Resource Detection RC1':raise ValueError('Wrong Build 5.1 source')
 index={normalized(r.get('id')):r for r in resources if isinstance(r,dict) and r.get('id')}
 results=[]
 for c in previous.get('candidates',[]):
  resource=index.get(normalized(c.get('resource_id')))
  if resource is None:state,checks='INVENTORY_ID_NOT_FOUND',[]
  else:state,checks=relation(resource,c.get('opportunity_class'))
  results.append({'provider':'azure','resource_id':c.get('resource_id'),'opportunity_class':c.get('opportunity_class'),
   'relationship_state':state,'relationship_evidence':checks,
   'dependency_validation':'REQUIRED','owner_approval':'REQUIRED',
   'recovery_validation':'REQUIRED' if c.get('opportunity_class') in ('UNATTACHED_DISK','ORPHANED_SNAPSHOT_REVIEW') else 'AS_APPLICABLE',
   'deletion_authorized':False,'recommended_deletion':False,'current_cost':None,'potential_savings':None})
 out={'release':'CloudOpt FinOps Relationship and Dependency Verification RC1','generated_utc':datetime.now(timezone.utc).isoformat(),
  'canonical_resource_count':len(resources),'source_candidate_count':len(previous.get('candidates',[])),
  'verified_relationships':sum(bool(r['relationship_evidence']) for r in results),
  'review_required':sum(r['relationship_state']=='REVIEW_REQUIRED' for r in results),
  'associated':sum(r['relationship_state']=='ASSOCIATED' for r in results),
  'insufficient_evidence':sum(r['relationship_state'] in ('INSUFFICIENT_EVIDENCE','INVENTORY_ID_NOT_FOUND') for r in results),
  'resources':results,'approved_deletions':[],'potential_savings_total':None,
  'state':'RELATIONSHIP_EVIDENCE_CLASSIFIED',
  'limitations':['Canonical inventory may omit nested resource relationships','A missing association does not establish safe deletion','Owner and dependency validation remain mandatory','No resource-level cost or saving inferred']}
 dest=base/'cloudopt_finops_relationships';dest.mkdir(parents=True,exist_ok=True)
 path=dest/'latest.json';path.write_text(json.dumps(out,indent=2),encoding='utf-8')
 return path,out
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 5.1.1 GENERATED');print('CANONICAL RESOURCES:',r['canonical_resource_count']);print('CANDIDATES:',r['source_candidate_count']);print('RELATIONSHIP EVIDENCE:',r['verified_relationships']);print('REVIEW REQUIRED:',r['review_required']);print('INSUFFICIENT EVIDENCE:',r['insufficient_evidence']);print('NO DELETIONS OR SAVINGS');print('OUTPUT:',p)
