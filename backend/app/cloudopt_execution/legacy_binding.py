"""CloudOpt 8.3.7.2: safe legacy input binding and compatibility probe.
Never executes unverified legacy modules. Never writes global evidence.
"""
import argparse,ast,hashlib,json,os,pathlib,re,sys,tempfile

MODULES=('discovery','optimization_rules','financial_foundation')
def atomic(p,obj):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(obj,indent=2),encoding='utf-8');os.replace(t,p)
def run(root,manifest):
 root=pathlib.Path(root).resolve();base=(root/'backend/data/cloudopt_customers').resolve();p=pathlib.Path(manifest).resolve()
 if not p.is_relative_to(base) or p.name!='manifest.json':raise ValueError('Unscoped manifest')
 m=json.loads(p.read_text(encoding='utf-8-sig'))
 expected=base/m['customer_key']/m['provider']/m['tenant_key']/m['subscription_key']/m['run_id']/'manifest.json'
 if expected.resolve()!=p or m.get('schema')!='cloudopt.execution.v1':raise PermissionError('Manifest mismatch')
 run_dir=p.parent;source=run_dir/'scoped_engine_result.json'
 data=json.loads(source.read_text(encoding='utf-8-sig'))
 if (data.get('run_id'),data.get('tenant_id'),data.get('subscription_id'))!=(m['run_id'],m['tenant_key'],m['subscription_key']):raise PermissionError('Cross-run input')
 resources=data.get('resources',[])
 if not isinstance(resources,list) or len(resources)!=data.get('resource_count'):raise ValueError('Inventory count mismatch')
 for r in resources:
  if not str(r.get('id','')).lower().startswith('/subscriptions/'+m['subscription_key'].lower()+'/'):raise PermissionError('Cross-subscription evidence')
 canonical={'inventory':{'resources':resources}}
 foundation={'release':'CloudOpt Azure Cost Optimization Foundation RC1.4','resources':[{'resource_id':r['id'],'resource_type':r.get('type'),'location':r.get('location'),'current_sku':None} for r in resources]}
 checks=[]
 for name in MODULES:
  file=root/'backend/app/cloudopt_optimization'/(name+'.py')
  if not file.exists():checks.append({'module':name,'state':'BLOCKED','reason':'MODULE_MISSING'});continue
  text=file.read_text(encoding='utf-8-sig');tree=ast.parse(text)
  # Inspect all string literals to identify exact evidence file dependencies.
  strings=[n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str)]
  evidence=sorted(set(s for s in strings if ('latest.json' in s or 'azure_cost_optimization_' in s or 'cloudopt_optimization_discovery' in s)))
  checks.append({'module':name,'state':'CONTRACT_INSPECTED_NOT_EXECUTED','source_sha256':hashlib.sha256(file.read_bytes()).hexdigest(),'evidence_literals':evidence[:40], 'requires_financial_evidence':name=='financial_foundation'})
 with tempfile.TemporaryDirectory(prefix='cloudopt-legacy-bind-') as tmp:
  stage=pathlib.Path(tmp)/'backend/data';(stage/'azure_canonical_evidence').mkdir(parents=True)
  (stage/'azure_cost_optimization_foundation').mkdir(parents=True)
  atomic(stage/'azure_canonical_evidence/latest.json',canonical)
  atomic(stage/'azure_cost_optimization_foundation/latest.json',foundation)
  # Check staging contracts without claiming these files are sufficient to run engines.
  assert len(json.loads((stage/'azure_cost_optimization_foundation/latest.json').read_text())['resources'])==len(resources)
 report={'release':'CloudOpt 8.3.7.2 Legacy Input Binding RC1','run_id':m['run_id'],'tenant_id':m['tenant_key'],'subscription_id':m['subscription_key'],'resources':len(resources),'modules':checks,'legacy_engines_executed':0,'financial_status':'BLOCKED_UNVERIFIED','assessment_modified':False,'savings_total':None,'state':'INPUT_CONTRACTS_STAGED_COMPATIBILITY_PENDING','limitations':['Actual legacy output contracts must be inspected before running original engines','No production-grade filesystem sandbox or authorization service','No fabricated discovery output or financial data']}
 atomic(run_dir/'legacy_binding_result.json',report);return report
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--manifest',required=True);a=p.parse_args()
 try:
  r=run(a.root,a.manifest)
  print('CLOUDOPT BUILD 8.3.7.2 INPUT BINDING PASS');print('RESOURCES:',r['resources']);print('ENGINES EXECUTED:',r['legacy_engines_executed']);print('STATUS:',r['state'])
 except Exception as e:print('BLOCKED:',type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
