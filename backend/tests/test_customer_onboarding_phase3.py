import json
import pytest
from customer_onboarding_phase3 import TenantBoundHttp, TenantContext, Phase3Evidence, IntegrationError
T='11111111-1111-4111-8111-111111111111'; A='22222222-2222-4222-8222-222222222222'; S='33333333-3333-4333-8333-333333333333'
class Response:
 def __init__(self,data): self.data=json.dumps(data).encode()
 def __enter__(self): return self
 def __exit__(self,*args): pass
 def read(self,n): return self.data[:n]
def fixture(data, *, approved=True, broker=True):
 calls=[]
 def opener(req,timeout):
  calls.append(req.full_url)
  assert req.get_header('Authorization')=='Bearer synthetic-token'
  return Response(data)
 def token(t,a):
  assert t==T and a in ('graph','arm')
  return 'synthetic-token' if broker else ''
 def auth(ctx):
  if not approved: raise IntegrationError('No admin approval')
 return Phase3Evidence(TenantBoundHttp(token,opener),auth),calls
ctx=TenantContext('synthetic_customer',T,'synthetic_approval')
def test_application_read():
 e,c=fixture({'id':A});assert e.application(ctx,A)['id']==A and '/applications/' in c[0]
def test_exact_service_principal():
 e,c=fixture({'value':[{'id':S,'appId':A}]});assert e.service_principal(ctx,A)['id']==S and '%27' in c[0]
def test_missing_principal_denied():
 e,_=fixture({'value':[]})
 with pytest.raises(IntegrationError):e.service_principal(ctx,A)
def test_pagination_fail_closed():
 e,_=fixture({'value':[], '@odata.nextLink':'https://graph.microsoft.com/v1.0/next'})
 with pytest.raises(IntegrationError):e.app_roles(ctx,S)
def test_approval_denied():
 e,c=fixture({'id':A},approved=False)
 with pytest.raises(IntegrationError):e.application(ctx,A)
 assert not c
def test_token_missing_denied():
 e,c=fixture({'id':A},broker=False)
 with pytest.raises(IntegrationError):e.application(ctx,A)
 assert not c
def test_subscription_rbac_read():
 e,c=fixture({'value':[]});assert e.subscription_role_assignments(ctx,S)==[] and 'roleAssignments' in c[0]
def test_delegated_grants_read():
 e,c=fixture({'value':[]});assert e.delegated_grants(ctx,S)==[] and 'oauth2PermissionGrants' in c[0]
def test_invalid_subscription_denied():
 e,c=fixture({'value':[]})
 with pytest.raises(IntegrationError):e.subscription_role_assignments(ctx,'bad')
 assert not c
