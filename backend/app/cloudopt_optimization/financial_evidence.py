"""CloudOpt 8.3: validate locally acquired daily cost exports; never invent or fetch tenant evidence."""
import csv,json,sys,datetime,decimal
from pathlib import Path
from collections import Counter
D=decimal.Decimal
REQUIRED={'date','cost','currency','resource_id','charge_type'}
def run(root,input_file):
 root=Path(root);f=Path(input_file);out=root/'backend/data/cloudopt_finops_financial_validation/latest.json';out.parent.mkdir(parents=True,exist_ok=True)
 issues=[];days=set();currencies=set();scopes=set();rows=0;total=D('0')
 if f.is_file():
  with f.open(encoding='utf-8-sig',newline='') as h:
   reader=csv.DictReader(h);missing=REQUIRED-set(reader.fieldnames or [])
   if missing:issues.append('MISSING_COLUMNS:'+','.join(sorted(missing)))
   else:
    for n,r in enumerate(reader,2):
     rows+=1
     try:
      day=datetime.date.fromisoformat(r['date']);amount=D(r['cost']);assert amount.is_finite()
      assert r['currency'].strip() and r['resource_id'].strip() and r['charge_type'].strip()
      days.add(day);currencies.add(r['currency'].strip().upper());scopes.add(r['resource_id'].split('/')[2].lower() if r['resource_id'].lower().startswith('/subscriptions/') else 'UNKNOWN');total+=amount
     except (ValueError,decimal.InvalidOperation,AssertionError,IndexError,TypeError):issues.append('INVALID_ROW:'+str(n))
 else:issues.append('COST_EXPORT_NOT_AVAILABLE')
 if len(currencies)>1:issues.append('MIXED_CURRENCIES')
 if len(scopes)>1:issues.append('MULTIPLE_SUBSCRIPTIONS_REQUIRE_SCOPE_RECONCILIATION')
 if days and (max(days)-min(days)).days+1!=len(days):issues.append('MISSING_DAILY_PERIODS')
 if len(days)<30:issues.append('INSUFFICIENT_HISTORY_30_DAYS')
 status='VALIDATED_FORMAT_ONLY' if not issues else 'BLOCKED'
 result={'release':'CloudOpt FinOps Financial Evidence Acquisition and Validation RC1','status':status,'input_file':str(f),'rows':rows,'distinct_days':len(days),'currency':next(iter(currencies)) if len(currencies)==1 else None,'issues':issues,'observed_total_unreconciled':str(total) if rows and not issues else None,'billing_reconciled':False,'forecast_eligible':False,'savings_eligible':False,'limitations':['CSV format validation does not authenticate Azure billing provenance','Export completeness and billing reconciliation still required','No Azure API requests or retry claims']}
 out.write_text(json.dumps(result,indent=2));return result,out
if __name__=='__main__':
 result,p=run(sys.argv[1],sys.argv[2]);print('CLOUDOPT FINOPS BUILD 8.3 GENERATED');print('STATUS:',result['status']);print('ROWS:',result['rows']);print('DISTINCT DAYS:',result['distinct_days']);print('ISSUES:',len(result['issues']));print('FORECAST AND SAVINGS: BLOCKED');print('OUTPUT:',p)
