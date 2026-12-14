from __future__ import annotations
from typing import Any
from .models import EvidenceRecord

INSUFFICIENT = {'NOT_COLLECTED','PERMISSION_REQUIRED','NOT_LICENSED','NOT_DEPLOYED','COLLECTION_ERROR','MANUAL_EVIDENCE_REQUIRED'}

def normalize_evidence(assessment_id: str, control: dict[str, Any], raw: dict[str, Any]) -> list[EvidenceRecord]:
    item = raw.get('upstream_evidence', {}).get(control['control_id'])
    if not item:
        return [EvidenceRecord(assessment_id, control['control_id'], 'CloudOpt evidence adapter',
            str(raw.get('context',{}).get('provider','cloudopt')), 'NOT_COLLECTED', confidence=0, reason='NO_CANONICAL_EVIDENCE')]
    return [EvidenceRecord(
        assessment_id=assessment_id,
        control_id=control['control_id'],
        source=item.get('source','CloudOpt evidence adapter'),
        collector=item.get('collector','cloudopt-evidence-adapter'),
        collection_state=item.get('state','NOT_COLLECTED'),
        observed=item.get('observed'),
        object_type=item.get('object_type'),
        confidence=int(item.get('confidence',0) or 0),
        reason=item.get('reason'),
        provenance=item.get('provenance',[]),
    )]

