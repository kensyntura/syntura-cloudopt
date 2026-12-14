"""CloudOpt 7.2: read-only commercial evidence reconciliation; no fabricated financial scenarios."""
import json,sys
from pathlib import Path
from datetime import datetime,timezone

def run(root):
 base=Path(root)/'backend/data';src=base/'cloudopt_finops_commitments/latest.json'
 data=json.loads(src.read_text(encoding='utf-8-sig'))
 if data.get('release')!='CloudOpt FinOps Commitments and Hybrid Benefit RC1':raise ValueError('Build 7.1 required')
 rows=[]
 for c in data.get('candidates',[]):
  rows.append({'resource_id':c['resource_id'],'program':c['program'],'eligibility':c['eligibility'],
   'usage_coverage':'NOT_VERIFIED','existing_commitments':'NOT_VERIFIED','effective_current_price':None,
   'effective_target_price':None,'currency':None,'billing_period':None,
   'license_entitlement':'NOT_VERIFIED','scenario_comparable':False,
   'overlap_check':'BLOCKED_MISSING_COMMITMENT_INVENTORY','potential_savings':None,
   'decision':'EVIDENCE_REQUIRED'})
 out={'release':'CloudOpt FinOps Commercial Financial Optimization RC1','generated_utc':datetime.now(timezone.utc).isoformat(),
  'source_candidates':len(data.get('candidates',[])),'scenarios':rows,'scenario_count':len(rows),
  'comparable_scenarios':0,'confirmed_recommendations':[],'savings_total':None,
  'requirements':['usage_and_coverage','existing_commitment_inventory','effective_prices','billing_period','currency','entitlement','non_overlapping_baseline'],
  'state':'FINANCIAL_COMPARABILITY_BLOCKED','guardrails':['No missing cost as zero','No unsupported savings','No overlapping savings','No purchases or license changes']}
 dest=base/'cloudopt_finops_commercial';dest.mkdir(parents=True,exist_ok=True);p=dest/'latest.json';p.write_text(json.dumps(out,indent=2));return p,out
if __name__=='__main__':
 p,x=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 7.2 GENERATED');print('SCENARIOS:',x['scenario_count']);print('COMPARABLE SCENARIOS: 0');print('SAVINGS: NOT CALCULATED');print('OUTPUT:',p)
