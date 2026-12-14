from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
from .applicability import evaluate_applicability
from .evidence import normalize_evidence
from .evaluator import evaluate_control
from .scoring import score
from .findings import create_findings

def run_engine(assessment_id, baseline, raw, snapshot_path=None, provider="microsoft365"):
    evidences=[]; results=[]
    for control in baseline.get('controls',[]):
        applicable,reason=evaluate_applicability(control,raw)
        ev=normalize_evidence(assessment_id,control,raw) if applicable else []
        evidences.extend(ev); results.append(evaluate_control(control,applicable,reason,ev))
    findings=create_findings(results); scores=score(results)
    snapshot={'assessment_id':assessment_id,'provider':provider,'baseline_id':baseline.get('baseline_id'),
        'baseline_version':baseline.get('version'),'generated_at':datetime.now(timezone.utc).isoformat(),
        'scores':scores,'evidence':[x.to_dict() for x in evidences],'results':[x.to_dict() for x in results],
        'findings':findings,'integrity':{'reconciled':scores['reconciled'],'catalogue':scores['catalogue']}}
    if snapshot_path:
        p=Path(snapshot_path); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(snapshot,indent=2,default=str),encoding='utf-8')
    return snapshot

