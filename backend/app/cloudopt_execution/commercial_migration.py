"""CloudOpt 8.3.9: run existing commercial/governance engines with scoped evidence.
No live Azure queries, no customer-global writes, no savings promotion.
"""
import argparse, hashlib, importlib.util, json, os, pathlib, sys, tempfile

ORDER=['financial_foundation','commitments','commercial_financial','governance','forecast_anomaly','financial_evidence','financial_reconcile','financial_recovery']
def save(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(x,indent=2),encoding='utf-8');os.replace(t,p)
def run(root,manifest):
 root=pathlib.Path(root).resolve();base=(root/'backend/data/cloudopt_customers').resolve();p=pathlib.Path(manifest).resolve()
 if not p.is_relative_to(base) or p.name!='manifest.json' or any(v.is_symlink() for v in [p,p.parent]):raise ValueError('Unscoped manifest')
 m=json.loads(p.read_text(encoding='utf-8-sig'))
 expected=base/m['customer_key']/m['provider']/m['tenant_key']/m['subscription_key']/m['run_id']/'manifest.json'
 if expected.resolve()!=p or m.get('schema')!='cloudopt.execution.v1' or m.get('provider')!='azure':raise PermissionError('Invalid run identity')
 data=json.loads((p.parent/'scoped_engine_result.json').read_text(encoding='utf-8-sig'))
 if (data.get('run_id'),data.get('tenant_id'),data.get('subscription_id'))!=(m['run_id'],m['tenant_key'],m['subscription_key']):raise PermissionError('Cross-run input')
 resources=data.get('resources',[])
 if not isinstance(resources,list) or len(resources)!=data.get('resource_count'):raise ValueError('Inventory count mismatch')
 for r in resources:
  if not str(r.get('id','')).lower().startswith('/subscriptions/'+m['subscription_key'].lower()+'/'):raise PermissionError('Cross-subscription evidence')
 results=[]
 with tempfile.TemporaryDirectory(prefix='cloudopt-commercial-scoped-') as tmp:
  stage=pathlib.Path(tmp);b=stage/'backend/data'
  save(b/'azure_canonical_evidence/latest.json',{'inventory':{'resources':resources}})
  save(b/'azure_cost_optimization_foundation/latest.json',{'release':'CloudOpt Azure Cost Optimization Foundation RC1.4','resources':[{'resource_id':r['id'],'resource_type':r.get('type'),'location':r.get('location'),'current_sku':None} for r in resources]})
  for name in ORDER:
   f=root/'backend/app/cloudopt_optimization'/(name+'.py')
   record={'engine':name,'state':'BLOCKED','reason':None,'source_sha256':hashlib.sha256(f.read_bytes()).hexdigest() if f.exists() else None}
   if not f.exists():record['reason']='ENGINE_NOT_INSTALLED'
   elif name in ('financial_foundation','forecast_anomaly','financial_evidence','financial_reconcile','financial_recovery'):
    record['reason']='VERIFIED_SCOPED_FINANCIAL_INPUT_OR_SAFE_COLLECTOR_REQUIRED'
   else:
    try:
     spec=importlib.util.spec_from_file_location('cloudopt_839_'+name,f);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
     output=module.run(str(stage))
     if not isinstance(output,tuple) or len(output)!=2 or not isinstance(output[1],dict):raise ValueError('Invalid legacy result')
     doc=output[1]
     if doc.get('savings_total') is not None or doc.get('confirmed_savings') is not None or doc.get('confirmed_recommendations'):raise ValueError('Unsupported financial promotion')
     # Inspect resource references in outputs for cross-scope evidence.
     def verify(v):
      if isinstance(v,dict):
       for k,item in v.items():
        if k in ('resource_id','id') and isinstance(item,str) and item.lower().startswith('/subscriptions/') and not item.lower().startswith('/subscriptions/'+m['subscription_key'].lower()+'/'):raise PermissionError('Cross-scope output')
        verify(item)
      elif isinstance(v,list):
       for item in v:verify(item)
     verify(doc)
     save(p.parent/('commercial_engine_'+name+'.json'),doc)
     record['state']='EXECUTED';record['release']=doc.get('release')
    except Exception as e:record['reason']=type(e).__name__+':'+str(e)[:160]
   results.append(record)
 report={'release':'CloudOpt Product-Wide Commercial Financial Governance Migration RC1','run_id':m['run_id'],'tenant_id':m['tenant_key'],'subscription_id':m['subscription_key'],'resource_count':len(resources),'engines':results,'executed_count':sum(x['state']=='EXECUTED' for x in results),'financial_state':'BLOCKED_UNVERIFIED','savings_total':None,'assessment_modified':False,'state':'PARTIAL_MIGRATION'}
 save(p.parent/'commercial_migration_result.json',report);return report
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',required=True);a.add_argument('--manifest',required=True);x=a.parse_args()
 try:
  r=run(x.root,x.manifest);print('CLOUDOPT BUILD 8.3.9 MIGRATION GATE PASS');print('RESOURCES:',r['resource_count']);print('ENGINES EXECUTED:',r['executed_count'],'OF',len(r['engines']))
  for e in r['engines']:print(e['engine'],e['state'],e['reason'] or '')
  print('FINANCIAL SAVINGS: BLOCKED');print('FROZEN ASSESSMENT: UNCHANGED')
 except Exception as e:print('MIGRATION BLOCKED:',type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
