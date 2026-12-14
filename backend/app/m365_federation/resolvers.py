from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from .models import EvidenceCandidate

class EvidenceLake:
    def __init__(self, backend_root:Path):
        self.root=backend_root
        self.paths={
          "intune_gate_v21":backend_root/"data"/"m365_intune_production_gate_v21.json",
          "production_gate":backend_root/"data"/"m365_production_gate_evidence.json",
          "intune_live":backend_root/"data"/"m365_intune_live.json",
          "defender_live":backend_root/"data"/"m365_defender_live.json",
          "licensing_live":backend_root/"data"/"m365_licensing_finops_live.json",
          "copilot_parity":backend_root/"data"/"m365_copilot_parity_live.json",
          "shared_mailboxes":backend_root/"data"/"m365_shared_mailboxes.json",
        }
        self.data={k:self._read(p) for k,p in self.paths.items()}
    def _read(self,p):
        if not p.exists(): return None
        try:return json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception:return None
    def inventory(self):
        return {k:{"path":str(self.paths[k]),"available":v is not None,"collected_at":v.get("collected_at") if isinstance(v,dict) else None} for k,v in self.data.items()}


def intune_gate(control:dict[str,Any], lake:EvidenceLake):
    data=lake.data.get("intune_gate_v21") or {}; row=(data.get("controls") or {}).get(control["cloudopt_id"])
    if not row:return []
    state=row.get("state"); outcome=None; limitation=None
    if state=="ABSENT_VERIFIED": outcome="NOT_APPLICABLE"
    elif state=="PRESENT_HEALTHY": outcome="PASS"
    elif state=="PRESENT_UNHEALTHY": outcome="FAIL"
    elif state in {"API_NOT_AVAILABLE","PERMISSION_REQUIRED","COLLECTION_ERROR","PRESENT_REVIEW_REQUIRED"}:
        limitation="MANUAL_EVIDENCE_REQUIRED" if state=="PRESENT_REVIEW_REQUIRED" else state; outcome=limitation
    if not outcome:return []
    return [EvidenceCandidate(source="CLOUDOPT_NATIVE",dataset="m365_intune_production_gate_v21",evidence_type="CONFIGURATION",state=outcome,value=row,observed=row.get("reason"),collected_at=data.get("collected_at"),confidence="HIGH" if state in {"ABSENT_VERIFIED","PRESENT_HEALTHY","PRESENT_UNHEALTHY"} else "MEDIUM",authoritative=True,provenance={"path":str(lake.paths["intune_gate_v21"]),"native_state":state})]


def production_gate(control:dict[str,Any], lake:EvidenceLake):
    data=lake.data.get("production_gate") or {}; row=(data.get("controls") or {}).get(control["cloudopt_id"])
    if not row:return []
    state=row.get("state")
    # This collector generally proves availability/limitation, not PASS/FAIL.
    mapping={"NOT_APPLICABLE_EVIDENCE":"NOT_APPLICABLE","API_NOT_AVAILABLE":"API_NOT_AVAILABLE","PERMISSION_REQUIRED":"PERMISSION_REQUIRED","COLLECTION_ERROR":"COLLECTION_ERROR"}
    outcome=mapping.get(state,"MANUAL_EVIDENCE_REQUIRED")
    return [EvidenceCandidate(source="CLOUDOPT_NATIVE",dataset="m365_production_gate_evidence",evidence_type="CONFIGURATION",state=outcome,value=row,observed=row.get("detail"),collected_at=data.get("collected_at"),confidence="HIGH" if outcome=="NOT_APPLICABLE" else "MEDIUM",authoritative=True,provenance={"path":str(lake.paths["production_gate"]),"native_state":state})]

RESOLVERS={"intune_gate":intune_gate,"production_gate":production_gate}
