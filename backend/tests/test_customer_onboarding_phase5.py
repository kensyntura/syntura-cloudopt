import sys,types
import pytest
from customer_onboarding_phase5 import Phase5Integration,OnboardingIdentity,IntegrationBlocked
T='11111111-1111-4111-8111-111111111111'; S='22222222-2222-4222-8222-222222222222'
@pytest.fixture(autouse=True)
def stub_phase4(monkeypatch):
 module=types.ModuleType('customer_onboarding_phase4')
 class ConnectionScope:
  def __init__(self,customer,tenant,subscriptions,approval):
   self.customer=customer;self.tenant=tenant;self.subscriptions=subscriptions;self.approval=approval
 module.ConnectionScope=ConnectionScope
 monkeypatch.setitem(sys.modules,'customer_onboarding_phase4',module)
def ident(**overrides):
 data=dict(customer='synthetic_customer',tenant=T,administrator_subject='synthetic_admin',approval_reference='synthetic_approval',subscriptions=(S,));data.update(overrides);return OnboardingIdentity(**data)
class Coordinator:
 def __init__(self,state='READY'):self.calls=[];self.state=state
 def run(self,scope,manifest,execute=False):
  self.calls.append((scope,manifest,execute))
  return dict(customer=scope.customer,tenant=scope.tenant,state=self.state,assessment_ready=self.state=='READY')
def facade(co=None,auth=True,live=True):
 co=co or Coordinator()
 return Phase5Integration(co,lambda i:auth,lambda i:(('approved_permission',),),lambda *a:live),co
def test_dry_run_never_ready():
 f,c=facade();r=f.onboard(ident());assert r['assessment_ready'] is False and c.calls[0][2] is False
def test_authorized_ready():
 f,c=facade();assert f.onboard(ident(),execute=True)['assessment_ready'] is True
def test_admin_rejected_before_coordinator():
 f,c=facade(auth=False)
 with pytest.raises(IntegrationBlocked):f.onboard(ident(),execute=True)
 assert not c.calls
def test_missing_live_verification_blocks():
 f,c=facade(live=False);r=f.onboard(ident(),execute=True);assert r['state']=='BLOCKED' and not r['assessment_ready']
def test_not_ready_remains_blocked():
 f,c=facade(Coordinator('BLOCKED'));assert f.onboard(ident(),execute=True)['assessment_ready'] is False
def test_invalid_tenant_denied():
 f,c=facade()
 with pytest.raises(IntegrationBlocked):f.onboard(ident(tenant='bad'),execute=True)
 assert not c.calls
def test_duplicate_subscription_denied():
 f,c=facade()
 with pytest.raises(IntegrationBlocked):f.onboard(ident(subscriptions=(S,S)),execute=True)
 assert not c.calls
def test_cross_customer_result_denied():
 c=Coordinator();c.run=lambda *a,**k:{'customer':'other','tenant':T,'state':'READY','assessment_ready':True}
 f,_=facade(c)
 with pytest.raises(IntegrationBlocked):f.onboard(ident(),execute=True)
