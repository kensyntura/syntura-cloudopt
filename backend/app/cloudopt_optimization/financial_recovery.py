"""CloudOpt 8.3.3.1: bounded Cost Management diagnostic and export-file ingestion.
Read only. Does not configure Azure exports or certify invoice reconciliation.
"""
import argparse,csv,datetime as dt,hashlib,json,os,pathlib,random,re,subprocess,sys,time,urllib.request,urllib.error
from decimal import Decimal,InvalidOperation

FIELDS=['date','cost','currency','resource_id','charge_type']
HOST='management.azure.com'
def atomic_json(path,obj):
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,indent=2),encoding='utf-8');os.replace(tmp,path)
def date_parse(s):
 for fmt in ('%Y-%m-%d','%m/%d/%Y','%Y%m%d'):
  try:return dt.datetime.strptime(s.strip()[:10],fmt).date().isoformat()
  except ValueError:pass
 raise ValueError('invalid date')
def import_export(source,dest,subscription):
 """Accept only recognized columns; preserve provenance, do not infer missing costs."""
 mappings=[('date','cost','currency','resource_id','charge_type'),('Date','CostInBillingCurrency','BillingCurrency','ResourceId','ChargeType'),('ChargePeriodStart','BilledCost','BillingCurrency','ResourceId','ChargeCategory')]
 rows=[];errors=[];currencies=set();days=set();nonzero=0;files=sorted(source.glob('*.csv')) if source.is_dir() else [source]
 if not files or any(not p.is_file() for p in files):errors.append('EXPORT_NOT_FOUND')
 fingerprints={}
 for f in files:
  if not f.is_file():continue
  fingerprints[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
  with f.open(newline='',encoding='utf-8-sig') as h:
   reader=csv.DictReader(h);names=set(reader.fieldnames or [])
   mapping=next((m for m in mappings if set(m).issubset(names)),None)
   if mapping is None:errors.append('UNSUPPORTED_SCHEMA:'+f.name);continue
   for number,item in enumerate(reader,2):
    try:
     date=date_parse(item[mapping[0]]);amount=Decimal(item[mapping[1]])
     if not amount.is_finite():raise ValueError('nonfinite')
     currency=item[mapping[2]].strip().upper();rid=item[mapping[3]].strip();charge=item[mapping[4]].strip()
     match=re.match(r'^/subscriptions/([0-9a-fA-F-]{36})(?:/|$)',rid,re.I)
     if not match or match.group(1).lower()!=subscription.lower() or not currency or not charge:raise ValueError('scope or fields')
     days.add(date);currencies.add(currency);nonzero+=int(amount!=0)
     rows.append(dict(date=date,cost=str(amount),currency=currency,resource_id=rid,charge_type=charge))
    except (KeyError,ValueError,InvalidOperation,TypeError):errors.append('INVALID_ROW:'+f.name+':'+str(number))
 if len(currencies)!=1:errors.append('CURRENCY_NOT_UNIQUE')
 if rows and nonzero==0:errors.append('ALL_ZERO_COST_UNVERIFIED')
 if len(days)<30:errors.append('INSUFFICIENT_HISTORY')
 if days and (dt.date.fromisoformat(max(days))-dt.date.fromisoformat(min(days))).days+1!=len(days):errors.append('MISSING_DAILY_PERIODS')
 normalized=dest/'normalized_export.csv'
 if rows and not any(e.startswith(('INVALID_ROW','UNSUPPORTED_SCHEMA')) for e in errors):
  tmp=normalized.with_suffix('.tmp')
  with tmp.open('w',newline='',encoding='utf-8') as f:
   writer=csv.DictWriter(f,fieldnames=FIELDS);writer.writeheader();writer.writerows(rows)
  os.replace(tmp,normalized)
 return {'source_fingerprints':fingerprints,'rows':len(rows),'distinct_days':len(days),'nonzero_rows':nonzero,'currencies':sorted(currencies),'issues':errors,'normalized_csv':str(normalized) if normalized.exists() else None,'billing_reconciled':False,'savings_eligible':False,'state':'EXPORT_INGESTED_UNRECONCILED' if rows else 'BLOCKED'}
def wait_seconds(headers,attempt):
 for name in ('x-ms-ratelimit-microsoft.consumption-retry-after','Retry-After'):
  try:return min(300,max(1,float(headers.get(name))))
  except (TypeError,ValueError):pass
 return min(90,5*2**attempt+random.random())
def query(subscription,start,end,dest,attempts=3):
 """At most one diagnostic query per invocation, bounded retries and cooldown."""
 checkpoint=dest/'query_state.json';now=time.time()
 if checkpoint.exists():
  prior=json.loads(checkpoint.read_text(encoding='utf-8'))
  if prior.get('next_allowed_epoch',0)>now:
   return {'state':'COOLDOWN','retry_after_seconds':int(prior['next_allowed_epoch']-now),'billing_reconciled':False}
 cli=__import__('shutil').which('az.cmd') or __import__('shutil').which('az.exe') or __import__('shutil').which('az')
 if not cli:return {'state':'BLOCKED','error':'AZ_CLI_NOT_FOUND'}
 token_call=subprocess.run([cli,'account','get-access-token','--subscription',subscription,'--resource','https://management.azure.com/','--output','json'],capture_output=True,text=True,timeout=45)
 if token_call.returncode:return {'state':'BLOCKED','error':'AZURE_CLI_AUTHENTICATION_FAILED'}
 token=json.loads(token_call.stdout)['accessToken']
 url='https://'+HOST+'/subscriptions/'+subscription+'/providers/Microsoft.CostManagement/query?api-version=2023-03-01'
 body={'type':'ActualCost','timeframe':'Custom','timePeriod':{'from':start+'T00:00:00Z','to':end+'T23:59:59Z'},'dataset':{'granularity':'None','aggregation':{'totalCost':{'name':'Cost','function':'Sum'}}}}
 for attempt in range(attempts):
  req=urllib.request.Request(url,data=json.dumps(body).encode('utf-8'),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','ClientType':'SynturaCloudOptFinOps'},method='POST')
  try:
   with urllib.request.urlopen(req,timeout=90) as response:payload=json.load(response)
   props=payload.get('properties',{});result={'state':'RETURNED_UNRECONCILED','columns':props.get('columns',[]),'rows':props.get('rows',[])[:20],'next_link_present':bool(props.get('nextLink')),'billing_reconciled':False}
   atomic_json(checkpoint,{'next_allowed_epoch':time.time()+86400,'last_state':result['state']});return result
  except urllib.error.HTTPError as exc:
   if exc.code in (429,503):
    delay=wait_seconds(exc.headers,attempt)
    atomic_json(checkpoint,{'next_allowed_epoch':time.time()+max(delay,3600),'last_state':'THROTTLED'})
    if attempt+1<attempts:time.sleep(delay);continue
    return {'state':'THROTTLED','http_status':exc.code,'retry_after_seconds':round(delay),'billing_reconciled':False}
   return {'state':'ERROR','http_status':exc.code,'billing_reconciled':False}
  except (OSError,ValueError) as exc:return {'state':'ERROR','error':type(exc).__name__,'billing_reconciled':False}
 return {'state':'BLOCKED','billing_reconciled':False}
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--subscription',required=True);p.add_argument('--export-path');p.add_argument('--query-once',action='store_true');p.add_argument('--start');p.add_argument('--end');a=p.parse_args()
 if not re.fullmatch('[0-9a-fA-F-]{36}',a.subscription):p.error('Invalid subscription GUID')
 dest=pathlib.Path(a.root)/'backend/data/cloudopt_finops_cost_recovery';dest.mkdir(parents=True,exist_ok=True)
 result={'release':'CloudOpt FinOps Cost Throttling and Export Recovery RC1','subscription':a.subscription,'state':'BLOCKED','export':None,'query':None,'billing_reconciled':False,'forecast_eligible':False,'savings_eligible':False}
 if a.export_path:result['export']=import_export(pathlib.Path(a.export_path),dest,a.subscription)
 if a.query_once:
  if not a.start or not a.end:p.error('Query requires --start and --end')
  result['query']=query(a.subscription,a.start,a.end,dest)
 if result['export'] and result['export']['rows']:result['state']='EXPORT_INGESTED_UNRECONCILED'
 atomic_json(dest/'latest.json',result)
 print('CLOUDOPT FINOPS BUILD 8.3.3.1 GENERATED');print('STATE:',result['state']);print('EXPORT ROWS:',(result['export'] or {}).get('rows',0));print('QUERY:',(result['query'] or {}).get('state','NOT_RUN'));print('BILLING RECONCILIATION AND SAVINGS: BLOCKED');print('OUTPUT:',dest/'latest.json')
if __name__=='__main__':main()
