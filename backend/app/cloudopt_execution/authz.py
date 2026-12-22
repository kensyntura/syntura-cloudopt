"""CloudOpt product-wide Entra bearer validation and explicit customer grants."""
import json,os,pathlib,re
from dataclasses import dataclass

GUID=re.compile(r'^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$')
SCOPE_SEGMENT=re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$')
class AuthenticationError(Exception):pass
class AuthorizationError(Exception):pass
class ConfigurationError(Exception):pass
@dataclass(frozen=True)
class Principal:
 tenant_id:str
 object_id:str
 audience:str
 permissions:tuple

def validate_bearer(header,tenant_id,audience):
 if not tenant_id or not GUID.fullmatch(tenant_id) or not audience:raise ConfigurationError('Entra tenant and API audience must be configured')
 if not header or not header.startswith('Bearer ') or not header[7:].strip():raise AuthenticationError('Bearer access token required')
 try:
  import jwt
  from jwt import PyJWKClient
 except ImportError as exc:raise ConfigurationError('PyJWT[crypto] required; no validation fallback') from exc
 token=header[7:].strip()
 # Tenant-specific keys, never use token-provided URL, issuer, or algorithm.
 keys=f'https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys'
 issuer=f'https://login.microsoftonline.com/{tenant_id}/v2.0'
 try:
  key=PyJWKClient(keys).get_signing_key_from_jwt(token).key
  claims=jwt.decode(token,key,algorithms=['RS256'],audience=audience,issuer=issuer,
                    options={'require':['exp','iat','iss','aud','tid','oid']},leeway=60)
 except Exception as exc:
  raise AuthenticationError('Invalid access token') from exc
 if str(claims.get('tid','')).lower()!=tenant_id.lower():raise AuthenticationError('Tenant claim mismatch')
 # Access token must carry an API delegated scope or app role.
 permissions=tuple(str(claims.get('scp','')).split())+tuple(claims.get('roles') or [])
 if not permissions:raise AuthorizationError('API scope or role missing')
 return Principal(tenant_id.lower(),str(claims['oid']).lower(),audience,permissions)

def authorize(principal,grants_path,customer,provider,resource_tenant,subscription,run_id,permission='CloudOpt.Read'):
 if not isinstance(principal,Principal):raise AuthenticationError('Validated principal required')
 if permission not in principal.permissions:raise AuthorizationError('Required API permission missing')
 if any(not isinstance(part,str) or not SCOPE_SEGMENT.fullmatch(part) for part in (customer,provider,resource_tenant,subscription,run_id)):raise AuthorizationError('Invalid customer scope')
 data=_load_grants(grants_path)
 target=(customer,provider,resource_tenant.lower(),subscription.lower(),run_id)
 for grant in data['grants']:
  if not isinstance(grant,dict):continue
  if (str(grant.get('identity_tenant','')).lower(),str(grant.get('object_id','')).lower())!=(principal.tenant_id,principal.object_id):continue
  actual=(grant.get('customer'),grant.get('provider'),str(grant.get('resource_tenant','')).lower(),str(grant.get('subscription','')).lower(),grant.get('run_id'))
  permissions=grant.get('permissions')
  if actual==target and isinstance(permissions,list) and permission in permissions:return True
 raise AuthorizationError('Principal is not granted this exact customer run')

def _load_grants(grants_path):
 if not grants_path:raise ConfigurationError('Authorization grants not configured')
 path=pathlib.Path(grants_path)
 if path.is_symlink() or not path.is_file():raise ConfigurationError('Authorization grants not configured')
 try:data=json.loads(path.read_text(encoding='utf-8'))
 except (OSError,ValueError) as exc:raise ConfigurationError('Invalid grants configuration') from exc
 if not isinstance(data,dict) or data.get('schema')!='cloudopt.authz.v1' or not isinstance(data.get('grants'),list):raise ConfigurationError('Invalid grants schema')
 return data

