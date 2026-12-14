"""Protected environment listing router; explicit bearer and exact grants."""
import os
from fastapi import APIRouter,Header,HTTPException
from .authz import AuthenticationError,AuthorizationError,ConfigurationError
from .environment_discovery import authorized_environments
router=APIRouter(tags=['CloudOpt authorized environments'])
@router.get('/api/v1/scoped/environments')
def list_environments(authorization:str|None=Header(default=None)):
    try:
        return authorized_environments(authorization,
            os.getenv('CLOUDOPT_IDENTITY_TENANT',''),os.getenv('CLOUDOPT_API_AUDIENCE',''),
            os.getenv('CLOUDOPT_AUTHZ_GRANTS',''),os.getenv('CLOUDOPT_ROOT',''))
    except AuthenticationError:raise HTTPException(401,'Missing or invalid access token')
    except AuthorizationError:raise HTTPException(403,'Not authorized')
    except ConfigurationError:raise HTTPException(503,'Authorization configuration incomplete')
