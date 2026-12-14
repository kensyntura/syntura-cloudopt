"""CloudOpt 8.3.1 Azure Cost Management Query collector. Read only, resumable, bounded retries."""
import argparse,csv,datetime as dt,json,os,random,re,sys,time,urllib.request,urllib.error
from pathlib import Path
from urllib.parse import urlparse
API='2025-03-01'; HOST='management.azure.com'
def month_chunks(start,end):
 d=start
 while d<=end:
  nxt=(d.replace(day=28)+dt.timedelta(days=4)).replace(day=1)
  last=min(end,nxt-dt.timedelta(days=1));yield d,last;d=last+dt.timedelta(days=1)
def retry_seconds(headers,attempt):
 for key in ('x-ms-ratelimit-microsoft.consumption-retry-after','Retry-After'):
  try:return max(1,min(300,int(float(headers.get(key,'')))))
  except (TypeError,ValueError):pass
 return min(120,2**attempt+random.random())
def request(url,token,body=None,max_attempts=5):
 parsed=urlparse(url)
 if parsed.scheme!='https' or parsed.hostname!=HOST or not parsed.path.startswith('/subscriptions/') or '/providers/Microsoft.CostManagement/query' not in parsed.path:raise ValueError('Unsafe nextLink URL')
 for attempt in range(max_attempts):
  req=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','ClientType':'SynturaCloudOptFinOps'},method='POST')
  try:
   with urllib.request.urlopen(req,timeout=90) as resp:return json.load(resp)
  except urllib.error.HTTPError as e:
   if e.code in (429,503) and attempt+1<max_attempts:
    wait=retry_seconds(e.headers,attempt);print('RETRYABLE HTTP',e.code,'WAIT_SECONDS',round(wait,1),flush=True);time.sleep(wait);continue
   raise RuntimeError('Azure Cost Management HTTP '+str(e.code)+' (no data promoted)') from None
 raise RuntimeError('Retry limit reached')
def run(root,subscription,start,end,token):
 if not re.fullmatch(r'[0-9a-fA-F-]{36}',subscription):raise ValueError('Subscription must be GUID')
 if end<start or (end-start).days>396:raise ValueError('Date range invalid or too large')
 base=Path(root)/'backend/data';dest=base/'cloudopt_finops_cost_acquisition';dest.mkdir(parents=True,exist_ok=True)
 checkpoint=dest/('checkpoint_'+subscription.lower()+'.json')
 state=json.loads(checkpoint.read_text()) if checkpoint.exists() else {'subscription':subscription.lower(),'completed':{}}
 if state.get('subscription')!=subscription.lower():raise ValueError('Checkpoint scope mismatch')
 scope='/subscriptions/'+subscription
 url='https://'+HOST+scope+'/providers/Microsoft.CostManagement/query?api-version='+API
 for first,last in month_chunks(start,end):
  key=first.isoformat()+'_'+last.isoformat()
  if key in state['completed']:continue
  body={'type':'ActualCost','timeframe':'Custom','timePeriod':{'from':first.isoformat()+'T00:00:00Z','to':last.isoformat()+'T23:59:59Z'},'dataset':{'granularity':'Daily','aggregation':{'totalCost':{'name':'Cost','function':'Sum'}},'grouping':[{'type':'Dimension','name':'ResourceId'},{'type':'Dimension','name':'ChargeType'}]}}
  records=[];page=url
  while page:
   response=request(page,token,body)
   props=response.get('properties') or {};columns=[x['name'] for x in props.get('columns',[])]
   required={'UsageDate','ResourceId','ChargeType'}
   if not required.issubset(columns) or not ('Cost' in columns or 'PreTaxCost' in columns) or not ('Currency' in columns or 'BillingCurrency' in columns):raise ValueError('Unsupported Azure query schema: '+','.join(columns))
   for row in props.get('rows',[]):
    item=dict(zip(columns,row));raw=str(item['UsageDate']);date=dt.datetime.strptime(raw,'%Y%m%d').date() if len(raw)==8 else dt.date.fromisoformat(raw[:10]);
    if date<first or date>last:raise ValueError('Out-of-window cost row')
    records.append({'date':date.isoformat(),'cost':str(item.get('Cost',item.get('PreTaxCost'))),'currency':str(item.get('Currency',item.get('BillingCurrency'))),'resource_id':str(item['ResourceId']),'charge_type':str(item['ChargeType'])})
   page=props.get('nextLink')
  chunk=dest/('chunk_'+subscription.lower()+'_'+key+'.csv');temp=chunk.with_suffix('.tmp')
  with temp.open('w',newline='',encoding='utf-8') as f:
   w=csv.DictWriter(f,fieldnames=['date','cost','currency','resource_id','charge_type']);w.writeheader();w.writerows(records)
  os.replace(temp,chunk);state['completed'][key]={'file':chunk.name,'rows':len(records)}
  temp=checkpoint.with_suffix('.tmp');temp.write_text(json.dumps(state,indent=2));os.replace(temp,checkpoint)
  print('CHUNK COMPLETE',key,'ROWS',len(records),flush=True)
 combined=base/'azure_cost_exports/daily_cost.csv';combined.parent.mkdir(parents=True,exist_ok=True)
 tmp=combined.with_suffix('.tmp');count=0
 with tmp.open('w',newline='',encoding='utf-8') as f:
  w=csv.DictWriter(f,fieldnames=['date','cost','currency','resource_id','charge_type']);w.writeheader()
  for first,last in month_chunks(start,end):
   key=first.isoformat()+'_'+last.isoformat();entry=state['completed'].get(key)
   if not entry:raise RuntimeError('Missing chunk '+key)
   with (dest/entry['file']).open(newline='',encoding='utf-8') as source:
    for row in csv.DictReader(source):w.writerow(row);count+=1
 os.replace(tmp,combined)
 manifest={'release':'CloudOpt FinOps Cost Acquisition RC1','subscription':subscription,'start':start.isoformat(),'end':end.isoformat(),'rows':count,'chunks':len(list(month_chunks(start,end))),'status':'ACQUIRED_UNRECONCILED','billing_reconciled':False,'savings_eligible':False,'export':str(combined)}
 (dest/'latest.json').write_text(json.dumps(manifest,indent=2));return manifest
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--subscription',required=True);p.add_argument('--from-date',required=True);p.add_argument('--to-date',required=True);p.add_argument('--token-env',default='CLOUDOPT_AZURE_TOKEN');a=p.parse_args()
 token=os.environ.get(a.token_env)
 if not token:sys.exit('BLOCKED: Azure token unavailable; no cost data generated')
 result=run(a.root,a.subscription,dt.date.fromisoformat(a.from_date),dt.date.fromisoformat(a.to_date),token)
 print('CLOUDOPT BUILD 8.3.1 ACQUISITION COMPLETE');print('ROWS:',result['rows']);print('BILLING RECONCILIATION: PENDING');print('EXPORT:',result['export'])
