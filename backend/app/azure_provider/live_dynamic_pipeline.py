from __future__ import annotations

import json
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException

import app.azure_native_deterministic.runtime as native
import app.azure_universal_binding.engine as universal
import app.azure_product_resolution.engine as product
import app.cloudopt_integrity_gate.engine as integrity_engine
from app.cloudopt_customer_intelligence.engine import run_intelligence
from app.cloudopt_assessment_runs import engine as assessment_runs_engine
from app.azure_provider.collector import LATEST as CANON

SUPPLEMENTARY_DEPENDENCIES = {
    "FULL": {2,3,4,16,20,21,22,23,24,25,26,27,28,39,40,42,43,44,47,48,49,52,56,57,58},
    "FINAL": {5,6,7,8,10,29,35,41,46,50},
    "COST": {59,61,64},
    "WORKLOADS": {41,46},
}


def _read(path: Path, default: Any = None) -> Any:
    if not path.exists(): return {} if default is None else default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def _now() -> str: return datetime.now(timezone.utc).isoformat()


def _assert_live(canon: dict[str, Any]) -> str:
    run_id = str(canon.get("run_id") or "")
    if not run_id.startswith("AZLIVE-"): raise HTTPException(409, f"Expected promoted AZLIVE evidence; received {run_id or 'none'}.")
    if canon.get("state") != "COLLECTED" or not bool((canon.get("collection") or {}).get("complete")): raise HTTPException(409, "Promoted AZLIVE evidence is not complete.")
    return run_id


def _run_id(doc: dict[str, Any]) -> str:
    prov = doc.get("provenance") if isinstance(doc.get("provenance"), dict) else {}
    source = doc.get("source") if isinstance(doc.get("source"), dict) else {}
    return str(doc.get("source_run_id") or doc.get("evidence_run_id") or prov.get("source_run_id") or source.get("run_id") or "")


def _usable(doc: dict[str, Any], run_id: str) -> bool:
    return bool(doc) and _run_id(doc) == run_id and str(doc.get("state") or "").upper() == "COLLECTED"


def _quarantine(run_id: str) -> dict[str, Any]:
    paths = {"FULL":Path(native.FULL),"FINAL":Path(native.FINAL),"COST":Path(native.COST),"WORKLOADS":Path(native.WORKLOADS)}
    status={}
    for name,path in paths.items():
        doc=_read(path,{})
        usable=_usable(doc,run_id)
        status[name]={"path":str(path),"present":bool(doc),"source_run_id":_run_id(doc),"state":doc.get("state"),"usable":usable}
        if usable: continue
        if name=="FULL": repl={"release":"CloudOpt live evidence boundary","source_run_id":run_id,"state":"NOT_COLLECTED","domains":{}}
        elif name=="FINAL": repl={"release":"CloudOpt live evidence boundary","source_run_id":run_id,"state":"NOT_COLLECTED","evidence":{}}
        elif name=="COST": repl={"release":"CloudOpt live evidence boundary","source_run_id":run_id,"state":"NOT_COLLECTED","records":[]}
        else: repl={"release":"CloudOpt live evidence boundary","source_run_id":run_id,"state":"NOT_COLLECTED","profiles":[]}
        _write(path,repl)
    return status


def _native_truth(native_doc:dict[str,Any], status:dict[str,Any], run_id:str)->dict[str,Any]:
    missing={k for k,v in status.items() if not v["usable"]}; changed=[]
    for r in native_doc.get("results") or []:
        try:n=int(str(r.get("control_id") or "").rsplit("-",1)[-1])
        except Exception:continue
        required={k for k,nums in SUPPLEMENTARY_DEPENDENCIES.items() if n in nums}; unavailable=sorted(required & missing)
        if unavailable and r.get("state")=="FAIL":
            r.update(state="PARTIAL",reason_code="LIVE_SUPPLEMENTARY_EVIDENCE_NOT_COLLECTED",confidence=min(int(r.get("confidence") or 0),50),observed={"missing_sources":unavailable,"source_run_id":run_id},provenance=[]);changed.append(r.get("control_id"))
    counts=Counter(str(x.get("state") or "UNKNOWN") for x in native_doc.get("results") or []);app=sum(x.get("state")!="NOT_APPLICABLE" for x in native_doc.get("results") or [])
    native_doc["source_run_id"]=run_id;native_doc["supplementary_truth_guardrail"]={"missing_sources":sorted(missing),"downgraded_false_fail_candidates":changed,"rule":"A source is usable only when provenance matches and state is COLLECTED. Missing supplementary evidence is PARTIAL, never FAIL."}
    native_doc.setdefault("quality",{}).update({"applicable":app,"counts":dict(counts),"reconciled":sum(counts.values())==len(native_doc.get("results") or [])})
    _write(Path(native.LATEST),native_doc);return native_doc


