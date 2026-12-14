from __future__ import annotations
import json
from collections import Counter
from pathlib import Path
REASONS={"NOT_APPLICABLE","NOT_LICENSED","PERMISSION_REQUIRED","COLLECTOR_NOT_SUPPORTED","COLLECTOR_ERROR","API_NOT_AVAILABLE","CONFIGURATION_NOT_PRESENT","EVIDENCE_NOT_COLLECTED","WORKLOAD_NOT_CONNECTED"}
NON_PENALTY={"NOT_APPLICABLE","NOT_LICENSED","COLLECTOR_NOT_SUPPORTED","API_NOT_AVAILABLE"}
def norm(v): return str(v or "").strip().upper().replace(" ","_")
def first(o,*ks):
    for k in ks:
        if o.get(k) not in (None,""): return o[k]
def rows(o):
    if isinstance(o,list): return [x for x in o if isinstance(x,dict)]
    if isinstance(o,dict):
        for k in ("results","controls","items","control_results","catalogue"):
            if isinstance(o.get(k),list): return [x for x in o[k] if isinstance(x,dict)]
    return []
def cid(x): return str(first(x,"control_id","id","control","controlId") or "")
def reconcile(catalogue,results,tenant=None):
    tenant=tenant or {}; idx={cid(x):x for x in results if cid(x)}; matrix=[]
    connected={norm(x) for x in tenant.get("connected_workloads",[])}; licensed={norm(x) for x in tenant.get("licenses",[])}; permissions={norm(x) for x in tenant.get("permissions",[])}
    for c in catalogue:
        r=idx.get(cid(c),{}); m={**c,**r}; outcome=norm(first(m,"outcome","status","result")); reason=None; basis="evaluated_result"
        if outcome not in {"PASS","FAIL"}:
            explicit=norm(first(m,"reason_code","gap_reason","reason"))
            workload=norm(first(m,"workload","domain","service")); lic=first(m,"required_license","license","required_sku"); perm=first(m,"required_permission","permission")
            if outcome=="NOT_APPLICABLE": reason,basis="NOT_APPLICABLE","explicit_result"
            elif explicit in REASONS: reason,basis=explicit,"explicit_reason"
            elif m.get("applicable") is False: reason,basis="NOT_APPLICABLE","catalogue_applicability"
            elif lic and licensed and norm(lic) not in licensed: reason,basis="NOT_LICENSED","tenant_license_evidence"
            elif m.get("collector_supported") is False: reason,basis="COLLECTOR_NOT_SUPPORTED","catalogue_collector_support"
            elif workload and connected and workload not in connected: reason,basis="WORKLOAD_NOT_CONNECTED","tenant_connection_evidence"
            elif perm and permissions and norm(perm) not in permissions: reason,basis="PERMISSION_REQUIRED","tenant_permission_evidence"
            else: reason,basis="EVIDENCE_NOT_COLLECTED","unresolved"
            outcome="NOT_APPLICABLE" if reason=="NOT_APPLICABLE" else "NOT_COLLECTED"
        matrix.append({**c,"control_id":cid(c),"outcome":outcome,"reason_code":reason,"classification_basis":basis,"penalizes_coverage":bool(reason and reason not in NON_PENALTY)})
    outcomes=Counter(x["outcome"] for x in matrix); reasons=Counter(x["reason_code"] for x in matrix if x["reason_code"])
    applicable=sum(x["reason_code"]!="NOT_APPLICABLE" for x in matrix); evaluated=outcomes["PASS"]+outcomes["FAIL"]
    effective_den=sum(x["reason_code"] not in NON_PENALTY|{"NOT_APPLICABLE"} for x in matrix)
    return {"summary":{"catalogue":len(matrix),"applicable":applicable,"evaluated":evaluated,"pass":outcomes["PASS"],"fail":outcomes["FAIL"],"raw_coverage":round(100*evaluated/applicable,2) if applicable else 0,"effective_coverage":round(100*evaluated/effective_den,2) if effective_den else 0,"unresolved":reasons["EVIDENCE_NOT_COLLECTED"],"publication_state":"DETAILED" if matrix and reasons["EVIDENCE_NOT_COLLECTED"]==0 else "RECONCILIATION_REQUIRED"},"reasons":dict(reasons),"integrity":{"false_failures_added":0,"unsupported_classifications_added":0,"rule":"Unknown evidence remains EVIDENCE_NOT_COLLECTED."},"matrix":matrix}
