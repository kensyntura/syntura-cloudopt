"""CloudOpt Azure 4.2: read-only Azure CLI evidence acquisition. No login or credential persistence."""
import csv,json,subprocess,sys,uuid,shutil,os
from pathlib import Path
from datetime import datetime,timezone,timedelta

METRICS=['Percentage CPU','Disk Read Bytes','Disk Write Bytes','Network In Total','Network Out Total']
def az(*args,timeout=90):
 try:
  cli=shutil.which('az.cmd') or shutil.which('az.exe') or shutil.which('az')
  if not cli:return None,'AZURE_CLI_NOT_FOUND_IN_PROCESS_PATH'
  p=subprocess.run([cli,*args,'--output','json','--only-show-errors'],capture_output=True,text=True,timeout=timeout)
  if p.returncode:return None,(p.stderr or p.stdout or 'Azure CLI command failed')[:450]
  return json.loads(p.stdout or '{}'),None
 except (OSError,subprocess.TimeoutExpired,ValueError) as e:return None,type(e).__name__+': '+str(e)[:250]
def run(root):
 root=Path(root);base=root/'backend'/'data';source=base/'azure_cost_optimization_acquisition'/'latest.json'
 if not source.exists():raise FileNotFoundError('Run Build 4.1 acquisition plan first')
 plan=json.loads(source.read_text(encoding='utf-8-sig'))
 if plan.get('release')!='CloudOpt Azure Cost Optimization Utilization and Cost Acquisition RC1':raise ValueError('Wrong acquisition baseline')
 now=datetime.now(timezone.utc);start=now-timedelta(days=30)
 stamp=lambda d:d.strftime('%Y-%m-%dT%H:%M:%SZ')
 account,error=az('account','show')
 if error:raise RuntimeError('Azure CLI invocation failed; existing login was not checked. '+error)
 results=[]
 for item in plan.get('vm_acquisition_plan',[]):
  rid=item['resource_id'];row={'resource_id':rid,'current_sku':item.get('current_sku'),'region':item.get('region'),
   'window_start_utc':stamp(start),'window_end_utc':stamp(now),'metrics':{},'cost':None,'currency':None,'billing_period':None,'errors':[]}
  # VM configuration via existing Azure identity, read only.
  vm,e=az('vm','show','--ids',rid)
  if e:row['errors'].append({'source':'vm','detail':e})
  elif isinstance(vm,dict):
   row['current_sku']=((vm.get('hardwareProfile') or {}).get('vmSize') or row['current_sku'])
   row['region']=vm.get('location') or row['region']
  # Query supported platform metrics individually. Memory is intentionally not fabricated.
  for metric in METRICS:
   response,e=az('monitor','metrics','list','--resource',rid,'--metric',metric,
      '--start-time',stamp(start),'--end-time',stamp(now),'--interval','PT1H','--aggregation','Average','Maximum',timeout=120)
   if e:row['metrics'][metric]={'state':'ERROR','error':e};continue
   series=[]
   for m in (response or {}).get('value',[]):
    for ts in m.get('timeseries',[]):
     for pt in ts.get('data',[]):
      if isinstance(pt.get('average'),(int,float)) or isinstance(pt.get('maximum'),(int,float)):
       series.append({'timestamp':pt.get('timeStamp'),'average':pt.get('average'),'maximum':pt.get('maximum')})
   row['metrics'][metric]={'state':'COLLECTED' if series else 'NO_USABLE_POINTS','unit':next((m.get('unit') for m in (response or {}).get('value',[]) if m.get('unit')),None),
    'aggregation':['Average','Maximum'],'points':series,'point_count':len(series)}
  row['metrics']['Guest memory']={'state':'NOT_COLLECTED','reason':'Guest memory requires an enabled guest agent and supported counters; no assumption made.'}
  # Cost Management Query at subscription scope. ResourceId dimension is filtered and grouped.
  sub=rid.split('/')[2]
  body={'type':'ActualCost','timeframe':'Custom','timePeriod':{'from':stamp(start),'to':stamp(now)},
   'dataset':{'granularity':'Daily','aggregation':{'cost':{'name':'PreTaxCost','function':'Sum'}},
    'filter':{'dimensions':{'name':'ResourceId','operator':'In','values':[rid]}},
    'grouping':[{'type':'Dimension','name':'ResourceId'},{'type':'Dimension','name':'Currency'}]}}
  # Azure CLI rest avoids introducing an independent auth mechanism.
  payload,e=az('rest','--method','post','--url',f'https://management.azure.com/subscriptions/{sub}/providers/Microsoft.CostManagement/query?api-version=2023-03-01','--body',json.dumps(body),timeout=120)
  if e:row['errors'].append({'source':'cost','detail':e})
  else:
   props=(payload or {}).get('properties') or {};columns=[x.get('name') for x in props.get('columns',[])]
   records=[]
   for vals in props.get('rows',[]):
    obj=dict(zip(columns,vals))
    amount=obj.get('PreTaxCost',obj.get('cost'))
    currency=obj.get('Currency')
    if isinstance(amount,(int,float)) and currency:records.append({'amount':amount,'currency':currency,'period':obj.get('UsageDate'),'resource_id':obj.get('ResourceId')})
   row['cost_records']=records
   if records:
    currencies={x['currency'] for x in records}
    if len(currencies)==1:row['cost']=sum(x['amount'] for x in records);row['currency']=currencies.pop();row['billing_period']={'from':stamp(start),'to':stamp(now)}
  results.append(row)
 output={'release':'CloudOpt Azure Live Utilization and Cost Evidence RC1','generated_utc':stamp(now),
  'subscription_context':account.get('id'),'vm_count':len(results),'resources':results,
  'recommendations':[],'savings_total':None,'state':'COLLECTION_COMPLETE_WITH_EXPLICIT_GAPS',
  'guardrails':['Read-only Azure CLI existing authentication','Missing or unsupported metrics never converted to zero','Cost uses actual Cost Management results only','No SKU recommendations or savings without pricing and compatibility']}
 dest=base/'azure_cost_optimization_live';dest.mkdir(parents=True,exist_ok=True)
 path=dest/'latest.json';path.write_text(json.dumps(output,indent=2),encoding='utf-8')
 return path,output
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT AZURE LIVE EVIDENCE COLLECTION RC1 COMPLETE');print('VM RESOURCES:',r['vm_count']);print('OUTPUT:',p);print('NO RECOMMENDATIONS OR SAVINGS')
