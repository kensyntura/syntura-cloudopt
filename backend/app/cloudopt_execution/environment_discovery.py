"""CloudOpt 8.3.13.7: exact-grant environment discovery. No cloud queries.
Token validation is delegated to installed Build 8.3.13.2 authz.py.
"""
import json,pathlib,re
from .authz import validate_bearer, AuthenticationError, AuthorizationError, ConfigurationError, _load_grants

SEGMENT=re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$')

def authorized_environments(header,identity_tenant,audience,grants_path,root,validator=validate_bearer):
    principal=validator(header,identity_tenant,audience)
    if 'CloudOpt.Read' not in principal.permissions:
        raise AuthorizationError('Required CloudOpt.Read permission absent')
    grants=_load_grants(grants_path)
    if not root or not pathlib.Path(root).is_dir():
        raise ConfigurationError('CloudOpt root unavailable')
    base=(pathlib.Path(root).resolve()/'backend'/'data'/'cloudopt_customers').resolve()
    output=[];seen=set()
    for grant in grants['grants']:
        if not isinstance(grant,dict):continue
        if str(grant.get('identity_tenant','')).lower()!=principal.tenant_id.lower():continue
        if str(grant.get('object_id','')).lower()!=principal.object_id.lower():continue
        permissions=grant.get('permissions')
        if not isinstance(permissions,list) or 'CloudOpt.Read' not in permissions:continue
        scope_keys=('customer','provider','resource_tenant','subscription')
        if any(not isinstance(grant.get(k),str) or not SEGMENT.fullmatch(grant[k]) for k in scope_keys):continue
        scope=(grant['customer'],grant['provider'],grant['resource_tenant'],grant['subscription'])
        if grant.get('run_id') is None:
            if 'CloudOpt.Execute' not in permissions:continue
            key=(*scope,'')
            if key in seen:continue
            seen.add(key)
            output.append({'customer':scope[0],'provider':scope[1],'tenant':scope[2],'subscription':scope[3],
                           'run_id':'','display_name':f'{scope[0]} / {scope[1].upper()} / {scope[3]}',
                           'can_create_run':True,'state':'AUTHORIZED_SCOPE'})
            scope_directory=base.joinpath(*scope)
            if any(path.is_symlink() for path in (scope_directory,*scope_directory.parents) if path!=base):continue
            if not scope_directory.resolve().is_relative_to(base) or not scope_directory.is_dir():continue
            for run_directory in sorted(scope_directory.iterdir(),key=lambda item:item.name):
                run_id=run_directory.name
                if not SEGMENT.fullmatch(run_id) or run_directory.is_symlink() or not run_directory.is_dir():continue
                run_manifest=run_directory/'manifest.json'
                if run_manifest.is_symlink() or not run_manifest.is_file() or not run_manifest.resolve().is_relative_to(base):continue
                try:run=json.loads(run_manifest.read_text(encoding='utf-8-sig'))
                except (OSError,ValueError):continue
                run_owner=(run.get('authorization') or {}).get('created_by') or {}
                owner=(str(run_owner.get('identity_tenant','')).lower(),str(run_owner.get('object_id','')).lower())
                if run.get('schema')!='cloudopt.execution.v1' or tuple(run.get(k) for k in ('customer_key','provider','tenant_key','subscription_key','run_id'))!=(*scope,run_id):continue
                if owner!=(principal.tenant_id.lower(),principal.object_id.lower()):continue
                owned_key=(*scope,run_id)
                if owned_key in seen:continue
                seen.add(owned_key)
                output.append({'customer':scope[0],'provider':scope[1],'tenant':scope[2],'subscription':scope[3],
                               'run_id':run_id,'display_name':f'{scope[0]} / {scope[1].upper()} / {scope[3]} / {run_id}',
                               'can_create_run':False,'state':run.get('state','UNKNOWN')})
            continue
        if not isinstance(grant.get('run_id'),str) or not SEGMENT.fullmatch(grant['run_id']):continue
        key=(*scope,grant['run_id'])
        if key in seen:continue
        customer,provider,tenant,subscription,run_id=key
        folder=base/customer/provider/tenant/subscription/run_id
        if folder.is_symlink() or any(part.is_symlink() for part in folder.parents if part!=base):continue
        path=folder/'manifest.json'
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(base):continue
        try:manifest=json.loads(path.read_text(encoding='utf-8-sig'))
        except (OSError,ValueError):continue
        if manifest.get('schema')!='cloudopt.execution.v1':continue
        expected=(manifest.get('customer_key'),manifest.get('provider'),manifest.get('tenant_key'),manifest.get('subscription_key'),manifest.get('run_id'))
        if expected!=key:continue
        seen.add(key)
        output.append({'customer':customer,'provider':provider,'tenant':tenant,'subscription':subscription,'run_id':run_id,
                       'display_name':f'{customer} / {provider.upper()} / {subscription}',
                       'can_create_run':False,'state':manifest.get('state','UNKNOWN')})
    return sorted(output,key=lambda x:(x['customer'],x['provider'],x['subscription'],x['run_id']))
