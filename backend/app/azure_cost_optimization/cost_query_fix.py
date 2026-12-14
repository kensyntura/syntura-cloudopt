"""Focused Azure Cost Management query repair. Keeps previously collected Monitor evidence intact."""
import json,subprocess,shutil,sys
from pathlib import Path
from datetime import datetime,timezone

def query(root):
 root=Path(root);path=root/'backend/data/azure_cost_optimization_live/latest.json'
 if not path.is_file():raise FileNotFoundError('Live evidence file missing; run Build 4.2 first')
 doc=json.loads(path.read_text(encoding='utf-8'))
 if doc.get('vm_count')!=1 or len(doc.get('resources',[]))!=1:raise ValueError('Expected one live VM; refusing ambiguous update')
 vm=doc['resources'][0];rid=vm['resource_id'];parts=rid.split('/')
 if len(parts)<3 or parts[1].lower()!='subscriptions':raise ValueError('Invalid full Azure resource ID')
 window_start=vm.get('window_start_utc');window_end=vm.get('window_end_utc')
 if not window_start or not window_end:raise ValueError('Original collection window missing')
 cli=shutil.which('az.cmd') or shutil.which('az.exe') or shutil.which('az')
 if not cli:raise RuntimeError('Azure CLI not found in process PATH')
 body={'type':'ActualCost','timeframe':'Custom','timePeriod':{'from':window_start,'to':window_end},
  'dataset':{'granularity':'Daily','aggregation':{'cost':{'name':'PreTaxCost','function':'Sum'}},
   'filter':{'dimensions':{'name':'ResourceId','operator':'In','values':[rid]}},
   'grouping':[{'type':'Dimension','name':'ResourceId'}]}}
 url=f'https://management.azure.com/subscriptions/{parts[2]}/providers/Microsoft.CostManagement/query?api-version=2023-03-01'
 result=subprocess.run([cli,'rest','--method','post','--url',url,'--body',json.dumps(body),'--output','json','--only-show-errors'],capture_output=True,text=True,timeout=120)
 vm['cost_query_status']='ERROR' if result.returncode else 'QUERY_SUCCEEDED'
 vm['cost']=None;vm['currency']=None;vm['billing_period']=None;vm['cost_records']=[]
 vm['errors']=[e for e in vm.get('errors',[]) if e.get('source')!='cost']
 if result.returncode:
  vm['errors'].append({'source':'cost','detail':(result.stderr or result.stdout)[:1000]})
 else:
  response=json.loads(result.stdout)
  props=response.get('properties',{})
  cols=[c.get('name') for c in props.get('columns',[])]
  for values in props.get('rows',[]):
   row=dict(zip(cols,values))
   amount=row.get('PreTaxCost',row.get('cost'))
   currency=row.get('Currency')
   resource=row.get('ResourceId')
   if resource and str(resource).strip().rstrip('/').lower()!=rid.rstrip('/').lower():continue
   if isinstance(amount,(int,float)) and not isinstance(amount,bool) and currency:
    vm['cost_records'].append({'amount':amount,'currency':currency,'usage_date':row.get('UsageDate'),'resource_id':resource})
  currencies={r['currency'] for r in vm['cost_records']}
  if vm['cost_records'] and len(currencies)==1:
   vm['cost']=sum(r['amount'] for r in vm['cost_records']);vm['currency']=next(iter(currencies))
   vm['billing_period']={'from':window_start,'to':window_end,'basis':'Cost Management custom query window'}
   vm['cost_query_status']='VERIFIED_RESOURCE_COST'
  elif not props.get('rows'):
   vm['cost_query_status']='NO_COST_ROWS_RETURNED'
  else:
   vm['cost_query_status']='COST_NOT_VERIFIED'
 doc['cost_query_fix']='RC1.2';doc['cost_query_updated_utc']=datetime.now(timezone.utc).isoformat()
 tmp=path.with_suffix('.rc12.tmp');tmp.write_text(json.dumps(doc,indent=2),encoding='utf-8');tmp.replace(path)
 print('CLOUDOPT COST QUERY RC1.2 COMPLETE')
 print('QUERY STATUS:',vm['cost_query_status']);print('VERIFIED COST RECORDS:',len(vm['cost_records']))
 print('CURRENCY:',vm['currency'] or 'NOT VERIFIED');print('MONITOR EVIDENCE: PRESERVED')
 print('NO TARGET SKU OR SAVINGS');print('OUTPUT:',path)
if __name__=='__main__':query(sys.argv[1])
