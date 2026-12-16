"""Additive fail-closed verification gates for customer-owned Entra onboarding.
External adapters must be tenant-bound and independently authorized.
"""
from dataclasses import dataclass
from uuid import UUID
from typing import Callable

class VerificationError(Exception): pass

def check_uuid(value):
    try: UUID(value)
    except (ValueError, TypeError, AttributeError): raise VerificationError('Invalid identifier') from None

@dataclass(frozen=True)
class VerificationScope:
    customer_id: str
    tenant_id: str
    application_object_id: str
    application_client_id: str
    subscription_ids: tuple[str, ...]
    approval_id: str

class TenantBoundGraphAdapter:
    def __init__(self, transport: Callable): self.transport=transport
    def get(self, tenant_id, path):
        check_uuid(tenant_id)
        if not path.startswith('/') or '..' in path or '?' in path or '://' in path: raise VerificationError('Unsafe Graph path')
        data=self.transport('GET',tenant_id,'https://graph.microsoft.com/v1.0'+path)
        if not isinstance(data,dict): raise VerificationError('Invalid Graph response')
        return data

class OnboardingVerifier:
    def __init__(self,*,authorize,graph,grants,rbac,credential,registry):
        self.authorize=authorize;self.graph=graph;self.grants=grants;self.rbac=rbac;self.credential=credential;self.registry=registry
    def verify(self,scope,approved_permissions):
        for value in (scope.tenant_id,scope.application_object_id,scope.application_client_id,*scope.subscription_ids): check_uuid(value)
        if not scope.customer_id or not scope.approval_id or not scope.subscription_ids or len(set(scope.subscription_ids))!=len(scope.subscription_ids) or not approved_permissions:
            raise VerificationError('Incomplete or duplicate scope')
        for resource,permission,kind in approved_permissions:
            check_uuid(resource);check_uuid(permission)
            if kind not in ('Role','Scope'): raise VerificationError('Invalid permission type')
        self.authorize(scope,approved_permissions)
        app=self.graph.get(scope.tenant_id,'/applications/'+scope.application_object_id)
        if app.get('appId')!=scope.application_client_id: raise VerificationError('Application identity mismatch')
        principals=self.graph.get(scope.tenant_id,'/servicePrincipals').get('value')
        if not isinstance(principals,list): raise VerificationError('Service principal evidence missing')
        matching=[p for p in principals if p.get('appId')==scope.application_client_id]
        if len(matching)!=1 or not matching[0].get('id'): raise VerificationError('Service principal not uniquely verified')
        sp=matching[0]['id']
        reasons=[]
        if not set(approved_permissions).issubset(set(self.grants(scope,sp))): reasons.append('CONSENT_NOT_VERIFIED')
        if not all(self.rbac(scope,sub,sp) is True for sub in scope.subscription_ids): reasons.append('AZURE_RBAC_NOT_VERIFIED')
        if self.credential(scope) is not True: reasons.append('CREDENTIAL_NOT_VERIFIED')
        result={'customer_id':scope.customer_id,'tenant_id':scope.tenant_id,'subscription_ids':list(scope.subscription_ids),'state':'BLOCKED' if reasons else 'READY','assessment_ready':not reasons,'reasons':reasons}
        self.registry(scope,result)
        return result