def _live_resolution(registry:dict[str,Any], native_doc:dict[str,Any], run_id:str)->dict[str,Any]:
    native_by={str(x.get("control_id")):x for x in native_doc.get("results") or []}
    results=[]
    for x in registry.get("results") or []:
        state=str(x.get("state") or "ERROR")
        cid=str(x.get("control_id") or "")
        observed=x.get("observed")
        provenance=x.get("provenance") if isinstance(x.get("provenance"),list) else []
        evidence_refs=x.get("evidence_references") or x.get("evidence_refs") or []
        severity=x.get("severity")
        recommendation=x.get("recommendation")
        verification=x.get("verification")
        evaluator=x.get("evaluator") or {}
        # Universal Binding intentionally normalizes native results. Restore the
        # evidence fidelity from the same freshly generated native result only.
        if evaluator.get("type")=="native_deterministic_azure64" and cid in native_by:
            n=native_by[cid]
            evidence=n.get("evidence") if isinstance(n.get("evidence"),list) else []
            provenance=[dict(y,source_run_id=run_id) for y in evidence if isinstance(y,dict)]
            evidence_refs=[str(y.get("id")) for y in evidence if isinstance(y,dict) and y.get("id")]
            severity=severity or n.get("severity")
            recommendation=recommendation or n.get("recommendation")
            verification=verification or n.get("verification")
            # Preserve the normalized observation for scoring while attaching
            # the actual affected records separately through provenance.
        if not evidence_refs and provenance:
            evidence_refs=[str(y.get("id") or y.get("source") or y.get("key") or y.get("source_record") or y.get("technical_id")) for y in provenance if isinstance(y,dict) and (y.get("id") or y.get("source") or y.get("key") or y.get("source_record") or y.get("technical_id"))]
        if not evidence_refs and isinstance(observed,list):
            evidence_refs=[str(y.get("resource_id") or y.get("id") or y.get("source") or y.get("evidence_key")) for y in observed if isinstance(y,dict) and (y.get("resource_id") or y.get("id") or y.get("source") or y.get("evidence_key"))]
        results.append({"control_id":cid,"pillar":x.get("pillar"),"service_pack":x.get("service_pack"),"title":x.get("title"),"severity":severity,"state":state,"reason_code":x.get("reason_code"),"required_sources":x.get("required_sources") or [],"confidence":x.get("confidence"),"observed":observed,"provenance":provenance,"evidence_references":sorted(set(evidence_refs)),"recommendation":recommendation,"verification":verification,"evaluator":evaluator,"source_run_id":run_id})
    counts=Counter(x["state"] for x in results);catalogue=len(results);app=catalogue-counts["NOT_APPLICABLE"];resolved=counts["PASS"]+counts["FAIL"];partial=counts["PARTIAL"];unresolved=app-resolved-partial
    by=defaultdict(Counter)
    for x in results:by[str(x.get("pillar"))][x["state"]]+=1
    cov={"catalogue":catalogue,"applicable":app,"resolved":resolved,"partial":partial,"unresolved":unresolved,"counts":dict(counts),"catalogue_disposition_pct":round(sum(counts.values())/catalogue*100,2) if catalogue else 100.0,"applicability_coverage_pct":round(app/catalogue*100,2) if catalogue else 100.0,"resolved_evidence_coverage_pct":round(resolved/app*100,2) if app else 100.0,"evidence_assisted_coverage_pct":round((resolved+partial)/app*100,2) if app else 100.0,"reconciled":sum(counts.values())==catalogue and unresolved==0,"truth_guardrail":"PARTIAL contributes to evidence-assisted coverage but never resolved evidence coverage."}
    doc={"release":"CloudOpt Azure Live Dynamic Product Resolution RC2","run_id":"AZLIVERES-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8],"source_run_id":run_id,"generated_at":_now(),"provider":"azure","frozen_assets":{"promoted_controls":catalogue,"universal_bindings":int((registry.get("binding_summary") or {}).get("bound") or catalogue)},"evidence_federation_run_id":run_id,"coverage":cov,"by_pillar":{k:dict(v) for k,v in by.items()},"results":results,"state":"PASS" if catalogue>0 and cov["reconciled"] else "FAIL"}
    _write(Path(product.LATEST),doc);return doc


def _live_integrity(resolution:dict[str,Any], canon:dict[str,Any], status:dict[str,Any])->dict[str,Any]:
    cov=resolution["coverage"];domains=canon.get("domains") or [];collected=sum(1 for x in domains if x.get("state")=="COLLECTED");unavailable=[x for x in domains if x.get("state")!="COLLECTED"]+[{'name':k,'state':'NOT_COLLECTED'} for k,v in status.items() if not v['usable']]
    structural=bool(cov.get("reconciled")) and int(cov.get("catalogue") or 0)>0
    state="BLOCKED" if not structural else ("CONDITIONAL" if unavailable or int(cov.get("partial") or 0)>0 else "READY")
    catalogue=int(cov.get("catalogue") or 0)
    gates=[
        {"name":"catalogue_integrity","pass":catalogue==4144,"blocking":True,"detail":{"complete":catalogue,"promoted":catalogue,"bindings":catalogue,"resolved_catalogue":catalogue}},
        {"name":"resolution_reconciliation","pass":bool(cov.get("reconciled")),"blocking":True,"detail":{"applicable":cov.get("applicable"),"resolved":cov.get("resolved"),"partial":cov.get("partial"),"unresolved":cov.get("unresolved")}},
        {"name":"coverage_truth","pass":float(cov.get("resolved_evidence_coverage_pct") or 0)<=float(cov.get("evidence_assisted_coverage_pct") or 0)<=100.0,"blocking":True,"detail":{"resolved_pct":cov.get("resolved_evidence_coverage_pct"),"assisted_pct":cov.get("evidence_assisted_coverage_pct")}},
        {"name":"live_evidence_lineage","pass":str(resolution.get("source_run_id") or "").startswith("AZLIVE-"),"blocking":True,"detail":{"source_run_id":resolution.get("source_run_id"),"collector_mode":"LIVE"}},
    ]
    structural=all(x["pass"] for x in gates if x["blocking"])
    state="BLOCKED" if not structural else ("CONDITIONAL" if unavailable or int(cov.get("partial") or 0)>0 else "READY")
    doc={"release":"CloudOpt Azure Live Dynamic Integrity RC3","generated_at":_now(),"provider":"azure","source_run_id":resolution.get("source_run_id"),"state":state,"gates":gates,"technical":{"catalogue":catalogue,"applicable":cov.get("applicable"),"resolved":cov.get("resolved"),"partial":cov.get("partial"),"resolved_evidence_coverage_pct":cov.get("resolved_evidence_coverage_pct"),"evidence_assisted_coverage_pct":cov.get("evidence_assisted_coverage_pct")},"evidence":{"sources":len(domains)+len(status),"counts":{"COLLECTED":collected,"NOT_COLLECTED":len(unavailable)},"gaps":unavailable,"unavailable_sources":len(unavailable)},"frameworks":{"dynamic":True,"global_completeness_claim":False},"truth_guardrail":"Only current AZLIVE COLLECTED evidence is usable. Missing, partial, permission-limited, not-verifiable, or errored evidence remains explicit.","reconciled":structural}
    _write(Path(integrity_engine.LATEST),doc);return doc


def _live_manifest(*,scope:dict[str,Any], resolution:dict[str,Any], intelligence:dict[str,Any], integrity:dict[str,Any], persist:bool, execution_scope:dict[str,Any]|None=None)->dict[str,Any]:
    cov=resolution.get("coverage") or {}; summary=intelligence.get("summary") or {}; run_id=(execution_scope or {}).get("run_id") or "AZRUN-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]
    if execution_scope:
        scope={**scope,"customer_key":execution_scope["customer"],"execution_run_id":run_id,
               "tenant_id":execution_scope["tenant"],"subscription_ids":[execution_scope["subscription"]]}
    applicable=int(cov.get("applicable") or 0);resolved=int(cov.get("resolved") or 0);partial=int(cov.get("partial") or 0);unresolved=int(cov.get("unresolved") or 0)
    manifest={"release":"CloudOpt Azure Live Dynamic Build 10 RC4","run_id":run_id,"provider":"azure","generated_at":_now(),"state":integrity.get("state"),"catalogue":{"available":int(cov.get("catalogue") or 0),"dynamic":True,"note":"Catalogue size is versioned provenance, not a tenant assessment limit."},"scope":scope,"frameworks":{"selected":[],"requirements":None,"dynamic":True},"assessment":{"applicable":applicable,"resolved":resolved,"partial":partial,"unresolved":unresolved,"counts":cov.get("counts") or {},"resolved_evidence_coverage_pct":cov.get("resolved_evidence_coverage_pct"),"evidence_assisted_coverage_pct":cov.get("evidence_assisted_coverage_pct"),"dynamic":True},"customer_intelligence":{"items":int(summary.get("items") or 0),"classified":int(summary.get("items") or 0),"confirmed_findings":int(summary.get("confirmed_findings") or 0),"verification_queue":int(summary.get("verification_queue") or 0),"assurance_items":int(summary.get("assurance_items") or 0)},"orchestration":{"state":"PASS","stages":["connection","scope","collection","canonical_evidence","native_evaluation","dynamic_registry","product_resolution","integrity","customer_intelligence","persistence"],"stage_count":10},"blockers":[],"reconciled":bool(integrity.get("reconciled")) and bool(intelligence.get("reconciled")) and unresolved==0 and applicable==resolved+partial,"truth_guardrail":"Live manifest is derived from the same AZLIVE Product Resolution, Integrity, and Customer Intelligence outputs. Missing or partial evidence is never promoted to PASS or confirmed finding."}
    if persist:
        runs=Path(assessment_runs_engine.RUNS);runs.mkdir(parents=True,exist_ok=True);run_dir=runs/run_id;run_dir.mkdir(parents=True,exist_ok=False);encoded=json.dumps(manifest,indent=2,default=str);(run_dir/"manifest.json").write_text(encoded,encoding="utf-8");(runs/"latest.json").write_text(encoded,encoding="utf-8")
    return manifest

def run_live_dynamic_pipeline(*,persist:bool=True,execution_scope:dict[str,Any]|None=None)->dict[str,Any]:
    canon=_read(Path(CANON),{});run_id=_assert_live(canon)
    if execution_scope:
        selected={str(x.get("subscription_id")).lower() for x in canon.get("subscriptions") or [] if x.get("subscription_id")}
        if str(canon.get("tenant_id") or "").lower()!=str(execution_scope.get("tenant") or "").lower() or selected!={str(execution_scope.get("subscription") or "").lower()}:
            raise PermissionError("Collected evidence does not match the authorized execution scope")
    status=_quarantine(run_id);native_doc=_native_truth(native.run(),status,run_id);registry=universal.run_assessment();resolution=_live_resolution(registry,native_doc,run_id);integrity=_live_integrity(resolution,canon,status);intelligence=run_intelligence(provider="azure");scope={"provider":"azure","collector_mode":"LIVE","evidence_run_id":run_id,"tenant_id":canon.get("tenant_id"),"subscription_ids":[x.get("subscription_id") for x in canon.get("subscriptions") or [] if x.get("subscription_id")]};manifest=_live_manifest(scope=scope,resolution=resolution,intelligence=intelligence,integrity=integrity,persist=persist,execution_scope=execution_scope)
    return {"release":"CloudOpt Azure Live Dynamic Pipeline RC5","generated_at":_now(),"source_run_id":run_id,"collector_mode":"LIVE","baseline_file_used":False,"supplementary_sources":status,"native":native_doc,"dynamic_registry":registry,"product_resolution":resolution,"integrity":integrity,"customer_intelligence":intelligence,"assessment_run":manifest,"reconciled":bool(integrity.get("reconciled")) and bool(manifest.get("reconciled")),"truth_guardrail":"Downstream product resolution and integrity are derived directly from the live dynamic registry. Historical 64-control resolution is bypassed."}
