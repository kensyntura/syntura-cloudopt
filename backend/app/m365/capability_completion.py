from __future__ import annotations
from collections import defaultdict
from typing import Any

TARGETS = {"intune", "defender", "copilot-studio", "sharepoint", "exchange", "microsoft-365"}

def _p(row: dict[str, Any]) -> str:
    if row.get("product_family"): return str(row["product_family"]).lower()
    ev=(row.get("evidence") or [{}])[0] if row.get("evidence") else {}
    return str((ev.get("value") or {}).get("product") or "microsoft-365").lower()

def _sev(row): return str(row.get("severity") or "medium").upper()

def build_capabilities(trust: dict[str,Any], publication: dict[str,Any], pricing: dict[str,Any] | None=None):
    pricing=pricing or {}
    controls=publication.get("controls") or []
    grouped=defaultdict(lambda:{"total":0,"pass":0,"fail":0,"gaps":0,"critical_gaps":0})
    for row in controls:
        product=_p(row)
        if product not in TARGETS: continue
        g=grouped[product]; g["total"]+=1
        outcome=str(row.get("outcome") or "NOT_COLLECTED").upper()
        if outcome=="PASS": g["pass"]+=1
        elif outcome=="FAIL": g["fail"]+=1
        else:
            g["gaps"]+=1
            if _sev(row) in {"HIGH","CRITICAL"}: g["critical_gaps"]+=1
    for g in grouped.values():
        evaluated=g["pass"]+g["fail"];g["evaluated"]=evaluated;g["coverage"]=round(100*evaluated/g["total"],2) if g["total"] else 0
        g["posture"]=round(100*g["pass"]/evaluated,2) if evaluated else None
    intune=grouped["intune"];defender=grouped["defender"]
    # Readiness is an evidence-based composite. Unknown evidence lowers readiness; it is never interpreted as FAIL.
    readiness_inputs={
        "identity": trust.get("workloads",{}).get("entra",{}).get("coverage",0),
        "endpoint": trust.get("workloads",{}).get("intune",{}).get("coverage",0),
        "defender": trust.get("workloads",{}).get("defender",{}).get("coverage",0),
        "purview": trust.get("workloads",{}).get("purview",{}).get("coverage",0),
        "sharepoint": trust.get("workloads",{}).get("sharepoint",{}).get("coverage",0),
        "teams": trust.get("workloads",{}).get("teams",{}).get("coverage",0),
    }
    weights={"identity":.20,"endpoint":.15,"defender":.15,"purview":.20,"sharepoint":.20,"teams":.10}
    readiness=round(sum(readiness_inputs[k]*weights[k] for k in weights),2)
    blockers=[k for k,v in readiness_inputs.items() if v<90]
    return {
        "release":"0.5.4-r12",
        "assessment_id":trust.get("assessment_id"),
        "production_gate":{"effective_evidence_target":90,"critical_evidence_target":90,"current_effective":trust.get("effective_coverage"),"current_critical":trust.get("critical_evidence_coverage"),"state":trust.get("publication_state")},
        "endpoint_intune":{"coverage":intune.get("coverage",0),"posture":intune.get("posture"),"evaluated":intune.get("evaluated",0),"total":intune.get("total",0),"gaps":intune.get("gaps",0),"critical_gaps":intune.get("critical_gaps",0),"capabilities":["Device inventory","Compliance","Configuration profiles","Security baselines","Endpoint security","Stale/unmanaged devices","Encryption","Update posture","Autopilot readiness","Defender integration"]},
        "defender":{"coverage":defender.get("coverage",0),"posture":defender.get("posture"),"evaluated":defender.get("evaluated",0),"total":defender.get("total",0),"gaps":defender.get("gaps",0),"critical_gaps":defender.get("critical_gaps",0),"products":["Defender for Office 365","Defender for Endpoint","Defender for Identity","Defender for Cloud Apps","Defender XDR","App Governance"]},
        "copilot_readiness":{"score":readiness,"state":"READY" if readiness>=90 and not blockers else "PARTIAL","inputs":readiness_inputs,"blockers":blockers,"principle":"Readiness is reduced by unavailable evidence; missing evidence is never assumed secure."},
        "licensing_finops":{"state":"AWAITING_LIVE_DATA","currency":pricing.get("currency","USD"),"pricing_source":pricing.get("source"),"pricing_configured":bool(pricing.get("skus")),"opportunity_count":0,"annual_savings":None,"guardrail":"No savings are inferred until live SKU assignments, usage evidence, and an explicit price catalogue are available.","collectors":["subscribedSkus","license assignments","service plans","M365 usage reports","Copilot usage reports"],"recommendations":[]},
        "workload_metrics":dict(grouped),
    }
