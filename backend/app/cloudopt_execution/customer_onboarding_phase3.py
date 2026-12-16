"""CloudOpt 8.3.14 Phase 3: tenant-bound Graph and ARM read-only adapters.

The token broker must authenticate to the exact tenant, validate administrator
approval and supply an appropriately scoped token. No token is persisted here.
No customer identifiers, permission IDs, or subscription IDs are hardcoded.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable, Mapping, Any
from urllib.parse import quote
from uuid import UUID
import json
import urllib.request
import urllib.error

class IntegrationError(RuntimeError):
    pass

def valid_uuid(value: str) -> str:
    try: return str(UUID(value))
    except (ValueError, TypeError, AttributeError): raise IntegrationError('Invalid scope identifier') from None

@dataclass(frozen=True)
class TenantContext:
    customer_id: str
    tenant_id: str
    approval_id: str

class TenantBoundHttp:
    """Read-only network transport; all tokens come from trusted server broker."""
    def __init__(self, token_broker: Callable[[str, str], str], opener=None):
        self._broker = token_broker
        self._opener = opener or urllib.request.urlopen

    def get(self, tenant_id: str, audience: str, url: str) -> dict[str, Any]:
        valid_uuid(tenant_id)
        if audience not in ('graph', 'arm'):
            raise IntegrationError('Unsupported audience')
        prefix = 'https://graph.microsoft.com/v1.0/' if audience == 'graph' else 'https://management.azure.com/'
        if not url.startswith(prefix) or '..' in url or '#' in url or '\\' in url:
            raise IntegrationError('Unsafe endpoint')
        token = self._broker(tenant_id, audience)
        if not isinstance(token, str) or not token.strip():
            raise IntegrationError('Tenant-bound token unavailable')
        req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + token, 'Accept':'application/json'}, method='GET')
        try:
            with self._opener(req, timeout=20) as response:
                payload = response.read(4_000_001)
                if len(payload) > 4_000_000: raise IntegrationError('Response too large')
                result = json.loads(payload)
        except (urllib.error.URLError, ValueError, OSError) as exc:
            raise IntegrationError('Authorized provider request failed') from exc
        if not isinstance(result, dict): raise IntegrationError('Invalid provider response')
        return result

class Phase3Evidence:
    """Read-only consent and RBAC evidence, not permission-granting automation."""
    def __init__(self, http: TenantBoundHttp, authorize: Callable[[TenantContext], None]):
        self.http = http
        self.authorize = authorize

    def _check(self, ctx: TenantContext) -> None:
        if not ctx.customer_id or not ctx.approval_id: raise IntegrationError('Approval and customer scope required')
        valid_uuid(ctx.tenant_id)
        self.authorize(ctx)  # host must verify signed administrator and exact tenant grant

    def application(self, ctx: TenantContext, application_object_id: str) -> dict:
        self._check(ctx)
        return self.http.get(ctx.tenant_id, 'graph', 'https://graph.microsoft.com/v1.0/applications/' + valid_uuid(application_object_id))

    def service_principal(self, ctx: TenantContext, app_id: str) -> dict:
        self._check(ctx)
        # Exact appId filter, not display-name matching. Reject ambiguous/missing results.
        url = "https://graph.microsoft.com/v1.0/servicePrincipals?$filter=" + quote("appId eq '" + valid_uuid(app_id) + "'", safe="") + '&$select=id,appId'
        result = self.http.get(ctx.tenant_id, 'graph', url)
        entries = result.get('value')
        if not isinstance(entries, list) or result.get('@odata.nextLink') or len(entries) != 1:
            raise IntegrationError('Service principal evidence incomplete or ambiguous')
        sp = entries[0]
        if sp.get('appId') != app_id or not sp.get('id'): raise IntegrationError('Service principal mismatch')
        valid_uuid(sp['id'])
        return sp

    def app_roles(self, ctx: TenantContext, service_principal_id: str) -> list[dict]:
        self._check(ctx)
        url = 'https://graph.microsoft.com/v1.0/servicePrincipals/' + valid_uuid(service_principal_id) + '/appRoleAssignments'
        result = self.http.get(ctx.tenant_id, 'graph', url)
        if result.get('@odata.nextLink') or not isinstance(result.get('value'), list):
            raise IntegrationError('Incomplete application permission evidence')
        return result['value']

    def delegated_grants(self, ctx: TenantContext, service_principal_id: str) -> list[dict]:
        self._check(ctx)
        url = 'https://graph.microsoft.com/v1.0/oauth2PermissionGrants?$filter=' + quote("clientId eq '" + valid_uuid(service_principal_id) + "'", safe='')
        result = self.http.get(ctx.tenant_id, 'graph', url)
        if result.get('@odata.nextLink') or not isinstance(result.get('value'), list):
            raise IntegrationError('Incomplete delegated consent evidence')
        return result['value']

    def subscription_role_assignments(self, ctx: TenantContext, subscription_id: str) -> list[dict]:
        self._check(ctx)
        url = ('https://management.azure.com/subscriptions/' + valid_uuid(subscription_id) +
               '/providers/Microsoft.Authorization/roleAssignments?api-version=2022-04-01')
        result = self.http.get(ctx.tenant_id, 'arm', url)
        if result.get('nextLink') or not isinstance(result.get('value'), list):
            raise IntegrationError('Incomplete Azure RBAC evidence')
        return result['value']
