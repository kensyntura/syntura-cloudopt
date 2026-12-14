"""Build 8.3.2: fail-closed local cost evidence normalization and reconciliation."""
import argparse,csv,datetime as dt,decimal,hashlib,json,os,re
from pathlib import Path
D=decimal.Decimal
FIELDS=['date','cost','currency','resource_id','charge_type']
def parse_date(value):
 value=value.strip()
 for fmt in ('%Y-%m-%d','%m/%d/%Y'):
  try:return dt.datetime.strptime(value,fmt).date().isoformat()
  except ValueError:pass
 raise ValueError('Unsupported date format')
def run(root,source,expected_subscription=None,reference_total=None):
 root=Path(root);src=Path(source);dest=root/'backend/data/cloudopt_finops_financial_reconciliation';dest.mkdir(parents=True,exist_ok=True)
 issues=[];rows=[];days=set();currencies=set();subscriptions=set();zero=0;total=D('0');invalid=0
 if not src.is_file():issues.append('SOURCE_MISSING')
 else:
  with src.open(encoding='utf-8-sig',newline='') as f:
   reader=csv.DictReader(f);missing=set(FIELDS)-set(reader.fieldnames or [])
   if missing:issues.append('MISSING_COLUMNS:'+','.join(sorted(missing)))
   else:
    for line,row in enumerate(reader,2):
     try:
      date=parse_date(row['date']);cost=D(row['cost']);assert cost.is_finite()
      currency=row['currency'].strip().upper();rid=row['resource_id'].strip();charge=row['charge_type'].strip()
      match=re.match(r'^/subscriptions/([0-9a-fA-F-]{36})(?:/|$)',rid,re.I)
      if not match or not currency or not charge:raise ValueError('Missing identity')
      sub=match.group(1).lower();days.add(date);currencies.add(currency);subscriptions.add(sub);total+=cost
      if cost==0:zero+=1
      rows.append(dict(date=date,cost=str(cost),currency=currency,resource_id=rid,charge_type=charge))
     except (ValueError,decimal.InvalidOperation,AssertionError,TypeError,KeyError):invalid+=1
    if invalid:issues.append('INVALID_ROWS:'+str(invalid))
 if len(currencies)>1:issues.append('MIXED_CURRENCY')
 if len(subscriptions)>1:issues.append('MIXED_SUBSCRIPTIONS')
 if expected_subscription and subscriptions!={expected_subscription.lower()}:issues.append('SUBSCRIPTION_MISMATCH')
 if rows and zero==len(rows):issues.append('ALL_ZERO_COST_UNVERIFIED')
 if rows and len(days)<30:issues.append('INSUFFICIENT_DAILY_HISTORY')
 if days and (dt.date.fromisoformat(max(days))-dt.date.fromisoformat(min(days))).days+1!=len(days):issues.append('MISSING_DAILY_PERIODS')
 reference=None
 if reference_total is not None:
  reference=D(reference_total)
  if not reference.is_finite():raise ValueError('Invalid reference total')
  if total!=reference:issues.append('BILLING_TOTAL_MISMATCH')
 # A user-supplied reference is not authoritative billing provenance.
 issues.append('BILLING_PROVENANCE_NOT_VERIFIED')
 status='BLOCKED' if issues else 'RECONCILED'
 normalized=dest/'normalized_daily_cost.csv'
 if rows and not invalid:
  tmp=normalized.with_suffix('.tmp')
  with tmp.open('w',encoding='utf-8',newline='') as f:
   writer=csv.DictWriter(f,fieldnames=FIELDS);writer.writeheader();writer.writerows(rows)
  os.replace(tmp,normalized)
 manifest={'release':'CloudOpt FinOps Financial Evidence Correction and Reconciliation RC1','status':status,'source':str(src),'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest() if src.is_file() else None,'rows':len(rows),'invalid_rows':invalid,'zero_rows':zero,'distinct_days':len(days),'first_day':min(days) if days else None,'last_day':max(days) if days else None,'currency':next(iter(currencies)) if len(currencies)==1 else None,'subscriptions':sorted(subscriptions),'observed_total_unreconciled':str(total) if rows else None,'reference_total_unverified':str(reference) if reference is not None else None,'issues':issues,'normalized_csv':str(normalized) if rows and not invalid else None,'billing_reconciled':False,'forecast_eligible':False,'savings_eligible':False,'frozen_assessment_modified':False}
 tmp=dest/'latest.tmp';tmp.write_text(json.dumps(manifest,indent=2),encoding='utf-8');os.replace(tmp,dest/'latest.json');return manifest
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--source',required=True);p.add_argument('--subscription');p.add_argument('--reference-total');a=p.parse_args();r=run(a.root,a.source,a.subscription,a.reference_total)
 print('CLOUDOPT FINOPS BUILD 8.3.2 GENERATED');print('STATUS:',r['status']);print('ROWS:',r['rows']);print('ZERO ROWS:',r['zero_rows']);print('DISTINCT DAYS:',r['distinct_days']);print('ISSUES:',','.join(r['issues']));print('FINANCIAL PROMOTION: BLOCKED')
