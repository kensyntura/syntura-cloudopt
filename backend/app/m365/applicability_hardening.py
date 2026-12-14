from __future__ import annotations
import json
from pathlib import Path
from typing import Any
BASE=Path(__file__).resolve().parents[2]
EVIDENCE=BASE/'data'/'m365_production_gate_evidence.json'

CONTROL_CAPABILITY={
 'CO-M365-END-MT-1092':'APPLE_APNS',
 'CO-M365-END-MT-1093':'APPLE_ADE',
 'CO-M365-END-MT-1094':'APPLE_VPP',
 'CO-M365-END-MT-1095':'ANDROID_ENTERPRISE',
 'CO-M365-END-MT-1097':'INTUNE_CERT_CONNECTOR',
 'CO-M365-END-MT-1102':'WINDOWS_FEATURE_UPDATE',
}

def harden(data:dict[str,Any])->dict[str,Any]:
    controls=data.get('controls') or {}; caps=data.get('capabilities') or {}; decisions={}
    for cid,cap in CONTROL_CAPABILITY.items():
        src=controls.get(cid) or {}; caprow=caps.get(cap) or {}; configured=caprow.get('configured',None)
        # Strict rule: NOT_APPLICABLE is permitted only with an explicit, positive absence proof.
        # Heuristic absence (no device, no text match) remains UNKNOWN/APPLICABILITY_REQUIRED.
        absence_proof=caprow.get('absence_verified') is True
        presence_proof=configured is True
        if presence_proof:
            state='APPLICABLE_EVIDENCE_REQUIRED'
            reason='Capability presence is evidenced for this tenant; the control must run and produce health/configuration evidence.'
        elif absence_proof:
            state='NOT_APPLICABLE'
            reason='Capability absence is explicitly verified for this tenant and this immutable assessment.'
        else:
            state='CAPABILITY_UNKNOWN'
            reason='Capability absence is not positively verified. The control remains in scope as an applicability/evidence limitation.'
        decisions[cid]={'capability':cap,'state':state,'presence_evidence':presence_proof,'absence_verified':absence_proof,'source_state':src.get('state'),'reason':reason}
    explained=sum(1 for x in decisions.values() if x['state'] in {'NOT_APPLICABLE'})
    applicable=sum(1 for x in decisions.values() if x['state']=='APPLICABLE_EVIDENCE_REQUIRED')
    unknown=sum(1 for x in decisions.values() if x['state']=='CAPABILITY_UNKNOWN')
    return {'schema_version':'1.0','tenant_id':data.get('tenant_id'),'collected_at':data.get('collected_at'),'decisions':decisions,'summary':{'not_applicable_verified':explained,'applicable':applicable,'capability_unknown':unknown},'production_rule':'NOT_APPLICABLE requires explicit positive proof that the capability is absent for this tenant and assessment.'}

def current():
    if not EVIDENCE.exists():raise FileNotFoundError('Production gate evidence not collected')
    return harden(json.loads(EVIDENCE.read_text(encoding='utf-8-sig')))
