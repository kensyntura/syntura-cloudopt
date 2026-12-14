"""CloudOpt 8.3.7: inventory actual installed engines and block unsafe migration.
Read-only source inspection; tenant-scoped audit artifact. No legacy engine execution.
"""
import argparse,ast,datetime as dt,hashlib,json,os,pathlib,re,sys

PATTERNS={
 'GLOBAL_LATEST_WRITE':re.compile(r'(?:latest\.json|latest\.csv)',re.I),
 'HARDCODED_RESOURCE_COUNT':re.compile(r'(?:(?:resource_count|vm_count|candidate_count|canonical_resources)\s*(?:==|!=|>=|<=)\s*\d+|\b(?:18|34|375|139)\b)'),
 'HARDCODED_AZURE_SCOPE':re.compile(r'\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b',re.I),
 'UNSCOPED_DATA_ROOT':re.compile(r'backend[/\\]data|azure_canonical_evidence|azure_cost_optimization_live|cloudopt_finops_',re.I),
 'EXTERNAL_PROCESS':re.compile(r'\bsubprocess\.|\bos\.system\('),
}
ENGINES=['cloudopt_optimization','cloudopt_execution','azure_cost_optimization']
def safe_scope(root,manifest):
 root=pathlib.Path(root).resolve();base=(root/'backend/data/cloudopt_customers').resolve();p=pathlib.Path(manifest).resolve()
 if not p.is_relative_to(base) or p.name!='manifest.json':raise ValueError('Manifest outside tenant workspace')
 m=json.loads(p.read_text(encoding='utf-8-sig'))
 expected=base/m['customer_key']/m['provider']/m['tenant_key']/m['subscription_key']/m['run_id']/'manifest.json'
 if expected.resolve()!=p or m.get('schema')!='cloudopt.execution.v1':raise ValueError('Manifest identity mismatch')
 return root,p,m

def audit(root,manifest):
 root,p,m=safe_scope(root,manifest);backend=root/'backend/app';records=[]
 for family in ENGINES:
  directory=backend/family
  if not directory.exists():continue
  for file in sorted(directory.rglob('*.py')):
   if '__pycache__' in file.parts:continue
   text=file.read_text(encoding='utf-8-sig',errors='replace')
   flags=[name for name,regex in PATTERNS.items() if regex.search(text)]
   try:ast.parse(text);syntax='PASS'
   except SyntaxError:syntax='FAIL';flags.append('SYNTAX_ERROR')
   records.append({'module':str(file.relative_to(backend)).replace('\\','/'),'sha256':hashlib.sha256(file.read_bytes()).hexdigest(),
                   'syntax':syntax,'migration_status':'REQUIRES_ADAPTER_REVIEW' if flags else 'REVIEW_REQUIRED',
                   'risk_flags':flags,'executed':False})
 output={'schema':'cloudopt.engine.migration.audit.v1','run_id':m['run_id'],'customer_key':m['customer_key'],
         'tenant_id':m['tenant_key'],'subscription_id':m['subscription_key'],
         'generated_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
         'engine_modules_found':len(records),'modules':records,
         'migrated_engine_count':0,'legacy_engines_executed':False,
         'assessment_engine_modified':False,'financial_savings':None,
         'status':'MIGRATION_AUDIT_COMPLETE_INTEGRATION_PENDING',
         'next_gates':['Review module source and explicit input/output contracts','Refactor unscoped IO behind run context',
                       'Execute existing engines in isolated worker with authorization','Cross-tenant rejection and regression tests']}
 dest=p.parent/'engine_migration_audit.json';tmp=dest.with_suffix('.tmp');tmp.write_text(json.dumps(output,indent=2),encoding='utf-8');os.replace(tmp,dest)
 return output,dest
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--root',required=True);parser.add_argument('--manifest',required=True);args=parser.parse_args()
 try:
  data,path=audit(args.root,args.manifest)
  print('CLOUDOPT BUILD 8.3.7 MIGRATION AUDIT PASS')
  print('ENGINE MODULES INVENTORIED:',data['engine_modules_found'])
  print('MIGRATED ENGINE COUNT: 0 (NO UNSAFE LEGACY EXECUTION)')
  print('OUTPUT:',path)
 except Exception as exc:print('BLOCKED:',type(exc).__name__,str(exc),file=sys.stderr);sys.exit(1)
