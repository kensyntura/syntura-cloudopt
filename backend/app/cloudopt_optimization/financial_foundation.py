"""CloudOpt FinOps 4.5: provider-neutral financial evidence normalization and price comparison gate.
Read-only inputs, no inferred prices, no invented savings.
"""
from __future__ import annotations
import json,sys,math
from pathlib import Path
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation

def dec(v):
 if isinstance(v,bool) or v is None:return None
 try:
  x=Decimal(str(v));return x if x.is_finite() else None
 except (InvalidOperation,ValueError):return None

def norm(v):return str(v or '').strip().rstrip('/').lower()
def parse_cost(row,expected):
 rid=row.get('resource_id')
 if not rid or norm(rid)!=norm(expected):return None,'RESOURCE_ID_MISMATCH'
 amount=dec(row.get('amount'));currency=row.get('currency');date=row.get('usage_date') or row.get('period')
 if amount is None:return None,'AMOUNT_MISSING'
 if not isinstance(currency,str) or len(currency.strip())!=3:return None,'CURRENCY_MISSING'
 if not date:return None,'USAGE_DATE_MISSING'
 return {'resource_id':rid,'amount':str(amount),'currency':currency.upper(),'usage_date':date},None

def run(root):
 root=Path(root);base=root/'backend/data';p=base/'azure_cost_optimization_live/latest.json'
 if not p.exists():raise FileNotFoundError('Build 4.2 live evidence output missing')
 raw=json.loads(p.read_text(encoding='utf-8-sig'))
 resources=[]
 for vm in raw.get('resources',[]):
  rid=vm.get('resource_id');accepted=[];rejections=[]
  for row in vm.get('cost_records') or []:
   rec,error=parse_cost(row,rid)
   if error:rejections.append(error)
   else:accepted.append(rec)
  currencies={x['currency'] for x in accepted}
  state='VERIFIED_COST_RECORDS' if accepted and len(currencies)==1 else 'EVIDENCE_INCOMPLETE'
  if len(currencies)>1:rejections.append('MIXED_CURRENCIES')
  total=str(sum((Decimal(x['amount']) for x in accepted),Decimal(0))) if state=='VERIFIED_COST_RECORDS' else None
  resources.append({'provider':'azure','resource_id':rid,'current_sku':vm.get('current_sku'),
   'region':vm.get('region'),'source_cost_status':vm.get('cost_query_status','NOT_COLLECTED'),
   'cost_evidence_state':state,'verified_cost_records':accepted,'rejected_record_reasons':rejections,
   'observed_cost_total':total,'currency':next(iter(currencies)) if state=='VERIFIED_COST_RECORDS' else None,
   'period':vm.get('billing_period') if state=='VERIFIED_COST_RECORDS' else None,
   'current_price':None,'candidate_price':None,'price_comparability':'NOT_VERIFIED',
   'commitment_discount_status':'NOT_VERIFIED','target_sku':None,'potential_savings':None,
   'savings_readiness':'BLOCKED_PRICING_AND_COMPATIBILITY'})
 result={'release':'CloudOpt FinOps Financial Evidence and Pricing Foundation RC1',
  'generated_utc':datetime.now(timezone.utc).isoformat(),'resource_count':len(resources),'resources':resources,
  'verified_cost_resources':sum(x['cost_evidence_state']=='VERIFIED_COST_RECORDS' for x in resources),
  'pricing_evidence_resources':0,'savings_total':None,'recommendations':[],
  'shared_financial_contract':{'required_for_comparison':['resource_id','currency','billing_period','pricing_unit','usage_quantity','effective_current_price','effective_target_price','commitment_adjustments','compatibility'],
   'anti_double_counting':'one resource and billing-period baseline per approved scenario; overlapping scenarios cannot be added'},
  'state':'FINANCIAL_EVIDENCE_NORMALIZED','guardrails':['No missing cost interpreted as zero','No currency conversion without verified exchange rate','No list price substituted for contracted effective price','No savings without comparable prices and compatibility']}
 dest=base/'cloudopt_finops_financial';dest.mkdir(parents=True,exist_ok=True)
 out=dest/'latest.json';out.write_text(json.dumps(result,indent=2),encoding='utf-8');return out,result
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 4.5 GENERATED');print('RESOURCES:',r['resource_count']);print('VERIFIED COST RESOURCES:',r['verified_cost_resources']);print('PRICING EVIDENCE RESOURCES: 0');print('SAVINGS: NOT CALCULATED');print('OUTPUT:',p)
