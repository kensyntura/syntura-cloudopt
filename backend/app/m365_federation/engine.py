from __future__ import annotations
import hashlib,json
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
from .catalogue import BINDINGS,provider_scope
from .models import EvidenceCandidate,FederatedControl,EVALUATED
from .resolvers import EvidenceLake,RESOLVERS

BACKEND_ROOT=Path(__file__).resolve().parents[2]
ASSESSMENTS=BACKEND_ROOT/"data"/"m365_assessments"
FED_DIR=BACKEND_ROOT/"data"/"m365_federation"

PRECEDENCE={
 "CLOUDOPT_NATIVE":10,
 "WORKLOAD_API":20,
 "MAESTER":30,
 "USAGE_REPORT":40,
 "MANUAL":50,
}

def latest_assessment():
    files=list(ASSESSMENTS.glob("M365-*.json"))
    if not files:raise FileNotFoundError(f"No assessment found in {ASSESSMENTS}")
    return max(files,key=lambda p:p.stat().st_mtime)

def maester_candidate(c):
    out=str(c.get("outcome") or "NOT_COLLECTED").upper()
    evidence=c.get("evidence") or []
    return EvidenceCandidate(source="MAESTER",dataset="m365_security_configuration",evidence_type="CONFIGURATION",state=out,value=evidence,observed=str(c.get("observed") or ""),confidence=str(c.get("confidence") or "MEDIUM"),authoritative=False,affected_objects=c.get("affected_objects") or [],provenance={"original_control":True})

def choose(cands):
    terminal=[x for x in cands if x.state]
    terminal.sort(key=lambda x:(PRECEDENCE.get(x.source,99),0 if x.authoritative else 1))
    return terminal[0] if terminal else None

def fuse_control(c,lake):
    cid=str(c.get("cloudopt_id") or "")
    scope=provider_scope(cid)
    candidates=[]
    if scope:
        candidates.append(EvidenceCandidate(source="CLOUDOPT_NATIVE",dataset="provider_scope",evidence_type="APPLICABILITY",state="OUT_OF_SCOPE_PROVIDER",value={"required_provider":scope[1]},observed=f"Requires provider {scope[1]}",confidence="HIGH",authoritative=True))
    binding=BINDINGS.get(cid)
    if binding:
        candidates.extend(RESOLVERS[binding["resolver"]](c,lake))
    candidates.append(maester_candidate(c))
    selected=choose(candidates)
    outcome=selected.state if selected else "NOT_COLLECTED"
    limitation=outcome if outcome not in {"PASS","FAIL","NOT_APPLICABLE","OUT_OF_SCOPE_PROVIDER"} else None
    reason=selected.observed if selected else "No admissible evidence available."
    return FederatedControl(cloudopt_id=cid,title=c.get("title") or "",domain=c.get("domain") or "",severity=c.get("severity") or "",expected=c.get("expected"),outcome=outcome,observed=selected.observed if selected else None,confidence=selected.confidence if selected else "LOW",evidence_source=selected.source if selected else None,evidence_dataset=selected.dataset if selected else None,evidence_type=selected.evidence_type if selected else None,limitation=limitation,reason=reason,affected_objects=selected.affected_objects if selected else [],candidates_considered=len(candidates),original_outcome=c.get("outcome"),original_evidence=c.get("evidence"),remediation=c.get("remediation"),verification=c.get("verification"),frameworks=c.get("frameworks"))

def summarize(rows):
    in_scope=[x for x in rows if x.outcome!="OUT_OF_SCOPE_PROVIDER"]
    applicable=[x for x in in_scope if x.outcome!="NOT_APPLICABLE"]
    evaluated=[x for x in applicable if x.outcome in EVALUATED]
    passn=sum(x.outcome=="PASS" for x in rows);failn=sum(x.outcome=="FAIL" for x in rows)
    high=[x for x in applicable if str(x.severity).upper() in {"HIGH","CRITICAL"}]
    high_eval=[x for x in high if x.outcome in EVALUATED]
    explained=[x for x in applicable if x.outcome not in {"NOT_COLLECTED",None,""}]
    false_failure_candidates=[x for x in rows if x.outcome=="FAIL" and x.evidence_source not in {"CLOUDOPT_NATIVE","MAESTER","WORKLOAD_API"}]
    return {
      "catalogue":len(rows),"in_scope":len(in_scope),"applicable":len(applicable),"evaluated":len(evaluated),"pass":passn,"fail":failn,
      "not_applicable":sum(x.outcome=="NOT_APPLICABLE" for x in rows),"out_of_scope_provider":sum(x.outcome=="OUT_OF_SCOPE_PROVIDER" for x in rows),
      "effective_coverage":round(100*len(evaluated)/len(applicable),2) if applicable else 0,
      "critical_high_coverage":round(100*len(high_eval)/len(high),2) if high else 100,
      "explained_evidence_rate":round(100*len(explained)/len(applicable),2) if applicable else 100,
      "unexplained_gaps":sum(x.outcome=="NOT_COLLECTED" for x in applicable),
      "false_failure_candidates":len(false_failure_candidates),
    }

def run(source:Path|None=None):
    source=source or latest_assessment(); raw=json.loads(source.read_text(encoding="utf-8-sig")); controls=raw.get("controls") or raw.get("results") or []
    lake=EvidenceLake(BACKEND_ROOT); fused=[fuse_control(c,lake) for c in controls]; summary=summarize(fused)
    source_id=raw.get("assessment_id") or source.stem
    version="FED1"; pub_id=f"{source_id}-{version}"
    payload={"assessment_id":pub_id,"source_assessment_id":source_id,"publication_type":"FEDERATED","engine":"CloudOpt Canonical Evidence Federation 1.0","created_at":datetime.now(timezone.utc).isoformat(),"immutable_source":str(source),"summary":summary,"evidence_inventory":lake.inventory(),"controls":[x.asdict() for x in fused],"guardrails":["CloudOpt native evidence is used only through explicit per-control bindings.","Usage evidence never satisfies configuration controls unless explicitly permitted.","Original collection publication is never modified.","No workload-wide coverage inference is allowed."]}
    body=json.dumps(payload,ensure_ascii=False,indent=2,default=str);payload["publication_hash"]=hashlib.sha256(body.encode()).hexdigest()
    FED_DIR.mkdir(parents=True,exist_ok=True);out=FED_DIR/f"{pub_id}.json";out.write_text(json.dumps(payload,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    (FED_DIR/"latest.json").write_text(json.dumps({"assessment_id":pub_id,"path":str(out),"publication_hash":payload["publication_hash"]},indent=2),encoding="utf-8")
    return payload,out
