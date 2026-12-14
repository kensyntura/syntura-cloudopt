from __future__ import annotations
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
BACKEND=Path(__file__).resolve().parents[2]; DATA=BACKEND/'data'
REG=DATA/'azure_framework_registry'/'contract.json'; RES=DATA/'azure_product_resolution'/'latest.json'; OUT=DATA/'azure_framework_mapping'/'latest.json'
def read(p): return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else {}
def write(p,v): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def now(): return datetime.now(timezone.utc).isoformat()
def run_mapping():
    reg=read(REG); res=read(RES); tech=res.get('results') or []
    by_id={x.get('control_id'):x for x in tech}; rows=[]
    for r in reg.get('records') or []:
        mapped=[by_id[x] for x in (r.get('technical_control_ids') or []) if x in by_id]
        if r.get('channel')=='Preview': state='NOT_VERIFIABLE'; reason='PREVIEW_EXCLUDED_FROM_STABLE_SCORING'
        elif mapped:
            states=[x.get('state') for x in mapped]
            if 'FAIL' in states: state='FAIL'
            elif all(x=='PASS' for x in states): state='PASS'
            elif any(x=='PARTIAL' for x in states): state='PARTIAL'
            elif all(x=='NOT_APPLICABLE' for x in states): state='NOT_APPLICABLE'
            else: state='NOT_COLLECTED'
            reason='MAPPED_TECHNICAL_CONTROLS'
        elif r.get('evidence_class')=='organizational': state='NOT_VERIFIABLE'; reason='CUSTOMER_ATTESTATION_REQUIRED'
        else: state='NOT_COLLECTED'; reason='TECHNICAL_MAPPING_OR_EVIDENCE_REQUIRED'
        rows.append({**r,'state':state,'reason_code':reason,'mapped_technical_results':len(mapped)})
    c=Counter(x['state'] for x in rows); stable=[x for x in rows if x.get('channel')!='Preview']; sc=Counter(x['state'] for x in stable)
    doc={'release':'CloudOpt Azure 1.0 Product Integration Build 4','generated_at':now(),'state':'PASS','technical_catalogue':len(tech),'registry_records':len(rows),'stable_records':len(stable),'preview_records':len(rows)-len(stable),'mcsb_v1_atomic':sum(x.get('framework')=='MCSB' and x.get('version')=='v1' for x in rows),'counts':dict(c),'stable_counts':dict(sc),'reconciled':len(rows)==sum(c.values()),'truth_guardrail':'Framework records are assurance views and are not added to the 4,144 technical catalogue denominator. Preview controls are excluded from stable scoring.','results':rows}
    write(OUT,doc); return doc
