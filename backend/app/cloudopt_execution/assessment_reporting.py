"""CloudOpt 8.3.12: run-scoped product reporting handoff, fail closed.
Does not execute or modify the frozen Azure Assessment, or integrate GUI routes.
"""
import argparse,datetime as dt,hashlib,html,json,os,pathlib,sys
from decimal import Decimal

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def atomic(path,obj):
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,indent=2),encoding='utf-8');os.replace(tmp,path)
def scoped(root,manifest):
 root=pathlib.Path(root).resolve();base=(root/'backend/data/cloudopt_customers').resolve();raw=pathlib.Path(manifest)
 if raw.is_symlink() or any(x.is_symlink() for x in raw.parents if x!=base):raise ValueError('Linked manifest')
 p=raw.resolve()
 if p.name!='manifest.json' or not p.is_relative_to(base):raise ValueError('Unscoped manifest')
 m=read(p);required=['customer_key','provider','tenant_key','subscription_key','run_id']
 if m.get('schema')!='cloudopt.execution.v1' or any(not isinstance(m.get(k),str) for k in required):raise ValueError('Invalid manifest')
 expected=base/m['customer_key']/m['provider']/m['tenant_key']/m['subscription_key']/m['run_id']/'manifest.json'
 if p!=expected.resolve():raise PermissionError('Run identity/path mismatch')
 return p,m

def source(path,m):
 if path.is_symlink() or not path.resolve().is_relative_to(path.parent.resolve()):raise PermissionError('Linked reporting source')
 if not path.is_file():return None
 x=read(path)
 for key,expected in [('run_id',m['run_id']),('tenant_id',m['tenant_key']),('subscription_id',m['subscription_key'])]:
  if x.get(key)!=expected:raise PermissionError('Cross-run evidence in '+path.name)
 return x

def build(root,manifest):
 p,m=scoped(root,manifest);run=p.parent
 inventory=source(run/'scoped_engine_result.json',m)
 if inventory is None:raise FileNotFoundError('Build 8.3.5 inventory missing')
 resources=inventory.get('resources')
 if not isinstance(resources,list) or len(resources)!=inventory.get('resource_count'):raise ValueError('Inventory count mismatch')
 prefix='/subscriptions/'+m['subscription_key'].lower()+'/'
 if any(not str(r.get('id','')).lower().startswith(prefix) for r in resources):raise PermissionError('Cross-subscription resource')
 chain=source(run/'legacy_chain_result.json',m)
 optimization=source(run/'optimization_migration_result.json',m)
 commercial=source(run/'commercial_migration_result.json',m)
 financial=source(run/'financial_analytics.json',m)
 report={
  'schema':'cloudopt.product.reporting.v1','run_id':m['run_id'],'customer_key':m['customer_key'],
  'provider':m['provider'],'tenant_id':m['tenant_key'],'subscription_id':m['subscription_key'],
  'generated_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'resource_count':len(resources),
  'assessment':{'status':'NOT_EXECUTED','reason':'Frozen Azure Assessment requires a verified scoped read-only adapter','findings':None},
  'optimization':{'status':'EXECUTION_RECORDED' if optimization else 'NOT_AVAILABLE',
   'engines_executed':optimization.get('executed_count') if optimization else None,
   'engines_total':len(optimization.get('engines',[])) if optimization else None,
   'confirmed_recommendations':None},
  'discovery':{'status':'EXECUTION_RECORDED' if chain else 'NOT_AVAILABLE',
   'candidate_count':chain.get('discovery_candidates') if chain else None,
   'evaluated_count':chain.get('rules_evaluated') if chain else None},
  'commercial_governance':{'status':'EXECUTION_RECORDED' if commercial else 'NOT_AVAILABLE',
   'engines_executed':commercial.get('executed_count') if commercial else None},
  'financial':{'status':'HISTORICAL_TRENDS_AVAILABLE_UNRECONCILED' if financial else 'NOT_AVAILABLE',
   'currency':financial.get('currency') if financial else None,
   'historical_months':financial.get('month_count') if financial else None,
   'historical_total':financial.get('historical_total') if financial else None,
   'billing_reconciled':False,'forecast':None,'savings':None},
  'customer_report_readiness':'PARTIAL_BACKEND_HANDOFF_ONLY',
  'gui_connected':False,'reporting_service_connected':False,
  'authorization_enforced_by_service':False,
  'source_sha256':{
   name:hashlib.sha256((run/name).read_bytes()).hexdigest()
   for name in ['scoped_engine_result.json','legacy_chain_result.json','optimization_migration_result.json','commercial_migration_result.json','financial_analytics.json']
   if source(run/name,m) is not None
  },
  'limitations':['Frozen Azure Assessment not executed or imported','No production GUI or API route changes','No verified resource-level savings','Filesystem separation alone is not customer authorization']}
 atomic(run/'product_reporting_handoff.json',report)
 # Human-readable preview remains in the authorized run, not a customer-ready certified report.
 esc=lambda x:html.escape(str(x))
 sections=[('Resources',len(resources)),('Original discovery candidates',report['discovery']['candidate_count']),
           ('Optimization engines executed',report['optimization']['engines_executed']),
           ('Commercial/governance engines executed',report['commercial_governance']['engines_executed']),
           ('Historical months',report['financial']['historical_months']),('Historical cost',
             (str(report['financial']['historical_total'])+' '+str(report['financial']['currency'])) if financial else 'Unavailable')]
 rows=''.join('<tr><th>'+esc(k)+'</th><td>'+esc(v if v is not None else 'Not available')+'</td></tr>' for k,v in sections)
 page='<!doctype html><html lang="en"><meta charset="utf-8"><title>CloudOpt scoped integration preview</title><style>body{font-family:system-ui;max-width:850px;margin:3rem auto;padding:1rem;color:#17324d}table{border-collapse:collapse;width:100%}th,td{padding:.75rem;border-bottom:1px solid #ccd;text-align:left}header{background:#eaf3ff;padding:1.5rem;border-radius:12px}.warn{background:#fff3d6;padding:1rem;margin-top:1rem}</style><header><h1>CloudOpt integration preview</h1><p>Customer: '+esc(m['customer_key'])+' | Subscription: '+esc(m['subscription_key'])+'</p></header><table>'+rows+'</table><div class="warn"><strong>Not a certified assessment.</strong> Frozen Azure Assessment not executed. Billing reconciliation, savings and production authorization not verified. No GUI integration has been performed.</div></html>'
 tmp=run/'product_reporting_preview.tmp';tmp.write_text(page,encoding='utf-8');os.replace(tmp,run/'product_reporting_preview.html')
 return report
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',required=True);a.add_argument('--manifest',required=True);x=a.parse_args()
 try:
  r=build(x.root,x.manifest)
  print('CLOUDOPT BUILD 8.3.12 REPORTING HANDOFF PASS');print('RESOURCES:',r['resource_count']);print('FINANCIAL:',r['financial']['status']);print('ASSESSMENT: FROZEN / NOT EXECUTED');print('GUI: NOT CONNECTED');print('SAVINGS: NOT CALCULATED')
 except Exception as e:print('REPORTING HANDOFF BLOCKED:',type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
