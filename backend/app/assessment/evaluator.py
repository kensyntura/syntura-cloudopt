from __future__ import annotations
from typing import Any
from .models import ControlResult, EvidenceRecord

INSUFFICIENT={'NOT_COLLECTED','PERMISSION_REQUIRED','NOT_LICENSED','NOT_DEPLOYED','COLLECTION_ERROR','MANUAL_EVIDENCE_REQUIRED'}

def _compare(value: Any, operator: str, expected: Any) -> bool:
    if operator == 'equals': return value == expected
    if operator == 'not_equals': return value != expected
    if operator == 'truthy': return bool(value)
    if operator == 'falsy': return not bool(value)
    if operator == 'gte': return not isinstance(value,bool) and isinstance(value,(int,float)) and value >= expected
    if operator == 'lte': return not isinstance(value,bool) and isinstance(value,(int,float)) and value <= expected
    if operator == 'count_equals': return hasattr(value,'__len__') and len(value) == expected
    if operator == 'count_gte': return hasattr(value,'__len__') and len(value) >= expected
    raise ValueError(f'Unsupported operator: {operator}')

def evaluate_control(control: dict[str,Any], applicable: bool, reason: str, evidence: list[EvidenceRecord]) -> ControlResult:
    provenance=[p for e in evidence for p in e.provenance]
    base=dict(control_id=control['control_id'],domain=control['domain'],title=control['title'],severity=control['severity'],
        applicable=applicable,applicability_reason=reason,framework_mappings=control.get('framework_mappings',[]),
        remediation=control.get('remediation',{}),verification=control.get('verification',{}),provenance=provenance)
    if not applicable: return ControlResult(**base,outcome='NOT_APPLICABLE',confidence=100,message=reason)
    if not evidence: return ControlResult(**base,outcome='NOT_COLLECTED',message='No evidence collected')
    if any(str(e.collection_state).upper() in INSUFFICIENT for e in evidence):
        reasons=sorted({e.reason or e.collection_state for e in evidence if str(e.collection_state).upper() in INSUFFICIENT})
        return ControlResult(**base,outcome='NOT_COLLECTED',evidence_ids=[e.evidence_id for e in evidence],confidence=0,message=', '.join(reasons))
    if any(str(e.collection_state).upper()=='PARTIAL' for e in evidence):
        return ControlResult(**base,outcome='PARTIAL',evidence_ids=[e.evidence_id for e in evidence],confidence=min(e.confidence for e in evidence),message='Evidence collection is partial')
    confidence=min((e.confidence for e in evidence),default=0)
    minimum=int(control.get('minimum_evidence_confidence',90))
    if confidence < minimum:
        return ControlResult(**base,outcome='NOT_COLLECTED',evidence_ids=[e.evidence_id for e in evidence],confidence=confidence,message=f'Evidence confidence {confidence}% is below {minimum}%')
    logic=control.get('evaluation_logic',{})
    selected=evidence[int(logic.get('evidence_index',0))]
    try: passed=_compare(selected.observed,logic.get('operator','equals'),logic.get('expected'))
    except Exception as exc:
        return ControlResult(**base,outcome='ERROR',evidence_ids=[e.evidence_id for e in evidence],confidence=confidence,message=str(exc))
    affected=[]
    if not passed and isinstance(selected.observed,list): affected=[x if isinstance(x,dict) else {'value':x} for x in selected.observed]
    return ControlResult(**base,outcome='PASS' if passed else 'FAIL',expected=logic.get('expected'),observed=selected.observed,
        evidence_ids=[e.evidence_id for e in evidence],affected_objects=affected,confidence=confidence,
        message='Evidence satisfies the control.' if passed else 'Collected evidence demonstrably does not satisfy the control.')
