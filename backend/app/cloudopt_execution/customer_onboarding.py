"""Build 8.3.14 additive customer-owned Entra application provisioning.

This module does not grant consent or Azure RBAC. It fails closed until verified.
Caller must validate the customer's platform token, administrator authorization,
CSRF state and tenant before invoking provision().
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable, Mapping, Any
from uuid import UUID
import re

GRAPH_BASE = 'https://graph.microsoft.com/v1.0'

class OnboardingError(Exception):
    pass

@dataclass(frozen=True)
class OnboardingRequest:
    customer_id: str
    tenant_id: str
    display_name: str
    approval_id: str
    permission_manifest: tuple[dict[str, Any], ...]


def _uuid(value: str, label: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, AttributeError, TypeError):
        raise OnboardingError(f'{label} must be a valid UUID') from None


def _label(value: str, name: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_. -]{0,99}', value):
        raise OnboardingError(f'{name} is invalid')
    return value


def validate_request(req: OnboardingRequest) -> None:
    _label(req.customer_id, 'customer_id')
    _uuid(req.tenant_id, 'tenant_id')
    _label(req.display_name, 'display_name')
    _label(req.approval_id, 'approval_id')
    if not req.permission_manifest:
        raise OnboardingError('Approved permission manifest is required')
    for permission in req.permission_manifest:
        if not isinstance(permission, dict) or set(permission) != {'resourceAppId', 'resourceAccess'}:
            raise OnboardingError('Invalid permission manifest entry')
        _uuid(permission['resourceAppId'], 'resourceAppId')
        if not isinstance(permission['resourceAccess'], list) or not permission['resourceAccess']:
            raise OnboardingError('Permission entries required')
        for access in permission['resourceAccess']:
            if not isinstance(access, dict) or set(access) != {'id', 'type'} or access['type'] not in ('Role', 'Scope'):
                raise OnboardingError('Invalid resource access')
            _uuid(access['id'], 'resourceAccess id')


class CustomerAppProvisioner:
    """Transport and authorization are injected; no customer or app IDs in code.

    authorize(request) must enforce a validated administrator identity, exact
    customer/tenant grant, explicit approval, and immutable approved manifest.
    lookup(request) must query an authoritative tenant-scoped connection registry
    and check app ownership/permissions, not match display names alone.
    graph(method, url, body, tenant_id) must obtain a tenant-bound delegated
    Microsoft Graph token from a secure backend token broker, never a browser token.
    """
    def __init__(self, authorize: Callable, lookup: Callable, graph: Callable):
        self.authorize = authorize
        self.lookup = lookup
        self.graph = graph

    def provision(self, request: OnboardingRequest, *, execute: bool = False) -> Mapping[str, Any]:
        validate_request(request)
        self.authorize(request)  # MUST raise if not explicitly approved
        existing = self.lookup(request)
        if existing is not None:
            if existing.get('tenant_id') != request.tenant_id or existing.get('customer_id') != request.customer_id:
                raise OnboardingError('Existing connection scope mismatch')
            return {'state': 'EXISTING_PENDING_VERIFICATION', 'application_object_id': existing.get('application_object_id')}
        if not execute:
            return {'state': 'APPROVED_PLAN', 'customer_id': request.customer_id,
                    'tenant_id': request.tenant_id, 'permissions': len(request.permission_manifest),
                    'next': 'Administrator-authorized Graph provisioning required'}
        body = {'displayName': request.display_name,
                'signInAudience': 'AzureADMyOrg',
                'requiredResourceAccess': list(request.permission_manifest)}
        created = self.graph('POST', f'{GRAPH_BASE}/applications', body, request.tenant_id)
        if not isinstance(created, dict) or not created.get('id') or not created.get('appId'):
            raise OnboardingError('Graph did not return application identifiers')
        _uuid(created['id'], 'application object ID')
        _uuid(created['appId'], 'application client ID')
        return {'state': 'CREATED_PENDING_CONSENT_RBAC_AND_CREDENTIAL',
                'customer_id': request.customer_id, 'tenant_id': request.tenant_id,
                'application_object_id': created['id'], 'application_client_id': created['appId'],
                'assessment_ready': False}
