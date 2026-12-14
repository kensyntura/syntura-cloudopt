from __future__ import annotations
from datetime import datetime, timezone
from typing import Any

PAID = "PAID_COMMERCIAL"
FEATURES = ("office365_active_users","m365_apps","teams","exchange","onedrive","sharepoint","copilot")

def _date(v):
    if not v:return None
    try:return datetime.fromisoformat(str(v).replace('Z','+00:00')).date()
    except ValueError:
        try:return datetime.strptime(str(v)[:10],'%Y-%m-%d').date()
        except ValueError:return None

def build(snapshot:dict[str,Any]):
    sku_map={str(x.get('sku_id','')).lower():x for x in snapshot.get('skus',[])}
    candidates=[]; now=datetime.now(timezone.utc).date()
    for sku in snapshot.get('skus',[]):
        if sku.get('classification')==PAID and int(sku.get('available') or 0)>0:
            value=sku.get('annual_unassigned_capacity_value')
            candidates.append({'type':'UNASSIGNED_PAID_CAPACITY','scope':'SKU','subject':sku.get('sku_part_number'),'quantity':sku.get('available'),'confidence':'HIGH','risk':'LOW','annual_savings':value,'currency':sku.get('currency'),'status':'REVIEW','reason':'Paid commercial capacity is purchased but currently unconsumed. Validate contract commitment and growth reserve before changing quantity.'})
    for u in snapshot.get('users',[]):
        ids=[str(x).lower() for x in u.get('assigned_sku_ids',[])]
        paid=[sku_map[x] for x in ids if x in sku_map and sku_map[x].get('classification')==PAID]
        if not paid:continue
        feats=u.get('features') or {}; observed=[]; dates=[]; unknown=[]
        for f in FEATURES:
            x=feats.get(f) or {}
            if x.get('evidence'):
                observed.append(f);d=_date(x.get('last_activity'))
                if d:dates.append(d)
            elif x.get('report_state') not in ('COLLECTED_EMPTY',): unknown.append(f)
        last=max(dates) if dates else None; age=(now-last).days if last else None
        base={'scope':'USER','subject':u.get('user_principal_name'),'display_name':u.get('display_name'),'paid_skus':[x.get('sku_part_number') for x in paid],'evidence_features':observed,'unknown_features':unknown,'last_activity':last.isoformat() if last else None,'activity_age_days':age,'annual_savings':None,'currency':snapshot.get('currency'),'status':'REVIEW'}
        if not u.get('account_enabled'):
            candidates.append({**base,'type':'DISABLED_ACCOUNT_WITH_PAID_LICENSE','confidence':'HIGH','risk':'MEDIUM','reason':'The account is disabled and retains one or more paid commercial licence assignments. Validate retention, mailbox, legal hold and service dependencies before reclaim.'})
        elif age is not None and age>=90 and len(observed)>=3:
            candidates.append({**base,'type':'NO_ACTIVITY_90D','confidence':'HIGH','risk':'MEDIUM','reason':f'No dated activity was observed for {age} days across {len(observed)} collected feature reports.'})
        elif not dates and len(observed)>=4:
            candidates.append({**base,'type':'NO_DATED_ACTIVITY_OBSERVED','confidence':'MEDIUM','risk':'MEDIUM','reason':f'No dated activity was observed across {len(observed)} feature reports. Review report identity settings and business need.'})
        elif len(observed)<=2 and len(unknown)<=2:
            candidates.append({**base,'type':'LOW_FEATURE_UTILIZATION','confidence':'MEDIUM','risk':'MEDIUM','reason':f'Only {len(observed)} feature areas produced user-level evidence during {snapshot.get("period","the period")}.'})
    counts={}
    for x in candidates:counts[x['type']]=counts.get(x['type'],0)+1
    priced=sum(float(x.get('annual_savings') or 0) for x in candidates)
    return {'schema_version':'1.0','source_snapshot_schema':snapshot.get('schema_version'),'collected_at':snapshot.get('collected_at'),'tenant_id':snapshot.get('tenant_id'),'period':snapshot.get('period'),'candidate_count':len(candidates),'candidate_counts':counts,'priced_annual_opportunity':round(priced,2) if snapshot.get('pricing_configured') else None,'currency':snapshot.get('currency'),'pricing_configured':snapshot.get('pricing_configured',False),'candidates':candidates,'guardrails':['Candidates require human review.','Unknown evidence is never treated as inactivity.','No automatic licence removal or downgrade.','Monetary savings require explicit pricing.']}
