from __future__ import annotations
import hashlib,json
from collections import Counter,defaultdict
from copy import deepcopy
from pathlib import Path
from typing import Any,Dict

def _product(row):
    ev=(row.get("evidence") or [{}])[0] if isinstance(row.get("evidence"),list) else {}
    val=ev.get("value") or {}
    p=str(val.get("product") or row.get("product_family") or "unknown").strip().lower()
    return p

def _canon(data):return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":"),default=str).encode("utf-8")

def reconcile(publication:Dict[str,Any],scope:Dict[str,Any])->Dict[str,Any]:
    controls=publication.get("controls") or []
    products=scope.get("products") or {}; out=[]; reasons=Counter(); queues=defaultdict(list)
    evaluated=passed=failed=raw_gaps=out_scope=0
    for row in controls:
        x=deepcopy(row); p=_product(x); outcome=str(x.get("outcome") or "NOT_COLLECTED").upper(); spec=products.get(p,{"in_scope":True})
        x["product_family"]=p; x["scope_state"]="IN_SCOPE" if spec.get("in_scope",True) else "OUT_OF_SCOPE"; x["scope_reason"]=None if x["scope_state"]=="IN_SCOPE" else str(spec.get("reason") or "OUT_OF_ASSESSMENT_SCOPE")
        if outcome in {"PASS","FAIL"}: evaluated+=1; passed+=outcome=="PASS"; failed+=outcome=="FAIL"
        elif outcome=="NOT_COLLECTED":
            raw_gaps+=1
            if x["scope_state"]=="OUT_OF_SCOPE": out_scope+=1; x["reconciliation_reason"]="OUT_OF_ASSESSMENT_SCOPE"; x["coverage_penalty"]=False
            else:
                ev=(x.get("evidence") or [{}])[0] if x.get("evidence") else {}; val=ev.get("value") or {}; explicit=str(val.get("reason") or ev.get("reason") or x.get("reason_code") or "").upper().replace(" ","_")
                allowed={"NOT_LICENSED","PERMISSION_REQUIRED","COLLECTOR_NOT_SUPPORTED","COLLECTOR_ERROR","API_NOT_AVAILABLE","CONFIGURATION_NOT_PRESENT","WORKLOAD_NOT_CONNECTED"}
                reason=explicit if explicit in allowed else "EVIDENCE_NOT_COLLECTED"; x["reconciliation_reason"]=reason; x["coverage_penalty"]=True; reasons[reason]+=1; queues[p].append({"control_id":x.get("cloudopt_id") or x.get("control_id"),"domain":x.get("domain"),"title":x.get("title"),"reason":reason})
        out.append(x)
    total=len(controls); in_scope=total-out_scope; unresolved=sum(len(v) for v in queues.values()); raw_cov=round(100*evaluated/total,2) if total else 0; effective=round(100*evaluated/in_scope,2) if in_scope else 0; posture=round(100*passed/evaluated,2) if evaluated else None
    qcounts={k:len(v) for k,v in sorted(queues.items())}
    result={"release":"0.5.4-r6","assessment_id":publication.get("assessment_id"),"source_sha256":publication.get("integrity_sha256"),"scope":scope,"summary":{"catalogue":total,"evaluated":evaluated,"pass":passed,"fail":failed,"raw_not_collected":raw_gaps,"out_of_scope":out_scope,"in_scope_population":in_scope,"in_scope_unresolved":unresolved,"raw_coverage":raw_cov,"effective_in_scope_coverage":effective,"posture":posture,"publication_readiness":"RECONCILIATION_REQUIRED" if unresolved else "RECONCILED"},"reason_counts":dict(reasons),"closure_queue_counts":qcounts,"closure_queue":dict(queues),"controls":out,"integrity":{"false_failures_added":0,"pass_fail_unchanged":True,"scope_exclusion_changes_posture":False,"rule":"OUT_OF_SCOPE is distinct from NOT_APPLICABLE. Unknown in-scope evidence remains EVIDENCE_NOT_COLLECTED."}}
    result["integrity_sha256"]=hashlib.sha256(_canon(result)).hexdigest();return result
