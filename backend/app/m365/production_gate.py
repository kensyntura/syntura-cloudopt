from __future__ import annotations
import json
from pathlib import Path
from typing import Any

AD_PREFIX="CO-M365-GOV-AD-"
AZDO_PREFIX="CO-M365-GOV-AZDO-"
SEMANTIC={
 "CO-M365-DEF-MT-1087":"COLLECTION_ERROR",
 "CO-M365-COP-MT-1113":"API_NOT_AVAILABLE",
 "CO-M365-COP-MT-1114":"API_NOT_AVAILABLE",
 "CO-M365-COP-MT-1116":"API_NOT_AVAILABLE",
 "CO-M365-COP-MT-1119":"API_NOT_AVAILABLE",
 "CO-M365-ID-MT-1181":"PREREQUISITE_REQUIRED",
 "CO-M365-EXO-CISA-MS-EXO-4-2":"MANUAL_EVIDENCE_REQUIRED",
}
INTUNE_CAPABILITY={
 "CO-M365-END-MT-1092":"APPLE_APNS",
 "CO-M365-END-MT-1093":"APPLE_ADE",
 "CO-M365-END-MT-1094":"APPLE_VPP",
 "CO-M365-END-MT-1095":"ANDROID_ENTERPRISE",
 "CO-M365-END-MT-1097":"INTUNE_CERT_CONNECTOR",
 "CO-M365-END-MT-1102":"WINDOWS_FEATURE_UPDATE",
}
IDENTITY={
 "CO-M365-ID-CISA-MS-AAD-5-4":"EVIDENCE_NOT_COLLECTED",
 "CO-M365-ID-EIDSCA-CP01":"DUPLICATE_EVIDENCE_MAPPING_REVIEW",
 "CO-M365-ID-MT-1021":"EVIDENCE_NOT_COLLECTED",
 "CO-M365-ID-MT-1049":"EVIDENCE_NOT_COLLECTED",
}

def classify(row:dict[str,Any])->dict[str,Any]:
 cid=str(row.get("cloudopt_id") or "")
 if cid.startswith(AD_PREFIX): return {"scope_state":"OUT_OF_SCOPE_PROVIDER","required_provider":"ACTIVE_DIRECTORY","reason":"Requires on-premises Active Directory evidence."}
 if cid.startswith(AZDO_PREFIX): return {"scope_state":"OUT_OF_SCOPE_PROVIDER","required_provider":"AZURE_DEVOPS","reason":"Requires an authorized Azure DevOps organization connection."}
 if str(row.get("domain"))=="SharePoint & OneDrive" and str(row.get("outcome")).upper()=="ERROR": return {"scope_state":"IN_SCOPE","semantic":"COLLECTION_ERROR","reason":"Upstream SharePoint governance test returned ERROR without preserved detail."}
 if cid in SEMANTIC:return {"scope_state":"IN_SCOPE","semantic":SEMANTIC[cid],"reason":"Production-gate semantic classification from verified control context."}
 if cid in INTUNE_CAPABILITY:return {"scope_state":"IN_SCOPE","semantic":"CAPABILITY_APPLICABILITY_REQUIRED","capability":INTUNE_CAPABILITY[cid],"reason":"Must verify the corresponding Intune platform/capability is configured before NOT_APPLICABLE can be assigned."}
 if cid in IDENTITY:return {"scope_state":"IN_SCOPE","semantic":IDENTITY[cid],"reason":"Needs direct tenant evidence or duplicate-evidence reconciliation before closure."}
 return {"scope_state":"IN_SCOPE","semantic":"UNEXPLAINED","reason":"No production semantic classification exists yet."}

def evaluate(publication:dict[str,Any]):
 rows=publication.get("controls") or publication.get("results") or []
 out=[];high_total=high_evaluated=0;in_scope_total=in_scope_eval=0
 for r in rows:
  c=classify(r);sev=str(r.get("severity") or "").upper();outcome=str(r.get("outcome") or "").upper();evaluated=outcome in {"PASS","FAIL"}
  if c["scope_state"]!="OUT_OF_SCOPE_PROVIDER":
   in_scope_total+=1;in_scope_eval+=int(evaluated)
   if sev in {"HIGH","CRITICAL"}:high_total+=1;high_evaluated+=int(evaluated)
  if not evaluated:out.append({"cloudopt_id":r.get("cloudopt_id"),"severity":r.get("severity"),"domain":r.get("domain"),"title":r.get("title"),"outcome":outcome,**c})
 unexplained_critical=[x for x in out if str(x.get("severity")).upper() in {"HIGH","CRITICAL"} and x.get("scope_state")!="OUT_OF_SCOPE_PROVIDER" and x.get("semantic") in {"UNEXPLAINED","EVIDENCE_NOT_COLLECTED","DUPLICATE_EVIDENCE_MAPPING_REVIEW","CAPABILITY_APPLICABILITY_REQUIRED"}]
 critical_cov=round(100*high_evaluated/high_total,2) if high_total else 100
 eff=round(100*in_scope_eval/in_scope_total,2) if in_scope_total else 0
 gates={"sharepoint_semantics":not any(x.get("domain")=="SharePoint & OneDrive" and x.get("semantic")=="UNEXPLAINED" for x in out),"critical_evidence_90":critical_cov>=90,"unexplained_critical_zero":len(unexplained_critical)==0}
 return {"assessment_id":publication.get("assessment_id"),"catalogue":len(rows),"provider_out_of_scope":sum(1 for x in out if x.get("scope_state")=="OUT_OF_SCOPE_PROVIDER"),"in_scope_population":in_scope_total,"evaluated":in_scope_eval,"effective_coverage":eff,"critical_high_total":high_total,"critical_high_evaluated":high_evaluated,"critical_high_coverage":critical_cov,"unexplained_critical_count":len(unexplained_critical),"unexplained_critical":unexplained_critical,"limitations":out,"gates":gates,"production_ready":all(gates.values())}
