import json
from pathlib import Path

def validate(path):
 d=json.loads(Path(path).read_text(encoding='utf-8')); issues=[]; controls=d.get('controls',[]); summary=d.get('summary',{})
 for c in controls:
  if c.get('outcome')=='FAIL' and c.get('confidence',0)<80: issues.append(f"{c.get('control_id')}: FAIL confidence below 80")
  if c.get('outcome')=='FAIL' and not c.get('evidence'): issues.append(f"{c.get('control_id')}: FAIL without cited evidence dataset")
  if c.get('outcome')=='NOT_COLLECTED' and c.get('confidence',100)>=100: issues.append(f"{c.get('control_id')}: NOT_COLLECTED cannot have 100% confidence")
 if summary.get('controls')!=len(controls): issues.append('summary control count does not reconcile')
 if summary.get('fail')!=sum(c.get('outcome')=='FAIL' for c in controls): issues.append('FAIL count does not reconcile')
 if summary.get('pass')!=sum(c.get('outcome')=='PASS' for c in controls): issues.append('PASS count does not reconcile')
 gaps=d.get('collection_gaps',[])
 return {'valid':not issues,'issues':issues,'summary':summary,'collection_gaps':gaps,'controls':controls,'source':d.get('source','UNKNOWN')}
