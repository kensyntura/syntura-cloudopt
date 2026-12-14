from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
from fastapi import HTTPException
from app.azure_provider.collector import LATEST
SERVICE_NAMES={"microsoft.web/sites":"Azure App Service","microsoft.web/serverfarms":"App Service Plan","microsoft.sql/servers":"Azure SQL Server","microsoft.sql/servers/databases":"Azure SQL Database","microsoft.cognitiveservices/accounts":"Azure AI / OpenAI","microsoft.botservice/botservices":"Azure Bot Service","microsoft.insights/components":"Application Insights","microsoft.insights/actiongroups":"Azure Monitor Action Group","microsoft.operationalinsights/workspaces":"Log Analytics Workspace","microsoft.operationsmanagement/solutions":"Microsoft Sentinel Solution"}
TAGGABLE={"microsoft.web/sites","microsoft.web/serverfarms","microsoft.sql/servers","microsoft.sql/servers/databases","microsoft.cognitiveservices/accounts","microsoft.botservice/botservices","microsoft.insights/components","microsoft.operationalinsights/workspaces"}
def _p(x): return x.get("properties") or {}
def _t(x): return str(x.get("type") or "").lower()
def _rid_candidates(x):
 p=_p(x); rd=p.get("resourceDetails") or {}; add=p.get("additionalData") or {}
 out=[]
 for v in (x.get("resourceId"),p.get("resourceId"),rd.get("id"),rd.get("Id"),rd.get("ResourceId"),p.get("impactedValue"),add.get("resourceId"),x.get("id")):
  if isinstance(v,str) and v.startswith("/subscriptions/") and v not in out: out.append(v)
 return out

def _evidence_id(x): return str(x.get("id") or "")

def _strip_provider_record(rid):
 low=rid.lower()
 for marker in ('/providers/microsoft.advisor/recommendations/','/providers/microsoft.security/assessments/'):
  if marker in low: return rid[:low.index(marker)]
 return rid

def _is_subscription_id(rid):
 parts=[z for z in str(rid).split('/') if z]
 return len(parts)==2 and parts[0].lower()=='subscriptions'

def _assessment_title(x):
 p=_p(x); md=p.get('metadata') or {}; sd=p.get('shortDescription') or {}
 for v in (md.get('displayName'),md.get('assessmentType'),sd.get('problem'),p.get('displayName'),p.get('recommendationName')):
  if isinstance(v,str) and v.strip(): return v.strip()
 return ''

def _fallback_name(rid):
 parts=[z for z in str(rid).split('/') if z]
 return parts[-1] if parts else 'Azure evidence record'

def _summary(x,resources,subs):
 evidence_id=_evidence_id(x); candidates=_rid_candidates(x)
 resolved=None; target=''
 for cand in candidates:
  stripped=_strip_provider_record(cand)
  if stripped.lower() in resources:
   target=stripped; resolved=resources[stripped.lower()]; break
  if not _is_subscription_id(stripped) and not target: target=stripped
 if not target and candidates: target=_strip_provider_record(candidates[0])
 p=_p(x); title=_assessment_title(x)
 if resolved:
  rt=_t(resolved); name=str(resolved.get('name') or _fallback_name(target)); rg=str(resolved.get('resourceGroup') or ''); sid=str(resolved.get('subscriptionId') or '')
 elif _is_subscription_id(target):
  rt='microsoft.resources/subscriptions'; sid=target.split('/')[2] if len(target.split('/'))>2 else str(x.get('subscriptionId') or p.get('subscriptionId') or ''); name='Subscription-level security recommendation'; rg=''; title=title or 'Review the Microsoft Defender for Cloud recommendation in the Azure portal'
 else:
  rt=str(p.get('resourceType') or x.get('type') or '').lower()
  if rt=='microsoft.security/assessments': rt='microsoft defender for cloud'
  name=_fallback_name(target or evidence_id); rg=str(x.get('resourceGroup') or p.get('resourceGroup') or ''); sid=str(x.get('subscriptionId') or p.get('subscriptionId') or '')
 if 'microsoft.security/assessments' in str(x.get('type') or '').lower() or '/microsoft.security/assessments/' in evidence_id.lower():
  service='Microsoft Defender for Cloud'; name=(name if resolved else (subs.get(sid) if _is_subscription_id(target) else 'Security recommendation')) or 'Security recommendation'
 elif '/microsoft.advisor/recommendations/' in evidence_id.lower(): service=SERVICE_NAMES.get(rt,rt or 'Microsoft Azure')
 else: service=SERVICE_NAMES.get(rt,rt or 'Microsoft Azure')
 return {'display_name':name,'service_name':service,'resource_group':rg,'subscription_name':subs.get(sid,sid or 'Selected subscription'),'resource_id':target,'technical_id':evidence_id,'recommendation_title':title,'severity':str((p.get('metadata') or {}).get('severity') or p.get('severity') or '')}

