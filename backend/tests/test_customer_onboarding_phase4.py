import pytest
from customer_onboarding_phase4 import ConnectionScope,ConnectionRegistry,Phase4Coordinator,GateError
T='11111111-1111-4111-8111-111111111111'; S='22222222-2222-4222-8222-222222222222'
def scope(customer='synthetic_customer'):return ConnectionScope(customer,T,(S,),'approved')
def setup(tmp_path, *, approved=True, verified=True):
 calls=[]
 def authorize(*a):
  if not approved:raise GateError('Not approved')
 def provision(*a):calls.append('provision');return {'application_client_id':'synthetic-client'}
 def verify(*a):calls.append('verify');return verified
 reg=ConnectionRegistry(str(tmp_path/'registry.sqlite'))
 return Phase4Coordinator(reg,authorize,provision,verify),reg,calls
def test_dry_run_no_provision(tmp_path):
 co,reg,calls=setup(tmp_path);out=co.run(scope(),(('synthetic_permission',),));assert out['dry_run'] and not calls and reg.get(scope()) is None
def test_unapproved_no_mutation(tmp_path):
 co,reg,calls=setup(tmp_path,approved=False)
 with pytest.raises(GateError):co.run(scope(),(('p',),),execute=True)
 assert not calls and reg.get(scope()) is None
def test_approved_verified_ready(tmp_path):
 co,reg,calls=setup(tmp_path);out=co.run(scope(),(('p',),),execute=True);assert out['assessment_ready'] and calls==['provision','verify']
def test_missing_verification_blocks(tmp_path):
 co,reg,calls=setup(tmp_path,verified=False)
 with pytest.raises(GateError):co.run(scope(),(('p',),),execute=True)
 assert reg.get(scope())['state']=='BLOCKED'
def test_reuse_revalidates_no_duplicate(tmp_path):
 co,reg,calls=setup(tmp_path);co.run(scope(),(('p',),),execute=True);co.run(scope(),(('p',),),execute=True);assert calls.count('provision')==1 and calls.count('verify')==2
def test_customer_isolation(tmp_path):
 co,reg,_=setup(tmp_path);co.run(scope(),(('p',),),execute=True);assert reg.get(scope('other_customer')) is None
def test_invalid_subscription_rejected(tmp_path):
 co,reg,calls=setup(tmp_path)
 with pytest.raises(GateError):co.run(ConnectionScope('customer',T,('invalid',),'approved'),(('p',),),execute=True)
 assert not calls
def test_registry_scope_mismatch(tmp_path):
 _,reg,_=setup(tmp_path)
 with pytest.raises(GateError):reg.put(scope(),{'customer':'other','tenant':T,'state':'READY'})
def test_stale_ready_becomes_blocked(tmp_path):
 co,reg,_=setup(tmp_path);co.run(scope(),(('p',),),execute=True)
 co.verify=lambda *a:False
 assert co.run(scope(),(('p',),),execute=True)['state']=='BLOCKED'
