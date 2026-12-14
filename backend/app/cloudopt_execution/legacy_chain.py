"""Execute unchanged CloudOpt 4.3 discovery and 4.4 rules against a scoped run.
Trusted installed modules only. Disposable data root; financial evidence remains blocked.
"""
import argparse,hashlib,importlib.util,json,os,pathlib,sys,tempfile

def atomic(path,obj):
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,indent=2),encoding='utf-8');os.replace(tmp,path)
def load(path,name):
 spec=importlib.util.spec_from_file_location(name,path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

def execute(root,manifest):
 root=pathlib.Path(root).resolve();base=(root/'backend/data/cloudopt_customers').resolve();p=pathlib.Path(manifest).resolve()
 if p.name!='manifest.json' or not p.is_relative_to(base):raise ValueError('Manifest not scoped')
 m=json.loads(p.read_text(encoding='utf-8-sig'))
 expected=base/m['customer_key']/m['provider']/m['tenant_key']/m['subscription_key']/m['run_id']/'manifest.json'
 if p!=expected.resolve() or m.get('schema')!='cloudopt.execution.v1' or m.get('provider')!='azure':raise PermissionError('Invalid run identity')
 source=p.parent/'scoped_engine_result.json';data=json.loads(source.read_text(encoding='utf-8-sig'))
 if (data.get('run_id'),data.get('tenant_id'),data.get('subscription_id'))!=(m['run_id'],m['tenant_key'],m['subscription_key']):raise PermissionError('Cross-run input')
 resources=data.get('resources',[])
 if not isinstance(resources,list) or len(resources)!=data.get('resource_count'):raise ValueError('Invalid inventory')
 for r in resources:
  if not r['id'].lower().startswith('/subscriptions/'+m['subscription_key'].lower()+'/'):raise PermissionError('Cross-subscription evidence')
 originals=[root/'backend/app/cloudopt_optimization'/f for f in ('discovery.py','optimization_rules.py')]
 if any(not f.is_file() for f in originals):raise FileNotFoundError('Original 4.3/4.4 engine missing')
 hashes={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in originals}
 with tempfile.TemporaryDirectory(prefix='cloudopt-original-engines-') as tmp:
  stage=pathlib.Path(tmp);folder=stage/'backend/data/azure_cost_optimization_foundation'
  canonical={'release':'CloudOpt Azure Cost Optimization Foundation RC1.4','resources':[
    {'resource_id':r['id'],'resource_type':r.get('type'),'location':r.get('location'),'current_sku':None} for r in resources]}
  atomic(folder/'latest.json',canonical)
  discovery=load(originals[0],'cloudopt_original_discovery')
  dp,dr=discovery.run(stage)
  rules=load(originals[1],'cloudopt_original_optimization_rules')
  rp,rr=rules.run(stage)
  if dr.get('resource_count')!=len(resources) or dr.get('candidate_count')!=len(dr.get('opportunity_candidates',[])):raise ValueError('Discovery count mismatch')
  if rr.get('source_candidate_count')!=dr['candidate_count'] or rr.get('evaluated_count')!=len(rr.get('evaluations',[])):raise ValueError('Rules count mismatch')
  valid={r['id'].lower() for r in resources}
  if any(c.get('resource_id','').lower() not in valid for c in dr['opportunity_candidates']):raise PermissionError('Cross-run candidate')
  if any(c.get('resource_id','').lower() not in valid for c in rr['evaluations']):raise PermissionError('Cross-run evaluation')
  if dr.get('confirmed_recommendations') or rr.get('confirmed_recommendations') or dr.get('potential_savings_total') is not None or rr.get('potential_savings_total') is not None:raise ValueError('Unsupported promotion')
  result={'schema':'cloudopt.original.engine.chain.v1','run_id':m['run_id'],'tenant_id':m['tenant_key'],'subscription_id':m['subscription_key'],
   'resource_count':len(resources),'discovery_candidates':dr['candidate_count'],'rules_evaluated':rr['evaluated_count'],
   'engines_executed':2,'source_sha256':hashes,'discovery':dr,'rules':rr,'financial_status':'BLOCKED_UNVERIFIED',
   'savings_total':None,'assessment_modified':False,'state':'ORIGINAL_DISCOVERY_AND_RULES_EXECUTED'}
 atomic(p.parent/'legacy_chain_result.json',result)
 return result
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--root',required=True);ap.add_argument('--manifest',required=True);a=ap.parse_args()
 try:
  r=execute(a.root,a.manifest)
  print('CLOUDOPT BUILD 8.3.7.3 ORIGINAL ENGINE CHAIN PASS');print('RESOURCES:',r['resource_count']);print('DISCOVERY CANDIDATES:',r['discovery_candidates']);print('RULES EVALUATED:',r['rules_evaluated']);print('ORIGINAL ENGINES EXECUTED: 2');print('FINANCIAL AND SAVINGS: BLOCKED')
 except Exception as e:print('ENGINE CHAIN BLOCKED:',type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
