"""CloudOpt Build 8.3.14 Phase 5: integration facade for existing phases.

Fail-closed composition only. No live app registration, consent or RBAC mutation.
Production adapters MUST validate administrator identity, exact customer/tenant,
permission manifest, tenant-bound token and Azure RBAC before activation.
"""
from dataclasses import dataclass
from typing import Callable, Any
from uuid import UUID

class IntegrationBlocked(RuntimeError): pass

@dataclass(frozen=True)
class OnboardingIdentity:
    customer: str
    tenant: str
    administrator_subject: str
    approval_reference: str
    subscriptions: tuple[str, ...]

class Phase5Integration:
    """Wires Phase 4 coordinator into authenticated onboarding entry points.

    The host supplies a Phase4Coordinator instance with Phase 1 provisioner,
    Phase 2 verifier and Phase 3 Graph/ARM adapters as callbacks.
    Authentication is independently verified, never inferred from input.
    """
    def __init__(self, coordinator: Any, verify_platform_identity: Callable,
                 resolve_approved_manifest: Callable, verify_connection: Callable):
        self._coordinator=coordinator
        self._identity=verify_platform_identity
        self._manifest=resolve_approved_manifest
        self._connection=verify_connection

    def onboard(self, identity: OnboardingIdentity, *, execute: bool=False) -> dict:
        if not identity.customer or not identity.administrator_subject or not identity.approval_reference or not identity.subscriptions:
            raise IntegrationBlocked('Missing authenticated onboarding context')
        try:
            UUID(identity.tenant)
            for subscription in identity.subscriptions: UUID(subscription)
        except (ValueError, TypeError, AttributeError) as exc:
            raise IntegrationBlocked('Invalid tenant/subscription scope') from exc
        if len(set(identity.subscriptions)) != len(identity.subscriptions):
            raise IntegrationBlocked('Duplicate subscription scope')
        # MUST reject if token signature/issuer/audience, admin role, exact tenant,
        # customer authorization and approval are not independently verified.
        if self._identity(identity) is not True:
            raise IntegrationBlocked('Platform identity or administrator approval not verified')
        manifest=self._manifest(identity)
        if not isinstance(manifest,tuple) or not manifest:
            raise IntegrationBlocked('Approved permission manifest unavailable')
        # Import Phase 4 only when invoked, so no new parallel provisioning engine.
        from customer_onboarding_phase4 import ConnectionScope
        scope=ConnectionScope(identity.customer,identity.tenant,identity.subscriptions,identity.approval_reference)
        result=self._coordinator.run(scope,manifest,execute=execute)
        if result.get('customer') != identity.customer or result.get('tenant') != identity.tenant:
            raise IntegrationBlocked('Coordinator returned cross-scope result')
        if not execute:
            return {**result,'assessment_ready':False}
        # A READY registry flag is insufficient: independently verify fresh
        # actual consent, Azure RBAC, credential, and authorized run scope.
        if result.get('state')!='READY' or result.get('assessment_ready') is not True:
            return {**result,'assessment_ready':False}
        if self._connection(identity,result,manifest) is not True:
            return {**result,'state':'BLOCKED','assessment_ready':False,'reason':'LIVE_CONNECTION_NOT_VERIFIED'}
        return result
