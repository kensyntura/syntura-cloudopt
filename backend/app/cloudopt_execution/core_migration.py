"""CloudOpt 8.3.7.1: run-scoped migration of installed core engines.
Existing engine source is loaded unchanged, and run(root) is invoked against a
private temporary filesystem. No writes to global backend/data.
"""
import argparse,ast,hashlib,importlib.util,inspect,json,os,pathlib,shutil,sys,tempfile,datetime as dt

TARGETS=('discovery','optimization_rules','financial_foundation')

def write_json(path,obj):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(obj,indent=2),encoding='utf-8');os.replace(temp,path)
def context(root,manifest):
    root=pathlib.Path(root).resolve();base=(root/'backend/data/cloudopt_customers').resolve();p=pathlib.Path(manifest).resolve()
    if not p.is_relative_to(base) or p.name!='manifest.json':raise ValueError('Unscoped manifest')
    m=json.loads(p.read_text(encoding='utf-8-sig'))
    if m.get('schema')!='cloudopt.execution.v1' or m.get('provider')!='azure':raise ValueError('Invalid manifest')
    expected=base/m['customer_key']/m['provider']/m['tenant_key']/m['subscription_key']/m['run_id']/'manifest.json'
    if p!=expected.resolve():raise PermissionError('Manifest identity/path mismatch')
    return root,p,m

def migrate(root,manifest):
    root,p,m=context(root,manifest);run=p.parent
    src=run/'scoped_engine_result.json'
    if not src.is_file():raise FileNotFoundError('Build 8.3.5 scoped evidence missing')
    raw=json.loads(src.read_text(encoding='utf-8-sig'))
    if (raw.get('run_id'),raw.get('tenant_id'),raw.get('subscription_id'))!=(m['run_id'],m['tenant_key'],m['subscription_key']):raise PermissionError('Cross-run evidence')
    resources=raw.get('resources')
    if not isinstance(resources,list) or len(resources)!=raw.get('resource_count'):raise ValueError('Invalid dynamic inventory')
    for r in resources:
        if not str(r.get('id','')).lower().startswith('/subscriptions/'+m['subscription_key'].lower()+'/'):raise PermissionError('Cross-subscription resource')
    base=root/'backend/app/cloudopt_optimization'
    audit=[];executed=[]
    # Build a disposable root for legacy engines that expect root/backend/data.
    with tempfile.TemporaryDirectory(prefix='cloudopt-scoped-core-') as scratch:
        stage=pathlib.Path(scratch);data=stage/'backend/data';data.mkdir(parents=True)
        canonical={'inventory':{'resources':[{'id':r['id'],'type':r.get('type'),'name':r.get('name'),'location':r.get('location')} for r in resources]}}
        cp=data/'azure_canonical_evidence/latest.json';cp.parent.mkdir(parents=True);write_json(cp,canonical)
        # Financial data is deliberately not staged: no verified scoped billing.
        for name in TARGETS:
            file=base/(name+'.py')
            if not file.exists():raise FileNotFoundError(file)
            text=file.read_text(encoding='utf-8-sig');tree=ast.parse(text)
            # Reject dangerous source constructs before executing existing code.
            calls={node.func.id for node in ast.walk(tree) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name)}
            imports={alias.name.split('.')[0] for node in ast.walk(tree) if isinstance(node,(ast.Import,ast.ImportFrom)) for alias in (node.names if isinstance(node,ast.Import) else [ast.alias(name=node.module or '')])}
            dangerous=bool(calls.intersection({'eval','exec','compile','__import__'})) or bool(imports.intersection({'subprocess','socket','requests'}))
            entry=next((n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name=='run'),None)
            rec={'module':name+'.py','source_sha256':hashlib.sha256(file.read_bytes()).hexdigest(),'executed':False,'state':'BLOCKED','reason':None}
            if dangerous:rec['reason']='UNSAFE_IMPORT_OR_EXECUTION_CONSTRUCT'
            elif not entry:rec['reason']='NO_RUN_ENTRYPOINT'
            elif name=='financial_foundation':rec['reason']='SCOPED_VERIFIED_FINANCIAL_INPUT_MISSING'
            else:
                # No untrusted code executed unless it exposes the known root-only interface.
                required=[a.arg for a in entry.args.args if a.arg!='self']
                if required!=['root']:rec['reason']='INCOMPATIBLE_RUN_SIGNATURE'
                else:
                    spec=importlib.util.spec_from_file_location('cloudopt_legacy_'+name,file)
                    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
                    try:
                        result=mod.run(str(stage))
                        rec['state']='EXECUTED_IN_TEMPORARY_ROOT';rec['executed']=True
                        if isinstance(result,tuple) and len(result)==2:rec['result_type']=type(result[1]).__name__
                        executed.append(name)
                    except Exception as exc:rec['reason']='ENGINE_BLOCKED:'+type(exc).__name__
            audit.append(rec)
        # All output is generated from safe summary, not copied from legacy global paths.
    out={'schema':'cloudopt.core.migration.v1','run_id':m['run_id'],'tenant_id':m['tenant_key'],'subscription_id':m['subscription_key'],
         'resource_count':len(resources),'engines':audit,'executed_count':len(executed),
         'financial_status':'BLOCKED_UNVERIFIED','savings_total':None,'assessment_modified':False,
         'state':'PARTIAL_MIGRATION' if len(executed)!=3 else 'CORE_MIGRATION_EXECUTED',
         'generated_utc':dt.datetime.now(dt.timezone.utc).isoformat()}
    write_json(run/'core_migration_result.json',out);return out
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--manifest',required=True);a=p.parse_args()
    try:
        x=migrate(a.root,a.manifest)
        print('CLOUDOPT BUILD 8.3.7.1 MIGRATION GATE PASS')
        print('RESOURCES:',x['resource_count']);print('ENGINES EXECUTED:',x['executed_count'],'OF',len(x['engines']))
        for e in x['engines']:print(e['module'],e['state'],e['reason'] or '')
        print('FINANCIAL EVIDENCE: BLOCKED');print('FROZEN ASSESSMENT: UNCHANGED')
    except Exception as exc:print('MIGRATION BLOCKED:',type(exc).__name__,str(exc),file=sys.stderr);sys.exit(1)
