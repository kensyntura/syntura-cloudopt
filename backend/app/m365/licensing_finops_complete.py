from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from .licensing_optimization import build as build_candidates

BASE=Path(__file__).resolve().parents[2]
SNAP=BASE/'data'/'m365_licensing_finops_live.json'
PRICING=BASE/'data'/'m365_pricing.json'

def load_json(path:Path, default):
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else default

def complete():
    if not SNAP.exists(): raise FileNotFoundError('Live Licensing & FinOps snapshot not collected')
    snap=load_json(SNAP,{})
    opt=build_candidates(snap)
    pricing=load_json(PRICING,{})
    prices=pricing.get('skus') or {}
    paid=[x for x in snap.get('skus',[]) if x.get('classification')=='PAID_COMMERCIAL']
    annual=0.0; valued=0
    for sku in paid:
        price=(prices.get(sku.get('sku_part_number')) or {}).get('monthly_unit_price')
        if price is not None:
            annual += float(price)*int(sku.get('available') or 0)*12; valued+=1
    disabled=[u for u in snap.get('users',[]) if not u.get('account_enabled') and int(u.get('assigned_sku_count') or 0)>0]
    features=snap.get('feature_utilization') or []
    return {
      'state':'LIVE' if snap.get('sku_count') and snap.get('user_count') else 'EVIDENCE_INCOMPLETE',
      'tenant_id':snap.get('tenant_id'),'period':snap.get('period'),'collected_at':snap.get('collected_at'),
      'sku_count':snap.get('sku_count',0),'user_count':snap.get('user_count',0),
      'paid_sku_count':len(paid),'paid_capacity_available':sum(int(x.get('available') or 0) for x in paid),
      'feature_reports_collected':sum(1 for x in features if x.get('state')=='COLLECTED'),'feature_report_total':len(features),
      'disabled_licensed_users':len(disabled),'candidate_count':opt.get('candidate_count',0),'candidate_counts':opt.get('candidate_counts',{}),
      'pricing':{'configured':bool(prices),'source':pricing.get('source'),'currency':pricing.get('currency','USD'),'effective_date':pricing.get('effective_date'),'valued_paid_skus':valued,'paid_sku_total':len(paid)},
      'annual_unassigned_capacity_value':round(annual,2) if prices else None,
      'skus':snap.get('skus',[]),'features':features,'users':snap.get('users',[]),'optimization':opt,
      'readiness':{'inventory':True,'assignments':True,'service_plans':True,'feature_utilization':sum(1 for x in features if x.get('state')=='COLLECTED')>=6,'pricing':bool(prices),'recommendations':opt.get('candidate_count',0)>0},
      'guardrails':['Unassigned paid capacity is a review opportunity, not automatic waste.','User reclaim/downgrade remains review-only.','Unknown activity evidence is never treated as inactivity.','Savings are calculated only from explicitly supplied monthly unit prices.']
    }
