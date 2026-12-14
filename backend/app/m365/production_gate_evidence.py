from __future__ import annotations
import json
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
EVIDENCE=BASE/'data'/'m365_production_gate_evidence.json'
def current():
    if not EVIDENCE.exists(): raise FileNotFoundError('Production gate evidence snapshot not collected')
    d=json.loads(EVIDENCE.read_text(encoding='utf-8-sig')); controls=d.get('controls') or {}
    unresolved=[]; explained=[]
    for cid,x in controls.items():
        state=x.get('state')
        item={'cloudopt_id':cid,**x}
        if state in {'EVIDENCE_AVAILABLE','DUPLICATE_EVIDENCE_AVAILABLE','NOT_APPLICABLE_EVIDENCE'}: explained.append(item)
        else: unresolved.append(item)
    return {'tenant_id':d.get('tenant_id'),'collected_at':d.get('collected_at'),'control_count':len(controls),'explained_count':len(explained),'unresolved_count':len(unresolved),'explained':explained,'unresolved':unresolved,'collections':d.get('collections',[]),'ready_for_final_assessment':len(unresolved)==0}
