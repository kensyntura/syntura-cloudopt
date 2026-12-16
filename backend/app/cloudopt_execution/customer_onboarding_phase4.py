"""CloudOpt 8.3.14 Phase 4: durable tenant-scoped onboarding coordinator.

Additive and disabled by default. No external action unless caller supplies
verified admin authorization, an approved immutable manifest and adapters.
"""
from __future__ import annotations
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Any
from uuid import UUID

class GateError(RuntimeError): pass

def _uuid(value: str) -> str:
    try: return str(UUID(value))
    except (ValueError, TypeError, AttributeError): raise GateError('Invalid tenant or subscription ID') from None

@dataclass(frozen=True)
class ConnectionScope:
    customer: str
    tenant: str
    subscriptions: tuple[str, ...]
    approval: str

class ConnectionRegistry:
    """Single-process SQLite registry; caller must supply isolated absolute path.
    Do not use on shared/multi-instance hosting without distributed locking.
    """
    def __init__(self, db_path: str):
        path = Path(db_path)
        if not path.is_absolute() or not path.parent.is_dir(): raise GateError('Authorized absolute registry path required')
        self.path = str(path)
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS connections (customer TEXT NOT NULL, tenant TEXT NOT NULL, state TEXT NOT NULL, record TEXT NOT NULL, PRIMARY KEY(customer,tenant))')
    def get(self, scope: ConnectionScope) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row=db.execute('SELECT record FROM connections WHERE customer=? AND tenant=?',(scope.customer,scope.tenant)).fetchone()
        return json.loads(row[0]) if row else None
    def put(self, scope: ConnectionScope, record: dict) -> None:
        if record.get('customer')!=scope.customer or record.get('tenant')!=scope.tenant: raise GateError('Registry scope mismatch')
        allowed={'PENDING_APPROVAL','PROVISIONING','PENDING_VERIFICATION','BLOCKED','READY'}
        if record.get('state') not in allowed: raise GateError('Invalid state')
        with sqlite3.connect(self.path,timeout=10) as db:
            db.execute('INSERT INTO connections(customer,tenant,state,record) VALUES(?,?,?,?) ON CONFLICT(customer,tenant) DO UPDATE SET state=excluded.state,record=excluded.record',(scope.customer,scope.tenant,record['state'],json.dumps(record,sort_keys=True)))

class Phase4Coordinator:
    """Reuses Phase 1 provisioner and Phase 2 verifier via injected callbacks.

    authorize MUST validate signed-in admin, exact customer/tenant, explicit
    approval and approved permissions server-side. provision MUST be bound to
    tenant-specific Graph credentials and be idempotent. verify MUST check
    actual consent, Azure RBAC and secure workload credentials.
    """
    def __init__(self,registry:ConnectionRegistry,authorize:Callable,provision:Callable,verify:Callable):
        self.registry=registry;self.authorize=authorize;self.provision=provision;self.verify=verify
    def run(self,scope:ConnectionScope,manifest:tuple,*,execute:bool=False) -> dict[str,Any]:
        if not scope.customer or not scope.approval or not manifest or not scope.subscriptions: raise GateError('Incomplete authorized onboarding scope')
        _uuid(scope.tenant)
        if len(set(scope.subscriptions))!=len(scope.subscriptions): raise GateError('Duplicate subscriptions')
        for sub in scope.subscriptions:_uuid(sub)
        self.authorize(scope,manifest)
        previous=self.registry.get(scope)
        if previous and previous.get('state')=='READY':
            # Revalidate permissions and RBAC on each reuse; never trust stale READY.
            verified=self.verify(scope,previous,manifest)
            if verified is True: return previous
            blocked={**previous,'state':'BLOCKED','assessment_ready':False,'reason':'REVALIDATION_FAILED'}
            self.registry.put(scope,blocked)
            return blocked
        if not execute:
            return {'customer':scope.customer,'tenant':scope.tenant,'state':'PENDING_APPROVAL','assessment_ready':False,'dry_run':True}
        # Persist fail-closed state before any external provisioning.
        pending={'customer':scope.customer,'tenant':scope.tenant,'state':'PROVISIONING','assessment_ready':False,'subscriptions':list(scope.subscriptions)}
        self.registry.put(scope,pending)
        try:
            app=self.provision(scope,manifest,previous)
            if not isinstance(app,dict) or not app.get('application_client_id'):
                raise GateError('Provisioner returned no application identity')
            pending.update({'state':'PENDING_VERIFICATION','application_client_id':app['application_client_id']})
            self.registry.put(scope,pending)
            if self.verify(scope,pending,manifest) is not True:
                raise GateError('Consent, RBAC or credential verification incomplete')
            ready={**pending,'state':'READY','assessment_ready':True}
            self.registry.put(scope,ready)
            return ready
        except Exception:
            blocked={**pending,'state':'BLOCKED','assessment_ready':False,'reason':'ONBOARDING_VERIFICATION_FAILED'}
            self.registry.put(scope,blocked)
            raise
