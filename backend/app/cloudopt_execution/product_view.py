"""CloudOpt 8.3.14 scoped product view, read-only, no global evidence fallback."""
import json,os,pathlib,re
from fastapi import APIRouter,Header,HTTPException
from .authz import validate_bearer,authorize_run_access,AuthenticationError,AuthorizationError,ConfigurationError
router=APIRouter(tags=['CloudOpt authorized product'])
SAFE=re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$')

def product_view(principal,grants_path,root,customer,provider,tenant,subscription,run_id):
    parts=(customer,provider,tenant,subscription,run_id)
    if not all(SAFE.fullmatch(x) for x in parts):raise ValueError('Invalid scope')
    if not root or not pathlib.Path(root).is_dir():raise ConfigurationError('CloudOpt root unavailable')
    authorize_run_access(principal,grants_path,root,*parts)
    base=(pathlib.Path(root).resolve()/'backend/data/cloudopt_customers').resolve()
    directory=base.joinpath(*parts)
    if any(p.is_symlink() for p in [directory,*directory.parents] if p!=base):raise PermissionError('Linked path')
    directory=directory.resolve()
    if not directory.is_relative_to(base):raise PermissionError('Workspace escaped customer root')
    manifest=directory/'manifest.json'
    if not manifest.is_file() or manifest.is_symlink() or not manifest.resolve().is_relative_to(base):raise FileNotFoundError('Manifest unavailable')
    m=json.loads(manifest.read_text(encoding='utf-8-sig'))
    if tuple(m.get(k) for k in ('customer_key','provider','tenant_key','subscription_key','run_id'))!=parts:raise PermissionError('Manifest mismatch')
    def load(name,engine=False):
        path=directory/name
        if any(parent.is_symlink() for parent in (path,*path.parents) if parent!=directory):raise PermissionError('Linked evidence path')
        if not path.is_file():return None
        if not path.resolve().is_relative_to(directory):raise PermissionError('Evidence escaped run workspace')
        doc=json.loads(path.read_text(encoding='utf-8-sig'))
        if not engine and any(doc.get(k)!=v for k,v in [('run_id',run_id),('tenant_id',tenant),('subscription_id',subscription)]):raise PermissionError('Cross-run evidence')
        return doc
    execution=load('azure_live_result.json')
    inventory=load('scoped_engine_result.json')
    optimization=load('optimization_migration_result.json')
    commercial=load('commercial_migration_result.json')
    financial=load('financial_analytics.json')
    reporting=load('product_reporting_handoff.json')
    live_manifest=load('azure_live_manifest.json',engine=True)
    canonical=load('engine-data/azure_canonical_evidence/latest.json',engine=True)
    resolution=load('engine-data/azure_product_resolution/latest.json',engine=True)
    integrity=load('engine-data/cloudopt_integrity_gate/latest.json',engine=True)
    intelligence=load('engine-data/cloudopt_customer_intelligence/latest.json',engine=True)
    source_run_id=(execution or {}).get('source_run_id')
    if execution:
        if execution.get('run_id')!=run_id:raise PermissionError('Execution result mismatch')
        if live_manifest and (
            live_manifest.get('run_id')!=run_id
            or str((live_manifest.get('scope') or {}).get('tenant_id','')).lower()!=tenant.lower()
            or {str(x).lower() for x in (live_manifest.get('scope') or {}).get('subscription_ids') or []}!={subscription.lower()}
        ):raise PermissionError('Assessment manifest scope mismatch')
        if canonical and (
            canonical.get('run_id')!=source_run_id
            or str(canonical.get('tenant_id','')).lower()!=tenant.lower()
            or {str(x.get('subscription_id','')).lower() for x in canonical.get('subscriptions') or []}!={subscription.lower()}
        ):raise PermissionError('Canonical evidence scope mismatch')
        if resolution and resolution.get('source_run_id')!=source_run_id:raise PermissionError('Assessment evidence run mismatch')
        if integrity and integrity.get('source_run_id')!=source_run_id:raise PermissionError('Integrity evidence run mismatch')
        if intelligence and (
            intelligence.get('integrity_gate')!=(integrity or {}).get('state')
            or intelligence.get('catalogue')!=(resolution or {}).get('coverage',{}).get('catalogue')
        ):raise PermissionError('Customer intelligence lineage mismatch')
    if inventory:
        resources=inventory.get('resources')
        if not isinstance(resources,list) or len(resources)!=inventory.get('resource_count'):raise ValueError('Inventory count mismatch')
        if any(not str(r.get('id','')).lower().startswith('/subscriptions/'+subscription.lower()+'/') for r in resources):raise PermissionError('Cross-subscription resource')
    canonical_inventory=(canonical or {}).get('inventory') or {}
    collection_domains=(canonical or {}).get('domains') or []
    resolution_results=(resolution or {}).get('results') or []
    intelligence_summary=(intelligence or {}).get('summary') or {}
    optimization_engines=(optimization or {}).get('engines') or []
    executed_optimization_count=(optimization or {}).get('executed_count')
    if not isinstance(executed_optimization_count,int):
        executed_optimization_count=sum(
            1 for engine in optimization_engines
            if isinstance(engine,dict) and engine.get('status')=='EXECUTED'
        )
    optimization_candidates=[]
    from .optimization_migration import ENGINE_ORDER
    allowed_optimization_engines={'discovery','optimization_rules'}
    allowed_optimization_engines.update(ENGINE_ORDER)
    subscription_prefix='/subscriptions/'+subscription.lower()+'/'
    for engine in optimization_engines:
        name=engine.get('engine') if isinstance(engine,dict) else None
        if name not in allowed_optimization_engines or engine.get('status')!='EXECUTED':
            continue
        output=load('engine_'+name+'.json',engine=True)
        if not isinstance(output,dict):
            continue
        def verify_candidate_scope(value):
            if isinstance(value,dict):
                for key,item in value.items():
                    if key in {'resource_id','id'} and isinstance(item,str) and item.lower().startswith('/subscriptions/'):
                        if not item.lower().startswith(subscription_prefix):
                            raise PermissionError('Cross-subscription FinOps candidate')
                    verify_candidate_scope(item)
            elif isinstance(value,list):
                for item in value:
                    verify_candidate_scope(item)
        verify_candidate_scope(output)
        for field in ('candidates','opportunity_candidates'):
            candidates=output.get(field)
            if isinstance(candidates,list):
                optimization_candidates.extend(
                    {**candidate,'engine':name}
                    for candidate in candidates
                    if isinstance(candidate,dict)
                )
    return {
        'customer':customer,'provider':provider,'tenant':tenant,'subscription':subscription,'run_id':run_id,
        'state':m.get('state'),'evidence_state':m.get('evidence_state'),'financial_state':m.get('financial_state'),
        'inventory':{
            'status':'AVAILABLE' if inventory else 'MISSING',
            'resource_count':inventory.get('resource_count') if inventory else None,
            'resources':inventory.get('resources') if inventory else [],
            'resource_group_count':len(canonical_inventory.get('resource_groups') or []),
            'subscriptions':canonical.get('subscriptions') if canonical else [],
        },
        'assessment':{
            'status':(execution or {}).get('assessment_state','NOT_EXECUTED'),
            'integrity_state':(execution or {}).get('integrity_state'),
            'coverage':(resolution or {}).get('coverage'),
            'results':resolution_results,
            'catalogue':len(resolution_results),
        },
        'findings':{
            'status':'AVAILABLE' if intelligence else 'MISSING',
            'summary':intelligence_summary,
            'items':(intelligence or {}).get('items') or [],
        },
        'evidence':{
            'status':(execution or {}).get('collection_state','NOT_COLLECTED'),
            'run_id':source_run_id,
            'domains':collection_domains,
        },
        'optimization':{
            'status':optimization.get('state') if optimization else 'NOT_EXECUTED',
            'engines_executed':executed_optimization_count if optimization else None,
            'engines_total':len(optimization_engines) if optimization else None,
            'engines':optimization_engines,
            'candidates':optimization_candidates,
        },
        'commercial_governance':{
            'status':'EXECUTED' if commercial else 'NOT_EXECUTED',
            'engines_executed':commercial.get('executed_count') if commercial else None,
        },
        'financial':{
            'status':'HISTORICAL_UNRECONCILED' if financial else 'NOT_AVAILABLE',
            'months':financial.get('month_count') if financial else None,
            'currency':financial.get('currency') if financial else None,
            'historical_total':financial.get('historical_total') if financial else None,
            'monthly_trend':financial.get('monthly_trend') if financial else [],
            'savings':None,'billing_reconciled':False,
        },
        'frameworks':{'status':'NOT_AVAILABLE_IN_SCOPED_RUN'},
        'reporting':{'status':'HANDOFF_AVAILABLE' if reporting else 'NOT_AVAILABLE'},
        'execution_enabled':True,'authorization_scope':'EXACT_RUN',
    }

@router.get('/api/v1/scoped/product/{customer}/{provider}/{tenant}/{subscription}/{run_id}')
def view(customer:str,provider:str,tenant:str,subscription:str,run_id:str,authorization:str|None=Header(default=None)):
    try:
        principal=validate_bearer(authorization,os.getenv('CLOUDOPT_IDENTITY_TENANT',''),os.getenv('CLOUDOPT_API_AUDIENCE',''))
        return product_view(principal,os.getenv('CLOUDOPT_AUTHZ_GRANTS',''),os.getenv('CLOUDOPT_ROOT',''),customer,provider,tenant,subscription,run_id)
    except AuthenticationError:raise HTTPException(401,'Authentication required')
    except AuthorizationError:raise HTTPException(403,'Not authorized')
    except ConfigurationError:raise HTTPException(503,'Authorization not configured')
    except (PermissionError,FileNotFoundError):raise HTTPException(404,'Scoped evidence unavailable')
    except ValueError:raise HTTPException(422,'Invalid scoped evidence')
