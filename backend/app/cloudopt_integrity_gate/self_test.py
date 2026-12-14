import json
from .engine import run_gate
d=run_gate('azure')
assert d['technical']['catalogue']==4144
assert d['frameworks']['snapshot_records']==209
assert d['frameworks']['mcsb_v1_atomic']==86
assert d['technical']['resolved_evidence_coverage_pct']<=d['technical']['evidence_assisted_coverage_pct']
assert d['reconciled']
print('CLOUDOPT AZURE BUILD 5 SELF TEST PASS', d['state'], d['technical']['catalogue'], d['technical']['resolved_evidence_coverage_pct'], d['technical']['evidence_assisted_coverage_pct'])