def build_raw(canonical_path=None):
 path=Path(canonical_path) if canonical_path else LATEST
 if not path.exists(): raise HTTPException(409,"Azure canonical evidence is missing.")
 d=json.loads(path.read_text(encoding="utf-8-sig")); missing=[n for n in ("governance","advisor","defender") if not isinstance(d.get(n),dict)]
 if missing: raise HTTPException(409,"Azure canonical evidence is incomplete: "+", ".join(missing))
 rows=((d.get("inventory") or {}).get("resources") or (d.get("evidence") or {}).get("resources") or d.get("resources") or [])
 if isinstance(rows,dict): rows=rows.get("resources") or []
 resources={str(r.get("id") or "").lower():r for r in rows if r.get("id")}; subs={str(s.get("subscription_id") or s.get("subscriptionId") or ""):str(s.get("name") or s.get("displayName") or "") for s in (d.get("subscriptions") or [])}
 g=d.get("governance") or {}; a=d.get("advisor") or {}; f=d.get("defender") or {}; upstream={}
 def put(cid,source,collector,records,obj):
  friendly=[_summary(r,resources,subs) for r in records]; prov=[]
  for raw,fr in zip(records[:200],friendly[:200]): prov.append({**fr,"source_record":raw.get("id"),"technical_id":raw.get("id"),"collected_at":d.get("collected_at")})
  upstream[cid]={"source":source,"collector":collector,"state":"COLLECTED","observed":friendly,"object_type":obj,"confidence":100,"reason":None,"provenance":prov}
 states=g.get("policy_states") or []; non=[x for x in states if str(x.get("complianceState") or _p(x).get("complianceState") or "").upper()=="NONCOMPLIANT"]
 put("CO-AZ-GOV-001","Azure Policy","cloudopt-azure-governance",non,"policy_state"); put("CO-AZ-GOV-002","Azure Policy","cloudopt-azure-governance",g.get("policy_exemptions") or [],"policy_exemption")
 recs=a.get("recommendations") or a.get("records") or []; active=[x for x in recs if str(_p(x).get("recommendationStatus") or x.get("status") or "").upper() in {"NEW","ACTIVE"}]
 put("CO-AZ-REL-001","Azure Advisor","cloudopt-azure-advisor",[x for x in active if str(_p(x).get("category") or x.get("category") or "").upper().replace("_","")=="HIGHAVAILABILITY"],"advisor_recommendation")
 put("CO-AZ-COST-001","Azure Advisor","cloudopt-azure-advisor",[x for x in active if str(_p(x).get("category") or x.get("category") or "").upper()=="COST"],"advisor_recommendation")
 assessments=f.get("assessments") or []; unhealthy=[x for x in assessments if str((_p(x).get("status") or {}).get("code") or x.get("status") or "").upper()=="UNHEALTHY"]
 put("CO-AZ-SEC-001","Microsoft Defender for Cloud","cloudopt-azure-defender",[x for x in unhealthy if str((_p(x).get("metadata") or {}).get("severity") or x.get("severity") or "").upper()=="HIGH"],"defender_assessment")
 alerts=f.get("alerts") or []; put("CO-AZ-SEC-002","Microsoft Defender for Cloud","cloudopt-azure-defender",[x for x in alerts if str(_p(x).get("status") or x.get("status") or "").upper() not in {"RESOLVED","DISMISSED","CLOSED"}],"defender_alert")
 put("CO-AZ-SEC-003","Azure Resource Graph","cloudopt-azure-inventory",[r for r in rows if str(_p(r).get("publicNetworkAccess") or "").upper()=="ENABLED"],"azure_resource")
 web=[r for r in rows if _t(r)=="microsoft.web/sites"]; put("CO-AZ-SEC-004","Azure Resource Graph","cloudopt-azure-inventory",[r for r in web if not r.get("identity")],"microsoft.web/sites")
 put("CO-AZ-OPS-001","Azure Resource Graph","cloudopt-azure-inventory",[r for r in rows if _t(r) in {"microsoft.insights/components","microsoft.operationalinsights/workspaces"}],"monitoring_resource")
 sql=[r for r in rows if _t(r)=="microsoft.sql/servers/databases" and str(r.get("name") or "").lower()!="master"]; put("CO-AZ-DP-001","Azure Resource Graph","cloudopt-azure-inventory",[r for r in sql if not bool(_p(r).get("zoneRedundant"))],"microsoft.sql/servers/databases")
 tag_scope=[r for r in rows if _t(r) in TAGGABLE and not (_t(r)=="microsoft.sql/servers/databases" and str(r.get("name") or "").lower()=="master")]
 put("CO-AZ-GOV-003","Azure Resource Graph","cloudopt-azure-inventory",[r for r in tag_scope if not (r.get("tags") or {})],"azure_resource")
 return {"context":{"provider":"azure","services":sorted({_t(r) for r in rows if _t(r)}),"canonical_release":d.get("release")},"upstream_evidence":upstream,"adapter":{"release":"CloudOpt 0.6.1-D","generated_at":datetime.now(timezone.utc).isoformat(),"tag_scope_count":len(tag_scope),"customer_friendly_evidence":True}}