def has_scope_grant(principal,grants_path,customer,provider,resource_tenant,subscription,permission):
 if not isinstance(principal,Principal):raise AuthenticationError('Validated principal required')
 if any(not isinstance(part,str) or not SCOPE_SEGMENT.fullmatch(part) for part in (customer,provider,resource_tenant,subscription)):raise AuthorizationError('Invalid customer scope')
 data=_load_grants(grants_path)
 expected=(customer,provider,resource_tenant.lower(),subscription.lower())
 for grant in data['grants']:
  if not isinstance(grant,dict):continue
  identity=(str(grant.get('identity_tenant','')).lower(),str(grant.get('object_id','')).lower())
  if identity!=(principal.tenant_id.lower(),principal.object_id.lower()):continue
  actual=(grant.get('customer'),grant.get('provider'),str(grant.get('resource_tenant','')).lower(),str(grant.get('subscription','')).lower())
  permissions=grant.get('permissions')
  if actual==expected and grant.get('run_id') is None and isinstance(permissions,list) and permission in permissions:return True
 return False

def authorize_run_creation(principal,grants_path,customer,provider,resource_tenant,subscription):
 if not isinstance(principal,Principal):raise AuthenticationError('Validated principal required')
 if 'CloudOpt.Execute' not in principal.permissions:raise AuthorizationError('CloudOpt.Execute API permission required')
 if not has_scope_grant(principal,grants_path,customer,provider,resource_tenant,subscription,'CloudOpt.Execute'):
  raise AuthorizationError('Principal is not granted run creation for this customer scope')
 return True

def authorize_run_access(principal,grants_path,root,customer,provider,resource_tenant,subscription,run_id,permission='CloudOpt.Read'):
 try:
  return authorize(principal,grants_path,customer,provider,resource_tenant,subscription,run_id,permission)
 except AuthorizationError as exact_run_error:
  if permission not in ('CloudOpt.Read','CloudOpt.Execute') or permission not in principal.permissions:raise
  parts=(customer,provider,resource_tenant,subscription,run_id)
  if any(not isinstance(part,str) or not SCOPE_SEGMENT.fullmatch(part) for part in parts):
   raise exact_run_error
  base=pathlib.Path(root).resolve()/'backend'/'data'/'cloudopt_customers'
  directory=base.joinpath(*parts)
  try:
   if any(path.is_symlink() for path in (base,*base.parents,directory,*directory.parents) if path!=base.parent):
    raise PermissionError
   manifest_path=directory/'manifest.json'
   if manifest_path.is_symlink() or not manifest_path.is_file() or not manifest_path.resolve().is_relative_to(base.resolve()):
    raise PermissionError
   manifest=json.loads(manifest_path.read_text(encoding='utf-8-sig'))
  except (OSError,ValueError,PermissionError):
   raise exact_run_error
  scope=(manifest.get('customer_key'),manifest.get('provider'),manifest.get('tenant_key'),manifest.get('subscription_key'),manifest.get('run_id'))
  owner=(manifest.get('authorization') or {}).get('created_by') or {}
  if manifest.get('schema')!='cloudopt.execution.v1' or scope!=parts or (str(owner.get('identity_tenant','')).lower(),str(owner.get('object_id','')).lower())!=(principal.tenant_id.lower(),principal.object_id.lower()):
   raise exact_run_error
  if not has_scope_grant(principal,grants_path,customer,provider,resource_tenant,subscription,'CloudOpt.Execute'):
   raise exact_run_error
  return True

def require_scoped_view(authorization_header,identity_tenant,audience,grants_path,root,customer,provider,resource_tenant,subscription,run_id):
 principal=validate_bearer(authorization_header,identity_tenant,audience)
 authorize_run_access(principal,grants_path,root,customer,provider,resource_tenant,subscription,run_id)
 from app.cloudopt_execution.scoped_product_api import get_product_view
 return get_product_view(root,customer,provider,resource_tenant,subscription,run_id,
                         (customer,provider,resource_tenant,subscription,run_id))
