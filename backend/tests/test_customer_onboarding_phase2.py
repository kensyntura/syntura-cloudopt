import pytest
from customer_onboarding_phase2 import (VerificationScope, VerificationError, TenantBoundGraphAdapter, OnboardingVerifier)
T='11111111-1111-4111-8111-111111111111'; A='22222222-2222-4222-8222-222222222222'; C='33333333-3333-4333-8333-333333333333'; S='44444444-4444-4444-8444-444444444444'; R='55555555-5555-4555-8555-555555555555'; P='66666666-6666-4666-8666-666666666666'
def scope(**overrides):
 d=dict(customer_id='synthetic_customer',tenant_id=T,application_object_id=A,application_client_id=C,subscription_ids=(S,),approval_id='synthetic_approval');d.update(overrides);return VerificationScope(**d)
def make(*, consent=True, rbac=True, credential=True, authorize=True, principal=True, app=True):
 records=[]
 def transport(method,tenant,url):
  assert tenant==T
  if '/applications/' in url: return {'appId':C if app else T}
  return {'value':[{'id':A,'appId':C}]} if principal else {'value':[]}
 def auth(*args):
  if not authorize: raise VerificationError('No admin approval')
 v=OnboardingVerifier(authorize=auth,graph=TenantBoundGraphAdapter(transport),grants=lambda *a: [(R,P,'Role')] if consent else [],rbac=lambda *a:rbac,credential=lambda *a:credential,registry=lambda s,r:records.append(r))
 return v,records
def test_all_gates_pass():
 v,records=make();out=v.verify(scope(),((R,P,'Role'),));assert out['assessment_ready'] and records[0]['state']=='READY'
@pytest.mark.parametrize('missing,expected', [('consent','CONSENT_NOT_VERIFIED'),('rbac','AZURE_RBAC_NOT_VERIFIED'),('credential','CREDENTIAL_NOT_VERIFIED')])
def test_missing_gate_blocks(missing,expected):
 v,_=make(**{missing:False});out=v.verify(scope(),((R,P,'Role'),));assert not out['assessment_ready'] and expected in out['reasons']
def test_admin_denied_before_graph():
 v,records=make(authorize=False)
 with pytest.raises(VerificationError):v.verify(scope(),((R,P,'Role'),))
 assert not records
def test_wrong_app_denied():
 v,_=make(app=False)
 with pytest.raises(VerificationError):v.verify(scope(),((R,P,'Role'),))
def test_missing_principal_denied():
 v,_=make(principal=False)
 with pytest.raises(VerificationError):v.verify(scope(),((R,P,'Role'),))
def test_invalid_subscription_denied():
 v,_=make()
 with pytest.raises(VerificationError):v.verify(scope(subscription_ids=('not-a-uuid',)),((R,P,'Role'),))
def test_unsafe_graph_path_denied():
 g=TenantBoundGraphAdapter(lambda *a:pytest.fail('must not call transport'))
 with pytest.raises(VerificationError):g.get(T,'/../../other')
