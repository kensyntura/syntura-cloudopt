from __future__ import annotations
import hashlib,json
from collections import Counter,defaultdict
from copy import deepcopy
from typing import Any,Dict
ALLOWED={"NOT_LICENSED","PERMISSION_REQUIRED","COLLECTOR_NOT_SUPPORTED","COLLECTOR_ERROR","API_NOT_AVAILABLE","CONFIGURATION_NOT_PRESENT","WORKLOAD_NOT_CONNECTED","NOT_APPLICABLE","EVIDENCE_NOT_COLLECTED"}
NON_PENALTY={"NOT_LICENSED","COLLECTOR_NOT_SUPPORTED","API_NOT_AVAILABLE","NOT_APPLICABLE"}
def norm(v):return str(v or "").strip().upper().replace(" ","_")
def product(row):
 ev=(row.get("evidence") or [{}])[0] if isinstance(row.get("evidence"),list) else {};return str((ev.get("value") or {}).get("product") or row.get("product_family") or "unknown").lower()
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,default=str).encode()
def explicit_reason(row):
 ev=(row.get("evidence") or [{}])[0] if row.get("evidence") else {};val=ev.get("value") or {}
 for v in (row.get("reason_code"),row.get("reason"),ev.get("reason"),val.get("reason")):
  n=norm(v)
  if n in ALLOWED:return n,"EXPLICIT_CONTROL_EVIDENCE"
 return None,None
def classify(row,ctx):
 r,b=explicit_reason(row)
 if r:return r,b
 p=product(row); cid=row.get("cloudopt_id") or row.get("control_id")
 per=(ctx.get("controls") or {}).get(cid,{})
 rr=norm(per.get("reason"))
 if rr in ALLOWED:return rr,"VERIFIED_CONTROL_CONTEXT"
 licenses={norm(x) for x in ctx.get("licenses",[])};permissions={norm(x) for x in ctx.get("permissions",[])};connected={str(x).lower() for x in ctx.get("connected_products",[])}
 required_license=row.get("required_license") or per.get("required_license");required_permission=row.get("required_permission") or per.get("required_permission")
 if required_license and licenses and norm(required_license) not in licenses:return "NOT_LICENSED","VERIFIED_LICENSE_CONTEXT"
 if required_permission and permissions and norm(required_permission) not in permissions:return "PERMISSION_REQUIRED","VERIFIED_PERMISSION_CONTEXT"
 if connected and p not in connected:return "WORKLOAD_NOT_CONNECTED","VERIFIED_CONNECTION_CONTEXT"
 support=(ctx.get("collector_support") or {}).get(p)
 if support is False:return "COLLECTOR_NOT_SUPPORTED","VERIFIED_COLLECTOR_CONTEXT"
 api=(ctx.get("api_availability") or {}).get(p)
 if api is False:return "API_NOT_AVAILABLE","VERIFIED_API_CONTEXT"
 return "EVIDENCE_NOT_COLLECTED","UNRESOLVED"
def close(r6,ctx):
 source=r6.get("controls") or [];out=[];reasons=Counter();products=Counter();basis=Counter();queue=defaultdict(list);evaluated=passed=failed=outscope=0
 for row in source:
  x=deepcopy(row);o=norm(x.get("outcome"));p=product(x)
  if o in {"PASS","FAIL"}:evaluated+=1;passed+=o=="PASS";failed+=o=="FAIL"
  if x.get("scope_state")=="OUT_OF_SCOPE":outscope+=1
  if o=="NOT_COLLECTED" and x.get("scope_state")!="OUT_OF_SCOPE":
   reason,why=classify(x,ctx);x["closure_reason"]=reason;x["closure_basis"]=why;x["coverage_penalty"]=reason not in NON_PENALTY;reasons[reason]+=1;basis[why]+=1
   if reason=="EVIDENCE_NOT_COLLECTED":products[p]+=1;queue[p].append({"control_id":x.get("cloudopt_id"),"domain":x.get("domain"),"title":x.get("title"),"evidence_state":((x.get("evidence") or [{}])[0].get("state") if x.get("evidence") else None)})
  out.append(x)
 in_scope=len(out)-outscope; unresolved=reasons["EVIDENCE_NOT_COLLECTED"];classified=sum(reasons.values())-unresolved;raw=round(100*evaluated/len(out),2) if out else 0;effective=round(100*evaluated/in_scope,2) if in_scope else 0;posture=round(100*passed/evaluated,2) if evaluated else None
 result={"release":"0.5.4-r7","assessment_id":r6.get("assessment_id"),"summary":{"catalogue":len(out),"evaluated":evaluated,"pass":passed,"fail":failed,"out_of_scope":outscope,"in_scope_population":in_scope,"closure_population":sum(reasons.values()),"classified_with_evidence":classified,"unresolved":unresolved,"raw_coverage":raw,"effective_in_scope_coverage":effective,"posture":posture,"closure_state":"OPEN" if unresolved else "CLOSED"},"reason_counts":dict(reasons),"classification_basis":dict(basis),"unresolved_by_product":dict(products),"closure_queue":dict(queue),"controls":out,"integrity":{"false_failures_added":0,"pass_fail_unchanged":True,"scope_unchanged":True,"rule":"No evidence, no classification. Unknown remains EVIDENCE_NOT_COLLECTED."}}
 result["integrity_sha256"]=hashlib.sha256(canon(result)).hexdigest();return result
