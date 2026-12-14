from __future__ import annotations
import json
from pathlib import Path
BASE=Path(__file__).resolve().parents[2];P=BASE/'data'/'m365_intune_gate_live.json'
def current():
 if not P.exists():raise FileNotFoundError('Narrow Intune production-gate evidence is not collected')
 d=json.loads(P.read_text(encoding='utf-8-sig'));out=[];resolved=[]
 for cid,x in (d.get('controls') or {}).items():
  s=x.get('state');item={'cloudopt_id':cid,**x}
  if s in {'ABSENT_VERIFIED','PRESENT_HEALTHY','PRESENT_REVIEW_REQUIRED'}:resolved.append(item)
  else:out.append(item)
 return {'tenant_id':d.get('tenant_id'),'control_count':len(d.get('controls') or {}),'resolved_count':len(resolved),'unresolved_count':len(out),'resolved':resolved,'unresolved':out,'ready_for_gate_reconciliation':len(out)==0,'rule':'ABSENT_VERIFIED may map to NOT_APPLICABLE; PRESENT_* remains in scope and must map to PASS/FAIL only from control semantics.'}
