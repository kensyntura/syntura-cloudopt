"""Optional protected router. Do not mount until real Entra configuration exists."""
import os
from fastapi import APIRouter,Header,HTTPException
from .authz import AuthenticationError,AuthorizationError,ConfigurationError,require_scoped_view
router=APIRouter(prefix='/api/v1/scoped',tags=['CloudOpt authorized product views'])
@router.get('/{customer}/{provider}/{resource_tenant}/{subscription}/{run_id}')
def view(customer:str,provider:str,resource_tenant:str,subscription:str,run_id:str,authorization:str|None=Header(default=None)):
 try:
  return require_scoped_view(authorization,os.getenv('CLOUDOPT_IDENTITY_TENANT'),os.getenv('CLOUDOPT_API_AUDIENCE'),
   os.getenv('CLOUDOPT_AUTHZ_GRANTS',''),os.getenv('CLOUDOPT_ROOT',''),customer,provider,resource_tenant,subscription,run_id)
 except AuthenticationError:raise HTTPException(401,'Authentication required or invalid')
 except AuthorizationError:raise HTTPException(403,'Not authorized for this customer run')
 except ConfigurationError:raise HTTPException(503,'CloudOpt authorization not configured')
 except FileNotFoundError:raise HTTPException(404,'Scoped report unavailable')
