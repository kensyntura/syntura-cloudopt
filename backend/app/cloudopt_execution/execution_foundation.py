"""CloudOpt product-wide dynamic execution foundation RC1.
Creates isolated, immutable run manifests; does not invoke legacy engines or Azure APIs.
"""
import argparse,datetime as dt,json,re,uuid
from pathlib import Path

ID=re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$')
GUID=re.compile(r'^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$')
ENGINES=('assessment','finops','reporting','recommendations','remediation','analytics')

def validate(customer,provider,tenant,subscription,workloads):
    if not ID.fullmatch(customer):raise ValueError('Invalid customer key')
    if provider not in ('azure','aws','gcp','m365'):raise ValueError('Unsupported provider')
    if not tenant or not ID.fullmatch(tenant):raise ValueError('Invalid tenant key')
    if not subscription or not ID.fullmatch(subscription):raise ValueError('Invalid subscription/account key')
    if provider in ('azure','m365') and not GUID.fullmatch(tenant):raise ValueError('Azure/M365 tenant must be GUID')
    if provider=='azure' and not GUID.fullmatch(subscription):raise ValueError('Azure subscription must be GUID')
    if not workloads or any(w not in ENGINES for w in workloads):raise ValueError('Invalid workload selection')

def create(root,customer,provider,tenant,subscription,workloads,created_by=None):
    validate(customer,provider,tenant,subscription,workloads)
    root_path=Path(root).resolve()
    base=root_path/'backend'/'data'/'cloudopt_customers'
    for directory in (root_path/'backend',root_path/'backend'/'data',base):
        if directory.is_symlink():raise ValueError('Symlinked customer workspace forbidden')
        directory.mkdir(parents=True,exist_ok=True)
    run_id=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:12]
    path=base
    segments=(customer,provider,tenant,subscription,run_id)
    for index,segment in enumerate(segments):
        path=path/segment
        if path.is_symlink():raise ValueError('Symlinked customer workspace forbidden')
        path.mkdir(exist_ok=index<len(segments)-1)
        if path.is_symlink():raise ValueError('Symlinked customer workspace forbidden')
    if path.resolve()!=path or not path.resolve().is_relative_to(base.resolve()):raise ValueError('Workspace escaped root')
    manifest={'schema':'cloudopt.execution.v1','run_id':run_id,'customer_key':customer,'provider':provider,'tenant_key':tenant,'subscription_key':subscription,'created_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'requested_engines':list(dict.fromkeys(workloads)),'resource_count':None,'state':'CREATED_NOT_EXECUTED','evidence_state':'NOT_COLLECTED','financial_state':'NOT_VERIFIED','assessment_mutated':False,'execution_contract':{'inputs':'provider adapter output, scoped to this run','outputs':'only within this workspace','validation':'dynamic per run; no fixed counts','legacy_engine_execution':'NOT_ENABLED_IN_RC1'}}
    if created_by is not None:
        identity_tenant=getattr(created_by,'tenant_id',None)
        object_id=getattr(created_by,'object_id',None)
        if not isinstance(identity_tenant,str) or not isinstance(object_id,str) or not identity_tenant or not object_id:
            raise ValueError('Validated principal identity required')
        manifest['authorization']={'created_by':{'identity_tenant':identity_tenant.lower(),'object_id':object_id.lower()}}
    file=path/'manifest.json'
    with file.open('x',encoding='utf-8') as f:json.dump(manifest,f,indent=2)
    return file,manifest

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--customer',required=True);p.add_argument('--provider',required=True);p.add_argument('--tenant',required=True);p.add_argument('--subscription',required=True);p.add_argument('--engines',nargs='+',default=['assessment','finops']);a=p.parse_args()
    file,m=create(a.root,a.customer,a.provider,a.tenant,a.subscription,a.engines)
    print('CLOUDOPT PRODUCT-WIDE EXECUTION FOUNDATION RC1 PASS');print('RUN ID:',m['run_id']);print('STATE:',m['state']);print('MANIFEST:',file)
