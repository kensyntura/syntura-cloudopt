from .engine import run_resolution
d=run_resolution(); c=d['coverage']; assert d['state']=='PASS'; assert c['catalogue']==4144; assert c['reconciled']; assert c['resolved_evidence_coverage_pct']<=c['evidence_assisted_coverage_pct']; print('CLOUDOPT AZURE BUILD 3 SELF TEST PASS',d['run_id'],c['catalogue'],c['resolved_evidence_coverage_pct'],c['evidence_assisted_coverage_pct'])
