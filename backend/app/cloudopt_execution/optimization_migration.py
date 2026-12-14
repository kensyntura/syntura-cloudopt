"""CloudOpt 8.3.8: run unchanged optimization engines against scoped disposable evidence.
Does not collect telemetry, costs, or run frozen Azure Assessment.
"""
import argparse,hashlib,importlib.util,json,os,pathlib,sys,tempfile,traceback

ENGINE_ORDER=['unused_detection','relationship_verification','idle_detection','compute_rightsizing','storage_optimization','database_optimization','application_optimization']
def atomic(path,obj):
 path.parent.mkdir(parents=True,exist_ok=True)
 temp=path.with_suffix('.tmp');temp.write_text(json.dumps(obj,indent=2),encoding='utf-8');os.replace(temp,path)
def scoped(root,manifest):
 root=pathlib.Path(root).resolve();base=(root/'backend/data/cloudopt_customers').resolve();p=pathlib.Path(manifest).resolve()
 if not p.is_relative_to(base) or p.name!='manifest.json':raise ValueError('Manifest not scoped')
 m=json.loads(p.read_text(encoding='utf-8-sig'))
 expected=base/m['customer_key']/m['provider']/m['tenant_key']/m['subscription_key']/m['run_id']/'manifest.json'
 if expected.resolve()!=p or m.get('schema')!='cloudopt.execution.v1' or m.get('provider')!='azure':raise PermissionError('Invalid run identity')
 source=p.parent/'scoped_engine_result.json';data=json.loads(source.read_text(encoding='utf-8-sig'))
 if (data.get('run_id'),data.get('tenant_id'),data.get('subscription_id'))!=(m['run_id'],m['tenant_key'],m['subscription_key']):raise PermissionError('Cross-run evidence')
 resources=data.get('resources')
 if not isinstance(resources,list) or len(resources)!=data.get('resource_count'):raise ValueError('Invalid inventory count')
 for r in resources:
  if not str(r.get('id','')).lower().startswith('/subscriptions/'+m['subscription_key'].lower()+'/'):raise PermissionError('Cross-subscription evidence')
 return root,p,m,resources

def execute(root,manifest):
 root,p,m,resources=scoped(root,manifest)
 originals=root/'backend/app/cloudopt_optimization';results=[]
 with tempfile.TemporaryDirectory(prefix='cloudopt-opt838-') as tmp:
  stage=pathlib.Path(tmp);base=stage/'backend/data'
  atomic(base/'azure_canonical_evidence/latest.json',{'inventory':{'resources':resources}})
  atomic(base/'azure_cost_optimization_foundation/latest.json',{'release':'CloudOpt Azure Cost Optimization Foundation RC1.4','resources':[{'resource_id':r['id'],'resource_type':r.get('type'),'location':r.get('location'),'current_sku':None} for r in resources]})
  # Existing original discovery/rules chain is an actual dependency for selected engines.
  for name in ['discovery','optimization_rules']+ENGINE_ORDER:
   f=originals/(name+'.py');rec={'engine':name,'status':'BLOCKED','source_sha256':None,'reason':None,'candidate_count':None}
   if not f.is_file():rec['reason']='ENGINE_FILE_MISSING';results.append(rec);continue
   rec['source_sha256']=hashlib.sha256(f.read_bytes()).hexdigest()
   try:
    spec=importlib.util.spec_from_file_location('cloudopt_838_'+name,f);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    output=mod.run(str(stage))
    if not isinstance(output,tuple) or len(output)!=2 or not isinstance(output[1],dict):raise ValueError('Invalid legacy result contract')
    _,doc=output
    # Verify all returned resource references stay within the scoped inventory.
    allowed={r['id'].lower().rstrip('/') for r in resources}
    def inspect(value):
     if isinstance(value,dict):
      for k,v in value.items():
       if k in ('resource_id','id') and isinstance(v,str) and v.lower().startswith('/subscriptions/') and v.lower().rstrip('/') not in allowed:raise PermissionError('Cross-tenant output')
       inspect(v)
     elif isinstance(value,list):
      for item in value:inspect(item)
    inspect(doc)
    for field in ('savings_total','potential_savings_total'):
     if doc.get(field) is not None:raise ValueError('Unsupported savings')
    if doc.get('confirmed_recommendations'):raise ValueError('Unsupported recommendations')
    count = doc.get('candidate_count')
    if count is None:
     count = doc.get('opportunity_candidates')
    if isinstance(count, list):
     count = len(count)
    if count is None and isinstance(doc.get('candidates'), list):
     count = len(doc['candidates'])
    if count is not None and (not isinstance(count, int) or isinstance(count, bool) or count < 0):
     raise ValueError('Invalid candidate count contract')
    rec.update(status='EXECUTED',reason=None,candidate_count=count)
    rec['output_release']=doc.get('release')
    # No raw customer evidence copied outside the run directory.
    atomic(p.parent/('engine_'+name+'.json'),doc)
   except Exception as exc:rec['reason']=type(exc).__name__+':'+str(exc)[:180]
   results.append(rec)
 report={'release':'CloudOpt Existing Optimization Engine Migration RC1','run_id':m['run_id'],'tenant_id':m['tenant_key'],'subscription_id':m['subscription_key'],'resource_count':len(resources),'engines':results,'executed_count':sum(r['status']=='EXECUTED' for r in results),'financial_status':'NOT_VERIFIED','savings_total':None,'assessment_modified':False,'state':'PARTIAL' if any(r['status']!='EXECUTED' for r in results) else 'EXECUTED'}
 atomic(p.parent/'optimization_migration_result.json',report);return report
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--root',required=True);ap.add_argument('--manifest',required=True);a=ap.parse_args()
 try:
  r=execute(a.root,a.manifest)
  print('CLOUDOPT BUILD 8.3.8 MIGRATION GATE PASS');print('RESOURCES:',r['resource_count']);print('ENGINES EXECUTED:',r['executed_count'],'OF',len(r['engines']))
  for e in r['engines']:print(e['engine'],e['status'],e['reason'] or '')
  print('FINANCIAL SAVINGS: BLOCKED');print('FROZEN ASSESSMENT: UNCHANGED')
 except Exception as exc:print('MIGRATION BLOCKED:',type(exc).__name__,str(exc),file=sys.stderr);sys.exit(1)
