"""CloudOpt 8.3.6: scoped product-wide read-only evidence integration.
Consumes existing 8.3.5 run output, evaluates service-specific rule contracts,
and produces run-scoped evidence, financial and reporting handoff artifacts.
Does not execute frozen Azure Assessment or claim savings.
"""
import argparse,datetime as dt,hashlib,json,os,pathlib,sys

DOMAIN_TYPES={
 'compute':{'microsoft.compute/virtualmachines','microsoft.compute/virtualmachinescalesets'},
 'storage':{'microsoft.compute/disks','microsoft.compute/snapshots','microsoft.storage/storageaccounts'},
 'database':{'microsoft.sql/servers/databases','microsoft.sql/managedinstances','microsoft.dbforpostgresql/flexibleservers','microsoft.dbformysql/flexibleservers'},
 'application':{'microsoft.web/serverfarms','microsoft.web/sites','microsoft.app/containerapps','microsoft.containerservice/managedclusters'},
 'network':{'microsoft.network/publicipaddresses','microsoft.network/loadbalancers','microsoft.network/natgateways'}}

def atomic(path,obj):
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,indent=2),encoding='utf-8');os.replace(tmp,path)
def integrate(root,manifest):
 root=pathlib.Path(root).resolve();base=(root/'backend/data/cloudopt_customers').resolve();p=pathlib.Path(manifest).resolve()
 if p.name!='manifest.json' or not p.is_relative_to(base):raise ValueError('Unscoped manifest')
 m=json.loads(p.read_text(encoding='utf-8-sig'))
 expected=base/m['customer_key']/m['provider']/m['tenant_key']/m['subscription_key']/m['run_id']/'manifest.json'
 if p!=expected.resolve() or m.get('schema')!='cloudopt.execution.v1':raise ValueError('Manifest identity mismatch')
 run=p.parent;source=run/'scoped_engine_result.json'
 if not source.exists():raise FileNotFoundError('Run Build 8.3.5 first')
 raw=source.read_bytes();data=json.loads(raw)
 if data.get('run_id')!=m['run_id'] or data.get('tenant_id')!=m['tenant_key'] or data.get('subscription_id')!=m['subscription_key']:raise PermissionError('Cross-run input rejected')
 resources=data.get('resources');candidates=data.get('candidates')
 if not isinstance(resources,list) or not isinstance(candidates,list):raise ValueError('Malformed engine output')
 if len(resources)!=data.get('resource_count') or len(candidates)!=data.get('candidate_count'):raise ValueError('Source count mismatch')
 ids=set()
 for r in resources:
  rid=r.get('id','')
  if not rid.lower().startswith('/subscriptions/'+m['subscription_key'].lower()+'/'):raise PermissionError('Cross-subscription evidence')
  ids.add(rid.lower().rstrip('/'))
 for c in candidates:
  if c.get('resource_id','').lower().rstrip('/') not in ids:raise PermissionError('Orphan or cross-tenant candidate')
 domains={name:[] for name in DOMAIN_TYPES};domains['other']=[]
 for r in resources:
  kind=str(r.get('type') or '').lower()
  dest=next((d for d,types in DOMAIN_TYPES.items() if kind in types),'other')
  domains[dest].append(r['id'])
 reviews=[]
 for c in candidates:
  reviews.append({'resource_id':c['resource_id'],'opportunity_class':c['opportunity_class'],
   'required_evidence':c.get('required_evidence',[]),'readiness':'ADDITIONAL_EVIDENCE_REQUIRED',
   'validated_finding':False,'recommended_action':None,'savings':None})
 common={'schema':'cloudopt.product.integration.v1','run_id':m['run_id'],'customer_key':m['customer_key'],
 'provider':m['provider'],'tenant_id':m['tenant_key'],'subscription_id':m['subscription_key'],
 'source_sha256':hashlib.sha256(raw).hexdigest(),'generated_utc':dt.datetime.now(dt.timezone.utc).isoformat()}
 result={**common,'resource_count':len(resources),'domain_counts':{k:len(v) for k,v in domains.items()},
 'candidate_count':len(reviews),'reviews':reviews,'confirmed_recommendations':[],
 'assessment_status':'FROZEN_NOT_EXECUTED','financial_status':'NOT_COLLECTED','savings_total':None,
 'integration_status':'SCOPED_HANDOFF_READY','limitations':['Only Build 8.3.5 inventory and existing Build 4.4 candidates integrated','Other legacy engines not invoked','No customer authorization service or concurrent-run isolation certified']}
 atomic(run/'product_integration.json',result)
 atomic(run/'reporting_handoff.json',{**common,'resource_count':len(resources),'candidate_count':len(reviews),
  'financial_status':'NOT_VERIFIED','report_ready':False,'assessment_evidence':'NOT_EXECUTED','savings_total':None})
 return result
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--manifest',required=True);a=p.parse_args()
 try:
  r=integrate(a.root,a.manifest)
  print('CLOUDOPT BUILD 8.3.6 SCOPED INTEGRATION PASS');print('RESOURCES:',r['resource_count']);print('CANDIDATES:',r['candidate_count']);print('ASSESSMENT: FROZEN');print('SAVINGS: NOT CALCULATED')
 except Exception as e:
  print('CLOUDOPT BUILD 8.3.6 BLOCKED:',type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
