import pytest
from customer_onboarding import CustomerAppProvisioner, OnboardingRequest, OnboardingError

TENANT='11111111-1111-4111-8111-111111111111'
RESOURCE='22222222-2222-4222-8222-222222222222'
ROLE='33333333-3333-4333-8333-333333333333'

def req(**kwargs):
    d=dict(customer_id='synthetic_customer',tenant_id=TENANT,display_name='CloudOpt Assessment',approval_id='approval_1',permission_manifest=({'resourceAppId':RESOURCE,'resourceAccess':[{'id':ROLE,'type':'Role'}]},))
    d.update(kwargs)
    return OnboardingRequest(**d)

def test_dry_run_no_mutation():
    calls=[]
    p=CustomerAppProvisioner(lambda r:None,lambda r:None,lambda *a:calls.append(a))
    assert p.provision(req())['state']=='APPROVED_PLAN'
    assert not calls

def test_unapproved_denied():
    def deny(r): raise OnboardingError('approval missing')
    p=CustomerAppProvisioner(deny,lambda r:None,lambda *a:pytest.fail('must not call Graph'))
    with pytest.raises(OnboardingError): p.provision(req(),execute=True)

def test_existing_scope_mismatch_denied():
    p=CustomerAppProvisioner(lambda r:None,lambda r:{'customer_id':'another','tenant_id':TENANT},lambda *a:pytest.fail('must not call Graph'))
    with pytest.raises(OnboardingError): p.provision(req(),execute=True)

def test_invalid_manifest_denied():
    p=CustomerAppProvisioner(lambda r:None,lambda r:None,lambda *a:pytest.fail('must not call Graph'))
    with pytest.raises(OnboardingError): p.provision(req(permission_manifest=()),execute=True)

def test_created_not_assessment_ready():
    calls=[]
    def graph(method,url,body,tenant):
        calls.append((method,url,body,tenant))
        return {'id':'44444444-4444-4444-8444-444444444444','appId':'55555555-5555-4555-8555-555555555555'}
    p=CustomerAppProvisioner(lambda r:None,lambda r:None,graph)
    result=p.provision(req(),execute=True)
    assert result['assessment_ready'] is False
    assert calls[0][3]==TENANT
    assert calls[0][2]['signInAudience']=='AzureADMyOrg'
