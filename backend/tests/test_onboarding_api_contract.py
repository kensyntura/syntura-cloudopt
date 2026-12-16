import importlib.util
from pathlib import Path
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

# Run against the installed package, not a simulated authorization implementation.
from app.cloudopt_execution.activation import _scoped_route, CloudOptAuthorizationGate
from app.cloudopt_execution.onboarding_api import router

@pytest.mark.parametrize('method,path',[
 ('GET','/api/v1/scoped/onboarding/c/t/s/status'),
 ('POST','/api/v1/scoped/onboarding/plan')])
def test_allowed_contract(method,path):
    assert _scoped_route(method,path)
@pytest.mark.parametrize('method,path',[
 ('POST','/api/v1/scoped/onboarding/c/t/s/status'),
 ('GET','/api/v1/scoped/onboarding/plan'),
 ('POST','/api/v1/scoped/onboarding/provision'),
 ('GET','/api/v1/scoped/onboarding/verify'),
 ('GET','/api/v1/scoped/onboarding/c/t/s/../status'),
 ('GET','/api/v1/scoped/onboarding/c/t/s/status/extra')])
def test_denied_contract(method,path):
    assert not _scoped_route(method,path)

def client():
    app=FastAPI()
    app.include_router(router)
    app.add_middleware(CloudOptAuthorizationGate)
    return TestClient(app)

def test_missing_configuration_fails_closed(monkeypatch):
    monkeypatch.delenv('CLOUDOPT_IDENTITY_TENANT',raising=False)
    monkeypatch.delenv('CLOUDOPT_API_AUDIENCE',raising=False)
    r=client().get('/api/v1/scoped/onboarding/c/t/s/status',headers={'Authorization':'Bearer synthetic'})
    assert r.status_code==503

def test_provisioning_endpoint_blocked():
    r=client().post('/api/v1/scoped/onboarding/provision')
    assert r.status_code==403

def test_missing_auth_rejected_with_config(monkeypatch):
    monkeypatch.setenv('CLOUDOPT_IDENTITY_TENANT','11111111-1111-4111-8111-111111111111')
    monkeypatch.setenv('CLOUDOPT_API_AUDIENCE','api://synthetic-audience')
    r=client().get('/api/v1/scoped/onboarding/c/t/s/status')
    assert r.status_code==401
