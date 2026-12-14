"""CloudOpt 8.3.11: scoped historical monthly analytics and optional reference comparison.
No forecasting, resource-level savings, or authoritative invoice attestation.
"""
import argparse,datetime as dt,json,os,pathlib,sys,hashlib
from decimal import Decimal,InvalidOperation

def atomic(path,obj):
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,indent=2),encoding='utf-8');os.replace(tmp,path)
def load_run(root,manifest):
 root=pathlib.Path(root).resolve();base=(root/'backend/data/cloudopt_customers').resolve();p=pathlib.Path(manifest).resolve()
 if p.name!='manifest.json' or not p.is_relative_to(base) or p.is_symlink():raise ValueError('Unscoped manifest')
 m=json.loads(p.read_text(encoding='utf-8-sig'))
 expected=base/m['customer_key']/m['provider']/m['tenant_key']/m['subscription_key']/m['run_id']/'manifest.json'
 if expected.resolve()!=p or m.get('schema')!='cloudopt.execution.v1':raise PermissionError('Manifest identity mismatch')
 f=p.parent/'monthly_cost_history.json'
 if not f.is_file():raise FileNotFoundError('Run Build 8.3.10.1 monthly import first')
 x=json.loads(f.read_text(encoding='utf-8-sig'))
 if (x.get('run_id'),x.get('tenant_id'),x.get('subscription_id'))!=(m['run_id'],m['tenant_key'],m['subscription_key']):raise PermissionError('Cross-run financial input')
 if x.get('schema')!='cloudopt.financial.monthly.v1' or x.get('resource_level') is not False:raise ValueError('Unsupported monthly evidence')
 return p,m,f,x

def analytics(root,manifest,reference=None):
 p,m,source,x=load_run(root,manifest)
 rows=x.get('months',[])
 if not isinstance(rows,list) or len(rows)!=x.get('month_count') or not rows:raise ValueError('Invalid monthly history')
 currency=x.get('currency');ordered=[];seen=set()
 for row in rows:
  day=dt.date.fromisoformat(row['month'])
  if day.day!=1 or row.get('currency')!=currency or row['month'] in seen:raise ValueError('Invalid month or currency')
  seen.add(row['month']);amount=Decimal(row['cost'])
  if not amount.is_finite():raise ValueError('Nonfinite cost')
  ordered.append((row['month'],amount))
 ordered.sort();trend=[]
 for i,(month,cost) in enumerate(ordered):
  prior=ordered[i-1][1] if i else None
  change=cost-prior if prior is not None else None
  pct=(change/prior*100) if prior not in (None,Decimal('0')) else None
  trend.append({'month':month,'actual_cost':str(cost),'change_from_prior':str(change) if change is not None else None,'change_percent':str(pct) if pct is not None else None})
 total=sum((v for _,v in ordered),Decimal('0'))
 result={'release':'CloudOpt Product-Wide Monthly Financial Analytics RC1','schema':'cloudopt.financial.analytics.v1',
  'run_id':m['run_id'],'tenant_id':m['tenant_key'],'subscription_id':m['subscription_key'],
  'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'currency':currency,
  'month_count':len(ordered),'first_month':ordered[0][0],'last_month':ordered[-1][0],
  'historical_total':str(total),'monthly_trend':trend,'source_forecast_rows_excluded':len(x.get('forecast_rows',[])),
  'historical_average':str(total/len(ordered)),'budget_variance':None,'forecast':None,
  'invoice_reconciliation':'NOT_VERIFIED','reconciliation_comparison':None,
  'resource_level_savings':None,'financial_promotion':'BLOCKED','report_ready_for_historical_trends':True,
  'limitations':['Subscription monthly summary, not resource-level expenditure','Invoice provenance not independently verified','Forecast entries excluded from actuals']}
 if reference is not None:
  ref=pathlib.Path(reference).resolve()
  if not ref.is_file():raise FileNotFoundError('Reference file missing')
  data=json.loads(ref.read_text(encoding='utf-8-sig'))
  if data.get('subscription_id')!=m['subscription_key'] or data.get('currency')!=currency or data.get('first_month')!=ordered[0][0] or data.get('last_month')!=ordered[-1][0]:raise PermissionError('Reference scope, currency or period mismatch')
  expected=Decimal(str(data['reference_total']))
  if not expected.is_finite():raise ValueError('Invalid reference')
  result['reconciliation_comparison']={'reference_total':str(expected),'difference':str(total-expected),'reference_source':data.get('source','USER_SUPPLIED_UNVERIFIED'),'status':'REFERENCE_COMPARISON_ONLY'}
 atomic(p.parent/'financial_analytics.json',result)
 atomic(p.parent/'financial_reporting_handoff.json',{'run_id':m['run_id'],'subscription_id':m['subscription_key'],'currency':currency,'months':len(ordered),'historical_total':str(total),'historical_trends_available':True,'forecast_available':False,'savings_available':False,'billing_reconciled':False})
 return result
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',required=True);a.add_argument('--manifest',required=True);a.add_argument('--reference');args=a.parse_args()
 try:
  r=analytics(args.root,args.manifest,args.reference)
  print('CLOUDOPT BUILD 8.3.11 ANALYTICS PASS');print('MONTHS:',r['month_count']);print('CURRENCY:',r['currency']);print('HISTORICAL TOTAL:',r['historical_total']);print('INVOICE RECONCILIATION AND SAVINGS: BLOCKED')
 except Exception as e:print('FINANCIAL ANALYTICS BLOCKED:',type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
