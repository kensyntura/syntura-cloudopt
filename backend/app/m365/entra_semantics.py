from __future__ import annotations
import json
from pathlib import Path

def _walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values(): yield from _walk(v)
    elif isinstance(x,list):
        for v in x: yield from _walk(v)

def index_raw(path:Path):
    data=json.loads(path.read_text(encoding="utf-8-sig")); out={}
    for x in _walk(data):
        if x.get("Id") and x.get("Result") is not None: out[str(x["Id"])]=x
    return out

def classify(x):
    result=str(x.get("Result") or ""); rd=x.get("ResultDetail") or {}; skip=str(rd.get("TestSkipped") or ""); reason=str(rd.get("SkippedReason") or x.get("ReasonDetail") or "")
    low=reason.lower()
    if result=="NotRun" and "preview test" in low:return "PENDING_EXECUTION_PREVIEW"
    if result=="NotRun" and "long-running test" in low:return "PENDING_EXECUTION_LONG_RUNNING"
    if skip=="NotApplicable":return "NOT_APPLICABLE"
    if skip=="LicensedEntraIDPremium":return "NOT_APPLICABLE"
    if skip.startswith("NotConnected"):return "WORKLOAD_NOT_CONNECTED"
    if "deprecated" in low:return "COLLECTOR_NOT_SUPPORTED"
    if any(s in low for s in ["not enabled","no conditional access policies","disabled or customized","settings have been removed"]):return "CONFIGURATION_NOT_PRESENT"
    return "EVIDENCE_NOT_COLLECTED"

def enrich(publication:dict,raw_path:Path):
    idx=index_raw(raw_path); counts={}; matched=0
    for row in publication.get("controls",[]):
        ev=(row.get("evidence") or [{}])[0] if row.get("evidence") else {}; val=ev.get("value") or {}
        if row.get("outcome")!="NOT_COLLECTED" or val.get("product")!="entra":continue
        test_id=str(ev.get("id") or "").removesuffix("-result"); raw=idx.get(test_id)
        if not raw:continue
        matched+=1; classification=classify(raw); counts[classification]=counts.get(classification,0)+1
        rd=raw.get("ResultDetail") or {}
        ev["upstream"]={"result":raw.get("Result"),"reason_code":raw.get("ReasonCode"),"reason_detail":raw.get("ReasonDetail"),"test_skipped":rd.get("TestSkipped"),"skipped_reason":rd.get("SkippedReason"),"feature":raw.get("Feature"),"service":raw.get("Service"),"license":raw.get("License"),"permission":raw.get("Permission"),"lifecycle":raw.get("Lifecycle")}
        row["evidence_semantic"]=classification
    return publication,{"matched":matched,"classifications":counts}
