"""CloudOpt 8.3.10: run-scoped import through existing financial recovery and validation.
No cloud calls, no invoice attestation, no financial promotion.
"""
import argparse,hashlib,importlib.util,json,os,pathlib,re,sys,tempfile,shutil
from decimal import Decimal
GUID=re.compile(r'^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$')
def atomic(p,obj):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(obj,indent=2),encoding='utf-8');os.replace(t,p)
def module(path,name):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def execute(root,manifest,source):
 root=pathlib.Path(root).resolve();base=(root/'backend/data/cloudopt_customers').resolve();p=pathlib.Path(manifest).resolve()
 if p.name!='manifest.json' or not p.is_relative_to(base) or p.is_symlink():raise ValueError('Unscoped manifest')
 m=json.loads(p.read_text(encoding='utf-8-sig'))
 expected=base/m['customer_key']/m['provider']/m['tenant_key']/m['subscription_key']/m['run_id']/'manifest.json'
 if expected.resolve()!=p or m.get('schema')!='cloudopt.execution.v1' or m.get('provider')!='azure' or not GUID.fullmatch(m['subscription_key']):raise PermissionError('Invalid scope')
 f=pathlib.Path(source).resolve()
 if not f.is_file() or f.suffix.lower()!='.csv':raise FileNotFoundError('Real Azure cost CSV required')
 # Source must not be another CloudOpt customer's run evidence.
 if f.is_relative_to(base) and not f.is_relative_to(p.parent):raise PermissionError('Cross-customer financial input')
 recovery=root/'backend/app/cloudopt_optimization/financial_recovery.py'
 validator=root/'backend/app/cloudopt_optimization/financial_evidence.py'
 if not recovery.is_file() or not validator.is_file():raise FileNotFoundError('Existing financial engines not installed')
 fingerprint=hashlib.sha256(f.read_bytes()).hexdigest()
 with tempfile.TemporaryDirectory(prefix='cloudopt-financial-run-') as scratch:
  stage=pathlib.Path(scratch);dest=stage/'backend/data/import';dest.mkdir(parents=True)
  recovery_engine=module(recovery,'existing_financial_recovery')
  imported=recovery_engine.import_export(f,dest,m['subscription_key'])
  normalized=imported.get('normalized_csv')
  validation=None
  if normalized and pathlib.Path(normalized).is_file():
   validation_engine=module(validator,'existing_financial_evidence')
   try:
    validation_output=validation_engine.run(stage,normalized)
    validation={'state':'EXECUTED','result_type':type(validation_output).__name__}
   except Exception as exc:
    validation={'state':'BLOCKED_INCOMPATIBLE_CONTRACT','error_type':type(exc).__name__}
  # Preserve source evidence in scoped run only if validly parsed. Raw input remains untouched.
  if normalized and pathlib.Path(normalized).is_file() and not any(str(i).startswith(('INVALID_ROW','UNSUPPORTED_SCHEMA')) for i in imported['issues']):
   output=p.parent/'financial_normalized.csv';tmp=output.with_suffix('.tmp');shutil.copyfile(normalized,tmp);os.replace(tmp,output)
  else:
   output=None
   stale=p.parent/'financial_normalized.csv'
   if stale.exists():stale.unlink()
 report={'release':'CloudOpt Tenant-Scoped Financial Evidence Integration RC1','run_id':m['run_id'],
 'tenant_id':m['tenant_key'],'subscription_id':m['subscription_key'],'source_sha256':fingerprint,
 'source_filename':f.name,'import_engine':'EXISTING_FINANCIAL_RECOVERY','validation_engine':'EXISTING_FINANCIAL_EVIDENCE',
 'rows':imported['rows'],'import_issues':imported['issues'],'validation':validation,
 'normalized_path':str(output) if output else None,'billing_reconciled':False,'forecast_eligible':False,
 'savings_eligible':False,'state':'IMPORTED_UNRECONCILED' if imported['rows'] else 'BLOCKED'}
 atomic(p.parent/'scoped_financial_result.json',report);return report
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',required=True);a.add_argument('--manifest',required=True);a.add_argument('--csv',required=True);args=a.parse_args()
 try:
  r=execute(args.root,args.manifest,args.csv)
  print('CLOUDOPT BUILD 8.3.10 FINANCIAL INTEGRATION PASS');print('ROWS:',r['rows']);print('STATE:',r['state']);print('BILLING RECONCILIATION AND SAVINGS: BLOCKED')
 except Exception as e:print('FINANCIAL INTEGRATION BLOCKED:',type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
