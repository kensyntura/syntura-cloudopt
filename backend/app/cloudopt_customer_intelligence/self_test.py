from .engine import run_intelligence
d=run_intelligence('azure')
assert d['state']=='PASS'
assert d['catalogue']==4144
assert d['integrity_gate'] in {'READY','CONDITIONAL'}
assert d['reconciled'] is True
assert d['truth_guardrails']['invalid_confirmed']==0
assert d['truth_guardrails']['partial_to_confirmed']==0
print('CLOUDOPT AZURE BUILD 6 FIXED SELF TEST PASS',d['integrity_gate'],d['catalogue'],d['summary']['confirmed_findings'],d['summary']['verification_queue'])
