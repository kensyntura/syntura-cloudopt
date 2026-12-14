"""CloudOpt 7.1 commercial eligibility evidence gate. No purchase, savings or license claims."""
import json,sys
from pathlib import Path
from datetime import datetime,timezone
RULES={'RESERVATION':['eligible_meter','stable_usage_window','region','term','scope','existing_reservation_coverage','effective_prices'], 'SAVINGS_PLAN':['eligible_compute_usage','hourly_spend_baseline','existing_commitments','term','effective_prices'], 'AZURE_HYBRID_BENEFIT':['os_or_sql_edition','license_entitlement','license_assignment','core_count','software_assurance_or_subscription','existing_benefit_usage']}
def run(root):
 base=Path(root)/'backend/data';p=base/'azure_cost_optimization_foundation/latest.json'
 doc=json.loads(p.read_text(encoding='utf-8-sig'))
 if doc.get('release')!='CloudOpt Azure Cost Optimization Foundation RC1.4':raise ValueError('Canonical RC1.4 required')
 rows=[]
 for r in doc.get('resources',[]):
  rid=r.get('resource_id');typ=str(r.get('resource_type','')).lower()
  if not rid:continue
  kinds=['RESERVATION','SAVINGS_PLAN'] if typ=='microsoft.compute/virtualmachines' else []
  if typ=='microsoft.compute/virtualmachines':kinds+=['AZURE_HYBRID_BENEFIT']
  if typ.startswith('microsoft.sql/'):kinds+=['RESERVATION','AZURE_HYBRID_BENEFIT']
  for kind in kinds:rows.append({'resource_id':rid,'provider':'azure','program':kind,'required_evidence':RULES[kind],'eligibility':'NOT_VERIFIED','existing_commitment_overlap':'NOT_VERIFIED','purchase_recommended':False,'license_entitlement_verified':False,'potential_savings':None})
 out={'release':'CloudOpt FinOps Commitments and Hybrid Benefit RC1','generated_utc':datetime.now(timezone.utc).isoformat(),'canonical_resources':len(doc.get('resources',[])),'candidates':rows,'candidate_count':len(rows),'approved_purchases':[],'confirmed_savings':None,'state':'EVIDENCE_GATED','guardrails':['No purchases','No entitlement inference','No stacking overlapping savings','No missing usage treated as zero']}
 dest=base/'cloudopt_finops_commitments';dest.mkdir(parents=True,exist_ok=True);f=dest/'latest.json';f.write_text(json.dumps(out,indent=2));return f,out
if __name__=='__main__':
 f,x=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 7.1 GENERATED');print('CANONICAL RESOURCES:',x['canonical_resources']);print('COMMITMENT CANDIDATES:',x['candidate_count']);print('SAVINGS: NOT CALCULATED');print('OUTPUT:',f)
