from .engine import build_manifest
m = build_manifest(persist=False)
assert m['catalogue']['dynamic'] is True, m
assert m['frameworks']['dynamic'] is True, m
assert m['assessment']['dynamic'] is True, m
assert m['orchestration']['stage_count'] == 10, m
assert m['assessment']['applicable'] == m['assessment']['resolved'] + m['assessment']['partial'] + m['assessment']['unresolved'], m
assert m['reconciled'] is True, m
print('CLOUDOPT AZURE BUILD 10 SELF TEST PASS', m['catalogue']['available'], m['assessment']['applicable'], m['orchestration']['stage_count'])
