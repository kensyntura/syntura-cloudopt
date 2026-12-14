from __future__ import annotations
from collections import Counter,defaultdict
from typing import Any,Dict
GAPS={"NOT_APPLICABLE","NOT_LICENSED","PERMISSION_REQUIRED","COLLECTOR_NOT_SUPPORTED","COLLECTOR_ERROR","API_NOT_AVAILABLE","CONFIGURATION_NOT_PRESENT","EVIDENCE_NOT_COLLECTED","WORKLOAD_NOT_CONNECTED"}
def out(r):return str(r.get("outcome") or r.get("status") or "NOT_COLLECTED").upper()
def reason(r):
 x=str(r.get("reason_code") or r.get("reason") or "").upper().replace(" ","_")
 return x if x in GAPS else "NOT_APPLICABLE" if out(r)=="NOT_APPLICABLE" else "EVIDENCE_NOT_COLLECTED" if out(r)=="NOT_COLLECTED" else None
def build(snapshot:Dict[str,Any],source_type:str,lic=None):
 rows=snapshot.get("results") or []
 s=snapshot.get("summary") or {}
 controls=int(s.get("controls",len(rows)) or len(rows));na=int(s.get("not_applicable",0) or 0);app=int(s.get("applicable",controls-na) or controls-na)
 ev=int(s.get("evaluated",sum(out(r) in {"PASS","FAIL"} for r in rows)) or 0);pa=int(s.get("pass",sum(out(r)=="PASS" for r in rows)) or 0);fa=int(s.get("fail",sum(out(r)=="FAIL" for r in rows)) or 0);nc=int(s.get("not_collected",max(0,app-ev)) or 0)
 posture=s.get("posture",round(100*pa/ev,2) if ev else None);coverage=s.get("evidence_coverage",round(100*ev/app,2) if app else 0)
 gaps=Counter()
 if rows:
  for r in rows:
   q=reason(r)
   if q:gaps[q]+=1
 else:gaps["EVIDENCE_NOT_COLLECTED"]=nc
 grouped=defaultdict(list)
 for r in rows:grouped[str(r.get("domain") or r.get("workload") or "Unclassified")].append(r)
 domains=[]
 for name,xs in sorted(grouped.items()):
  a=[r for r in xs if out(r)!="NOT_APPLICABLE"];e=[r for r in a if out(r) in {"PASS","FAIL"}];p=sum(out(r)=="PASS" for r in e);cov=100*len(e)/len(a) if a else 0;pos=100*p/len(e) if e else None
  domains.append({"domain":name,"posture":round(pos,2) if pos is not None else None,"evidence_coverage":round(cov,2),"display_posture":f"{pos:.2f}%" if pos is not None else "NOT ASSESSED","status":"NOT_ASSESSED" if pos is None else "HEALTHY" if pos>=80 else "ATTENTION" if pos>=50 else "HIGH_RISK"})
 detailed=bool(rows)
 cop={"status":"REQUIRES_DETAILED_RESULTS" if not detailed else "PARTIALLY_ASSESSED","display_overall":"DETAILED RESULTS REQUIRED" if not detailed else "PARTIALLY ASSESSED","evidence_coverage":coverage,"domains":[],"blockers":["Canonical control-level results are not present in the published assessment"] if not detailed else [],"method":"Copilot readiness is withheld until the same published assessment includes domain-level control results."}
 licensing=lic or {};skus=licensing.get("skus",[])
 return {"release":"0.5.4-r3","source":{"type":source_type,"assessment_id":snapshot.get("assessment_id") or snapshot.get("id"),"completed_at":snapshot.get("completed_at"),"file":snapshot.get("source_file") or snapshot.get("_source_file"),"message":"All headline intelligence is derived from the latest completed assessment. Older control detail is never mixed into a newer publication."},"assessment":{"controls":controls,"applicable":app,"evaluated":ev,"pass":pa,"fail":fa,"not_collected":nc,"not_applicable":na,"posture":posture,"evidence_coverage":coverage},"evidence":{"applicable":app,"collected":ev,"coverage":coverage,"gaps":dict(gaps),"false_coverage_penalties":0,"classification_state":"DETAILED" if detailed else "AGGREGATE_ONLY"},"domains":domains,"copilot":cop,"licensing_finops":{"state":"COLLECTED" if skus else "NOT_COLLECTED","totals":{"purchased":sum(int(x.get("purchased",0)) for x in skus),"assigned":sum(int(x.get("assigned",0)) for x in skus),"unassigned":sum(max(0,int(x.get("purchased",0))-int(x.get("assigned",0))) for x in skus),"optimization_candidates":sum(int(x.get("safe_optimization_candidates",0)) for x in skus)},"skus":skus,"message":"No savings inferred" if not skus else "Recommendations require dependency validation"}}
