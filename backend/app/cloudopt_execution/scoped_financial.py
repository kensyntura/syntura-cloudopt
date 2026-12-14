"""CloudOpt 8.3.10.1: monthly Cost Analysis plus legacy detailed export adapter."""
import argparse,csv,datetime as dt,hashlib,importlib.util,json,os,pathlib,re,sys
from decimal import Decimal,InvalidOperation
GUID=re.compile(r'^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$')
MONTH={'UsageDate','Cost','Currency'}
DETAIL=[{'date','cost','currency','resource_id','charge_type'}, {'Date','CostInBillingCurrency','BillingCurrency','ResourceId','ChargeType'}, {'ChargePeriodStart','BilledCost','BillingCurrency','ResourceId','ChargeCategory'}]
def atomic(p,obj):
 tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(obj,indent=2),encoding='utf-8');os.replace(tmp,p)
def identity(root,manifest):
 root=pathlib.Path(root).resolve();base=(root/'backend/data/cloudopt_customers').resolve();p=pathlib.Path(manifest).resolve()
 if p.name!='manifest.json' or not p.is_relative_to(base) or p.is_symlink() or any(x.is_symlink() for x in p.parents if x!=base):raise ValueError('Unscoped or linked manifest')
 m=json.loads(p.read_text(encoding='utf-8-sig'))
 if m.get('schema')!='cloudopt.execution.v1' or m.get('provider')!='azure' or not GUID.fullmatch(str(m.get('subscription_key',''))):raise ValueError('Invalid Azure manifest')
 expected=base/m['customer_key']/m['provider']/m['tenant_key']/m['subscription_key']/m['run_id']/'manifest.json'
 if expected.resolve()!=p:raise PermissionError('Manifest identity mismatch')
 return root,base,p,m
def amount(s):
 v=Decimal(s)
 if not v.is_finite():raise ValueError('Nonfinite cost')
 return v
def monthly(f):
 with f.open(newline='',encoding='utf-8-sig') as h:
  reader=csv.DictReader(h);names=set(reader.fieldnames or [])
  if not MONTH.issubset(names):raise ValueError('Unsupported monthly schema')
  actual=[];forecast=[];currency=None;dates=set()
  for index,row in enumerate(reader,2):
   if not row or not any((v or '').strip() for v in row.values()):continue
   try:day=dt.date.fromisoformat(row['UsageDate'].strip())
   except (ValueError,AttributeError):raise ValueError('Invalid UsageDate at row '+str(index))
   c=(row.get('Currency') or '').strip().upper()
   if not re.fullmatch('[A-Z]{3}',c) or (currency is not None and c!=currency):raise ValueError('Invalid or mixed currency at row '+str(index))
   currency=c
   cost=(row.get('Cost') or '').strip();future=(row.get('ForecastCost') or '').strip()
   if cost:
    if day.day!=1 or day.isoformat() in dates:raise ValueError('Duplicate or non-monthly date at row '+str(index))
    dates.add(day.isoformat());value=amount(cost)
    actual.append({'month':day.isoformat(),'cost':str(value),'currency':c})
   elif future:
    forecast.append({'as_of':day.isoformat(),'forecast_cost':str(amount(future)),'currency':c,'status':'SOURCE_FORECAST_NOT_VERIFIED'})
   else:raise ValueError('Missing cost and forecast at row '+str(index))
   if cost and future:raise ValueError('Ambiguous actual and forecast at row '+str(index))
  if not actual:raise ValueError('No actual monthly cost observations')
  actual.sort(key=lambda x:x['month']);total=sum((Decimal(x['cost']) for x in actual),Decimal('0'))
  gaps=[]
  for a,b in zip(actual,actual[1:]):
   y,mo=map(int,a['month'][:7].split('-'));expected=f'{y+int(mo==12):04d}-{mo%12+1:02d}-01'
   if b['month']!=expected:gaps.append({'after':a['month'],'before':b['month']})
  return {'months':actual,'forecast_rows':forecast,'month_count':len(actual),'currency':currency,'total_actual_cost':str(total),'missing_month_intervals':gaps,'cost_scope':'SUBSCRIPTION_MONTHLY','resource_level':False}
def execute(root,manifest,csv_path):
 root,base,p,m=identity(root,manifest);f=pathlib.Path(csv_path).resolve()
 if not f.is_file() or f.suffix.lower()!='.csv':raise FileNotFoundError('Cost CSV missing')
 if f.is_relative_to(base) and not f.is_relative_to(p.parent):raise PermissionError('Cross-customer evidence source')
 with f.open(newline='',encoding='utf-8-sig') as h:columns=set(csv.reader(h).__next__())
 sha=hashlib.sha256(f.read_bytes()).hexdigest()
 if MONTH.issubset(columns):
  parsed=monthly(f)
  report={'schema':'cloudopt.financial.monthly.v1','run_id':m['run_id'],'customer_key':m['customer_key'],'tenant_id':m['tenant_key'],'subscription_id':m['subscription_key'],'source_filename':f.name,'source_sha256':sha,'provenance':'USER_ATTRIBUTED_TO_MANIFEST_SCOPE_NOT_EMBEDDED_IN_CSV',**parsed,'billing_reconciled':False,'forecast_eligible':False,'savings_eligible':False,'state':'MONTHLY_COST_HISTORY_IMPORTED_UNRECONCILED'}
  atomic(p.parent/'monthly_cost_history.json',report)
  atomic(p.parent/'scoped_financial_result.json',report)
  return report
 if any(schema.issubset(columns) for schema in DETAIL):
  original=root/'backend/app/cloudopt_execution/scoped_financial_detailed_rc1.py'
  if not original.is_file():raise FileNotFoundError('Existing detailed export adapter backup missing')
  spec=importlib.util.spec_from_file_location('cloudopt_existing_detailed_financial',original)
  mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
  return mod.execute(str(root),str(p),str(f))
 raise ValueError('Unsupported CSV columns; monthly Cost Analysis or detailed export required')
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--root',required=True);parser.add_argument('--manifest',required=True);parser.add_argument('--csv',required=True);a=parser.parse_args()
 try:
  result=execute(a.root,a.manifest,a.csv)
  print('CLOUDOPT BUILD 8.3.10.1 FINANCIAL IMPORT PASS');print('STATE:',result['state']);print('MONTHS:',result.get('month_count','N/A'));print('CURRENCY:',result.get('currency','N/A'));print('HISTORICAL TOTAL:',result.get('total_actual_cost','N/A'));print('BILLING RECONCILIATION AND SAVINGS: BLOCKED')
 except Exception as exc:print('FINANCIAL IMPORT BLOCKED:',type(exc).__name__,str(exc),file=sys.stderr);sys.exit(1)
