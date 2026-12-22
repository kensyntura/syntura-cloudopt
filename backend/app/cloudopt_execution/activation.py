"""CloudOpt 8.3.14: fail-closed ASGI authorization gate for CloudOpt API.
No activation without explicit environment configuration and exact grants.
"""
import os
from .authz import (
    SCOPE_SEGMENT,
    validate_bearer,
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
)


def _scoped_route(method,path):
    parts=path.strip('/').split('/')
    if parts==['api','v1','scoped','onboarding','register']:
        return method=='POST'
    if parts==['api','v1','scoped','onboarding','plan']:
        return method=='POST'
    if len(parts)==8 and parts[:4]==['api','v1','scoped','onboarding'] and parts[7]=='status':
        return method=='GET' and all(SCOPE_SEGMENT.fullmatch(x) for x in parts[4:7])
    if method=='GET' and parts==['api','v1','scoped','environments']:return True
    if method=='POST' and parts==['api','v1','scoped','assessment-plan']:return True
    if method=='POST' and parts==['api','v1','scoped','runs']:return True
    if len(parts)==10 and parts[:4]==['api','v1','scoped','runs'] and parts[9]=='execute':
        return method=='POST' and all(SCOPE_SEGMENT.fullmatch(value) for value in parts[4:9])
    if len(parts)==10 and parts[:4]==['api','v1','scoped','runs'] and parts[9]=='financial-evidence':
        return method=='POST' and all(SCOPE_SEGMENT.fullmatch(value) for value in parts[4:9])
    if len(parts)==11 and parts[:4]==['api','v1','scoped','runs'] and parts[9:]==['reports','preview']:
        return method in {'GET','POST'} and all(SCOPE_SEGMENT.fullmatch(value) for value in parts[4:9])
    if len(parts)==12 and parts[:4]==['api','v1','scoped','runs'] and parts[9:11]==['reports','download']:
        return method=='GET' and all(SCOPE_SEGMENT.fullmatch(value) for value in parts[4:9]) and bool(SCOPE_SEGMENT.fullmatch(parts[11]))
    if len(parts)==9 and parts[:4]==['api','v1','scoped','product']:
        return method=='GET' and all(SCOPE_SEGMENT.fullmatch(value) for value in parts[4:9])
    if parts[:4]==['api','v1','scoped','azure'] and len(parts) in (8,9):
        if not all(SCOPE_SEGMENT.fullmatch(value) for value in parts[4:7]):return False
        suffix=parts[7:]
        return (method=='GET' and suffix==['connection']) or (method=='GET' and suffix==['connection','authorize']) or (method=='POST' and suffix==['connection','disconnect'])
    return False

class CloudOptAuthorizationGate:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':
            return await self.app(scope,receive,send)
        path=scope.get('path','')
        if path in ('/health','/openapi.json','/docs','/redoc'):
            return await self.app(scope,receive,send)
        if not path.startswith('/api/'):
            return await self.app(scope,receive,send)
        if scope.get('method')=='OPTIONS':
            return await self.app(scope,receive,send)
        if path=='/api/connections/azure/callback' and scope.get('method')=='GET':
            return await self.app(scope,receive,send)
        if not _scoped_route(scope.get('method',''),path):
            return await self._reject(send,403,b'Legacy endpoint not authorized')
        headers={k.lower():v for k,v in scope.get('headers',[])}
        authorization=headers.get(b'authorization',b'').decode('utf-8','replace')
        tenant=os.getenv('CLOUDOPT_IDENTITY_TENANT','')
        audience=os.getenv('CLOUDOPT_API_AUDIENCE','')
        try:
            principal=validate_bearer(authorization,tenant,audience)
            if not principal.permissions:
                raise AuthorizationError('API scope or role missing')
        except AuthenticationError:
            return await self._reject(send,401,b'Authentication required')
        except AuthorizationError:
            return await self._reject(send,403,b'Forbidden')
        except ConfigurationError:
            return await self._reject(send,503,b'Authentication not configured')
        return await self.app(scope,receive,send)
    @staticmethod
    async def _reject(send,status,body):
        await send({'type':'http.response.start','status':status,'headers':[(b'content-type',b'text/plain; charset=utf-8'),(b'cache-control',b'no-store')]})
        await send({'type':'http.response.body','body':body})
