from __future__ import annotations
import json, hashlib
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

APP = Path(__file__).resolve().parents[2]
DATA = APP / "data"
CANONICAL = DATA / "azure_canonical_evidence" / "latest.json"
ASSESSMENT = DATA / "azure_assessment" / "latest.json"
OUT = DATA / "azure_intelligence"
LATEST = OUT / "latest.json"
HISTORY = OUT / "history"
REMEDIATION = OUT / "remediation.json"

def now(): return datetime.now(timezone.utc).isoformat()
def load(path: Path, default=None):
    if not path.exists(): return {} if default is None else default
    return json.loads(path.read_text(encoding="utf-8-sig"))
def save(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
def typ(r): return str(r.get("type") or "").lower()
def props(r): return r.get("properties") or {}
def rid(r): return str(r.get("resourceId") or r.get("resource_id") or r.get("id") or "")
def key(v): return hashlib.sha256(str(v).encode()).hexdigest()[:16]
SERVICE={
 "microsoft.web/sites":"Azure App Service","microsoft.web/serverfarms":"App Service Plan",
 "microsoft.sql/servers":"Azure SQL Server","microsoft.sql/servers/databases":"Azure SQL Database",
 "microsoft.cognitiveservices/accounts":"Azure AI / OpenAI","microsoft.botservice/botservices":"Azure Bot Service",
 "microsoft.insights/components":"Application Insights","microsoft.insights/actiongroups":"Azure Monitor Action Group",
 "microsoft.operationalinsights/workspaces":"Log Analytics Workspace","microsoft.operationsmanagement/solutions":"Microsoft Sentinel"
}

def _resources(c):
    rows=((c.get("inventory") or {}).get("resources") or (c.get("evidence") or {}).get("resources") or c.get("resources") or [])
    return (rows.get("resources") or []) if isinstance(rows,dict) else rows

def _friendly(r):
    return {"id":rid(r),"name":r.get("display_name") or r.get("name") or rid(r).split("/")[-1],"service":r.get("service_name") or SERVICE.get(typ(r),typ(r) or "Microsoft Azure"),"resource_group":r.get("resourceGroup") or r.get("resource_group") or "","subscription_id":r.get("subscriptionId") or ""}

def discover_workloads(c):
    rows=_resources(c); groups=defaultdict(list)
    for r in rows:
        tags={str(k).lower():str(v) for k,v in (r.get("tags") or {}).items()}
        workload=tags.get("workload") or tags.get("application") or tags.get("app") or tags.get("service")
        if not workload:
            rg=str(r.get("resourceGroup") or "Unassigned")
            workload=rg.replace("-rg","").replace("_rg","").replace("rg-","").strip() or "Unassigned"
        groups[workload].append(r)
    out=[]
    for name,items in sorted(groups.items()):
        sv=Counter(SERVICE.get(typ(x),typ(x) or "Other") for x in items)
        out.append({"workload_id":"WL-"+key(name),"name":name,"resource_count":len(items),"resource_groups":sorted({str(x.get('resourceGroup') or '') for x in items if x.get('resourceGroup')}),"services":dict(sv),"resources":[_friendly(x) for x in items],"criticality":"UNCLASSIFIED","criticality_source":"CUSTOMER_INPUT_REQUIRED"})
    return out

def _assessment_map(a): return {x.get("control_id"):x for x in a.get("results") or []}
def correlate(c,a,workloads):
    amap=_assessment_map(a); byid={r["id"].lower():w for w in workloads for r in w["resources"] if r.get("id")}
    specs=[
      ("SECURE_PUBLIC_APP","Protect publicly reachable application workloads","Security",["CO-AZ-SEC-003","CO-AZ-SEC-004","CO-AZ-SEC-001"]),
      ("SQL_RESILIENCE","Improve Azure SQL resilience and recovery posture","Reliability",["CO-AZ-DP-001","CO-AZ-REL-001"]),
      ("GOVERNANCE_HYGIENE","Close governance and policy gaps","Governance",["CO-AZ-GOV-001","CO-AZ-GOV-002","CO-AZ-GOV-003"]),
      ("OPERATIONS_VISIBILITY","Maintain monitoring and operational visibility","Operations",["CO-AZ-OPS-001"]),
      ("COST_OPTIMIZATION","Validate Azure optimization opportunities","Cost",["CO-AZ-COST-001"]),
    ]
    decisions=[]
    severity_rank={"CRITICAL":4,"HIGH":3,"MEDIUM":2,"LOW":1}
    for code,title,domain,controls in specs:
        rs=[amap[x] for x in controls if x in amap and amap[x].get("outcome") in {"FAIL","PARTIAL"}]
        if not rs: continue
        affected=[]
        for r in rs:
            for x in r.get("affected_objects") or []:
                fid=x.get("resource_id") or x.get("id") or ""; affected.append(x|{"workload_id":byid.get(str(fid).lower())})
        sev=max((r.get("severity","LOW") for r in rs),key=lambda x:severity_rank.get(x,0))
        corroboration=len({p.get("source") or r.get("control_id") for r in rs for p in (r.get("provenance") or [{}])})
        priority=min(100, severity_rank.get(sev,1)*20 + min(20,corroboration*5) + min(15,len(affected)*3))
        decisions.append({"decision_id":"DEC-"+key(code),"code":code,"title":title,"domain":domain,"severity":sev,"priority_score":priority,"confidence":min([r.get("confidence",0) for r in rs] or [0]),"control_ids":[r.get("control_id") for r in rs],"correlated_signals":len(rs),"affected_resources":affected,"status":"OPEN","why_it_matters":"CloudOpt consolidated overlapping Azure evidence into one customer action.","recommended_action":rs[0].get("remediation",{}).get("summary") or "Review the correlated evidence and implement an approved remediation plan.","verification":rs[0].get("verification",{}).get("method") or "Recollect evidence and rerun the assessment."})
    return sorted(decisions,key=lambda x:(-x["priority_score"],x["title"]))

def cost_intelligence(c):
    a=c.get("advisor") or {}; rows=a.get("recommendations") or a.get("records") or []
    active=[x for x in rows if str(props(x).get("recommendationStatus") or x.get("status") or "").upper() in {"NEW","ACTIVE"}]
    cost=[x for x in active if str(props(x).get("category") or x.get("category") or "").upper()=="COST"]
    vals=[]
    for x in cost:
        p=props(x); amount=p.get("annualSavingsAmount") or p.get("savingsAmount")
        if isinstance(amount,(int,float)): vals.append(float(amount))
    return {"active_cost_recommendations":len(cost),"provider_estimated_annual_savings":round(sum(vals),2) if vals else None,"cloudopt_verified_annual_savings":None,"currency":None,"classification":"REQUIRES_VALIDATION" if cost else "NO_ACTIVE_COST_RECOMMENDATIONS","guardrail":"CloudOpt never presents provider estimates as verified savings."}

def remediation_plans(decisions):
    old=load(REMEDIATION,{"plans":[]}); states={p["decision_id"]:p for p in old.get("plans",[])}; plans=[]
    for d in decisions:
        p=states.get(d["decision_id"],{})
        plans.append({"decision_id":d["decision_id"],"title":d["title"],"mode":"GUIDED_MANUAL","approval_state":p.get("approval_state","NOT_REQUESTED"),"execution_state":p.get("execution_state","NOT_STARTED"),"rollback_required":True,"customer_approval_required":True,"steps":[d["recommended_action"],d["verification"]],"updated_at":p.get("updated_at")})
    save(REMEDIATION,{"plans":plans}); return plans

def build():
    c=load(CANONICAL); a=load(ASSESSMENT)
    if not c: raise RuntimeError("Canonical Azure evidence is missing")
    if not a: raise RuntimeError("CloudOpt Azure assessment is missing")
    workloads=discover_workloads(c); decisions=correlate(c,a,workloads); cost=cost_intelligence(c); scores=a.get("scores") or {}
    result={"release":"CloudOpt Azure 0.7.0","generated_at":now(),"assessment_id":a.get("assessment_id"),"evidence":{"coverage":scores.get("evidence_coverage"),"confidence":scores.get("confidence"),"reconciled":scores.get("reconciled"),"canonical_release":c.get("release")},"executive":{"posture":scores.get("posture"),"evidence_coverage":scores.get("evidence_coverage"),"workloads":len(workloads),"resources":sum(x["resource_count"] for x in workloads),"priorities":len(decisions),"critical_priorities":sum(1 for x in decisions if x["severity"]=="CRITICAL"),"high_priorities":sum(1 for x in decisions if x["severity"]=="HIGH")},"workloads":workloads,"decisions":decisions,"cost":cost,"remediation":remediation_plans(decisions),"history":{},"production_gate":{}}
    OUT.mkdir(parents=True,exist_ok=True); HISTORY.mkdir(parents=True,exist_ok=True); save(LATEST,result); save(HISTORY/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+".json"),result)
    files=sorted(HISTORY.glob("*.json")); result["history"]={"snapshot_count":len(files),"latest":result["generated_at"]}; save(LATEST,result); return result

def production_gate():
    r=build(); ev=r["evidence"]; checks={"coverage_at_least_90":num(ev.get("coverage"))>=90,"evidence_reconciled":ev.get("reconciled") is True,"workloads_discovered":r["executive"]["workloads"]>0,"decisions_deduplicated":len({x["decision_id"] for x in r["decisions"]})==len(r["decisions"]),"cost_estimates_not_verified":r["cost"]["cloudopt_verified_annual_savings"] is None,"remediation_approval_first":all(x["customer_approval_required"] for x in r["remediation"])}
    gate={"state":"PASS" if all(checks.values()) else "FAIL","checks":checks,"checked_at":now()}; r["production_gate"]=gate; save(LATEST,r); return r

def num(v):
    try:return float(v or 0)
    except:return 0.0


