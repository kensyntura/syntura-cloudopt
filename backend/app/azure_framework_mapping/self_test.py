from .engine import run_mapping
r=run_mapping(); assert r['state']=='PASS'; assert r['technical_catalogue']==4144; assert r['registry_records']==209; assert r['mcsb_v1_atomic']==86; assert r['reconciled']; print('CLOUDOPT AZURE BUILD 4 SELF TEST PASS',r['registry_records'],r['mcsb_v1_atomic'],r['technical_catalogue'])
