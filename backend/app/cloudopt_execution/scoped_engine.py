"""CloudOpt 8.3.5 RC1: scoped Azure inventory adapter + existing FinOps rule contract.
Never runs frozen assessment or unscoped legacy collectors. No global latest.json writes.
"""
import argparse,datetime as dt,hashlib,importlib.util,json,os,pathlib,re,shutil,subprocess,sys,uuid

GUID=re.compile(r'^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$')
RULE_MAP={'microsoft.compute/virtualmachines':['RIGHTSIZE','IDLE_OR_SCHEDULE','RESERVATION_ELIGIBILITY'],
'microsoft.compute/disks':['UNATTACHED_DISK','CAPACITY'],
'microsoft.storage/storageaccounts':['ACCESS_TIER','LIFECYCLE','CAPACITY'],
'microsoft.network/publicipaddresses':['UNUSED_RESOURCE'],
'microsoft.sql/servers/databases':['SERVICE_TIER','COMPUTE_CAPACITY','STORAGE_CAPACITY'],
'microsoft.web/serverfarms':['PLAN_SIZE','WORKER_COUNT','AUTOSCALE']}

def write_atomic(path,obj):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(obj,indent=2),encoding='utf-8');os.replace(temp,path)
def safe_manifest(root,manifest_path):
    base=(pathlib.Path(root).resolve()/'backend/data/cloudopt_customers').resolve()
    path=pathlib.Path(manifest_path).resolve()
    if path.name!='manifest.json' or not path.is_relative_to(base):raise ValueError('Manifest outside CloudOpt customer workspace')
    if path.is_symlink() or any(p.is_symlink() for p in path.parents if p!=base):raise ValueError('Symlinked workspace forbidden')
    m=json.loads(path.read_text(encoding='utf-8-sig'))
    if m.get('schema')!='cloudopt.execution.v1' or m.get('provider')!='azure':raise ValueError('Unsupported manifest schema/provider')
    if m.get('state') not in ('CREATED_NOT_EXECUTED','ENGINE_EVIDENCE_COLLECTED','ENGINE_EVIDENCE_BLOCKED'):raise ValueError('Invalid run state')
    tenant=m.get('tenant_key','');sub=m.get('subscription_key','')
    if not GUID.fullmatch(tenant) or not GUID.fullmatch(sub):raise ValueError('Invalid scope identifiers')
    expected=base/m['customer_key']/m['provider']/tenant/sub/m['run_id']/'manifest.json'
    if expected.resolve()!=path:raise ValueError('Manifest path/identity mismatch')
    return path,m

def az(cli,*args):
    p=subprocess.run([cli,*args,'--output','json','--only-show-errors'],capture_output=True,text=True,timeout=120)
    if p.returncode:raise RuntimeError('Azure CLI command failed: '+(p.stderr or p.stdout)[-300:])
    return json.loads(p.stdout)

def execute(root,manifest_path,fixture=None):
    path,m=safe_manifest(root,manifest_path);run_dir=path.parent
    # No arbitrary subprocess engine execution. The adapter invokes the existing
    # Build 4.4 RULES definitions read-only, and stores results only in this run.
    rules_file=pathlib.Path(root)/'backend/app/cloudopt_optimization/optimization_rules.py'
    if not rules_file.is_file():raise FileNotFoundError('Build 4.4 rule engine not installed')
    spec=importlib.util.spec_from_file_location('cloudopt_existing_rules',rules_file)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    rules=module.RULES
    if fixture:
        payload=json.loads(pathlib.Path(fixture).read_text(encoding='utf-8-sig'))
        account=payload['account'];resources=payload['resources'];source='OFFLINE_FIXTURE'
    else:
        cli=shutil.which('az.cmd') or shutil.which('az.exe') or shutil.which('az')
        if not cli:raise RuntimeError('Azure CLI unavailable')
        account=az(cli,'account','show','--subscription',m['subscription_key'])
        # Authenticate and verify identity BEFORE collecting resources.
        if str(account.get('id','')).lower()!=m['subscription_key'].lower() or str(account.get('tenantId','')).lower()!=m['tenant_key'].lower():
            raise PermissionError('Authenticated Azure tenant/subscription does not match run manifest')
        resources=az(cli,'resource','list','--subscription',m['subscription_key'])
        source='AZURE_CLI_READ_ONLY'
    if str(account.get('id','')).lower()!=m['subscription_key'].lower() or str(account.get('tenantId','')).lower()!=m['tenant_key'].lower():
        raise PermissionError('Account identity mismatch; no evidence written')
    if not isinstance(resources,list):raise ValueError('Invalid resource list')
    evidence=[];candidates=[]
    for r in resources:
        rid=r.get('id','');typ=str(r.get('type','')).lower()
        if not rid.lower().startswith('/subscriptions/'+m['subscription_key'].lower()+'/'):
            raise PermissionError('Cross-subscription resource in collector response')
        evidence.append({'id':rid,'type':typ,'name':r.get('name'),'location':r.get('location')})
        for kind in RULE_MAP.get(typ,[]):
            rule=rules.get(kind)
            if not rule:continue
            candidates.append({'resource_id':rid,'opportunity_class':kind,'required_evidence':rule[1],
                               'readiness':'ADDITIONAL_EVIDENCE_REQUIRED','confirmed':False,'potential_savings':None})
    output={'schema':'cloudopt.scoped-engine.v1','run_id':m['run_id'],'tenant_id':m['tenant_key'],
            'subscription_id':m['subscription_key'],'source':source,'resource_count':len(evidence),
            'resources':evidence,'candidate_count':len(candidates),'candidates':candidates,
            'finops_engine':'EXISTING_BUILD_4_4_RULES','assessment_engine':'NOT_EXECUTED_FROZEN',
            'billing_evidence':'NOT_COLLECTED','savings_total':None,
            'collected_utc':dt.datetime.now(dt.timezone.utc).isoformat()}
    write_atomic(run_dir/'scoped_engine_result.json',output)
    # Preserve original manifest as created; write separate execution status.
    write_atomic(run_dir/'engine_status.json',{'run_id':m['run_id'],'state':'ENGINE_EVIDENCE_COLLECTED',
                  'resource_count':len(evidence),'candidate_count':len(candidates),'assessment_unchanged':True})
    return output

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--manifest',required=True);p.add_argument('--fixture');a=p.parse_args()
    try:
        x=execute(a.root,a.manifest,a.fixture)
        print('CLOUDOPT BUILD 8.3.5 SCOPED ENGINE PASS')
        print('RUN ID:',x['run_id']);print('RESOURCES:',x['resource_count']);print('FINOPS CANDIDATES:',x['candidate_count'])
        print('ASSESSMENT: FROZEN / NOT EXECUTED');print('SAVINGS: NOT CALCULATED')
    except Exception as e:
        print('CLOUDOPT BUILD 8.3.5 BLOCKED:',type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
