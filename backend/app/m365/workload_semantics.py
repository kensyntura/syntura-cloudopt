from __future__ import annotations
import json,re
from pathlib import Path

def walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values():yield from walk(v)
    elif isinstance(x,list):
        for v in x:yield from walk(v)

def raw_index(path:Path):
    d=json.loads(path.read_text(encoding="utf-8-sig"));out={}
    for x in walk(d):
        if x.get("Id") and x.get("Result") is not None:out[str(x["Id"])]=x
    return out

def classify(x):
    rd=x.get("ResultDetail") or {};skip=str(rd.get("TestSkipped") or "");reason=str(rd.get("SkippedReason") or x.get("ReasonDetail") or "");low=reason.lower()
    if skip.startswith("NotConnected"):return "WORKLOAD_NOT_CONNECTED"
    if skip in {"NotApplicable","NotDotGovDomain"}:return "NOT_APPLICABLE"
    if skip.startswith("NotLicensed") or "not enough non-trial licenses" in low:return "NOT_LICENSED"
    if skip=="NotSupported" or "deprecated" in low or "skipinreport" in low:return "COLLECTOR_NOT_SUPPORTED"
    if "not available for api validation" in low:return "API_NOT_AVAILABLE"
    if "unable to validate 3rd party" in low:return "MANUAL_EVIDENCE_REQUIRED"
    if "alternative mail filter is not needed" in low:return "NOT_APPLICABLE"
    if "forbidden" in low and "permission" in low:return "PERMISSION_REQUIRED"
    if "requires availability of" in low:return "PREREQUISITE_REQUIRED"
    return "EVIDENCE_NOT_COLLECTED"

def summarize(publication,raw_path:Path):
    idx=raw_index(raw_path);counts={};by_product={};rows=[]
    for row in publication.get("controls",[]):
        if row.get("outcome")!="NOT_COLLECTED":continue
        ev=(row.get("evidence") or [{}])[0] if row.get("evidence") else {};p=str((ev.get("value") or {}).get("product") or "unknown").lower()
        if p not in {"sharepoint","defender","exchange"}:continue
        tid=str(ev.get("id") or "").removesuffix("-result");raw=idx.get(tid)
        if not raw:continue
        c=classify(raw);counts[c]=counts.get(c,0)+1;by_product.setdefault(p,{});by_product[p][c]=by_product[p].get(c,0)+1
        rd=raw.get("ResultDetail") or {};rows.append({"control_id":row.get("cloudopt_id"),"product":p,"classification":c,"upstream_result":raw.get("Result"),"test_skipped":rd.get("TestSkipped"),"reason":rd.get("SkippedReason") or raw.get("ReasonDetail")})
    return {"total":len(rows),"classifications":counts,"by_product":by_product,"rows":rows}
