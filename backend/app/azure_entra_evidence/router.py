from __future__ import annotations
import json, os, subprocess, urllib.request, urllib.error, urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router=APIRouter(prefix="/api/azure/entra-evidence",tags=["azure-entra-evidence"])
BACKEND=Path(__file__).resolve().parents[2]
DATA=BACKEND/"data"; CLOSURE=DATA/"azure_evidence_closure"/"latest.json"; LATEST=DATA/"azure_entra_evidence"/"latest.json"
GRAPH="https://graph.microsoft.com"
RELEASE="CloudOpt Azure 1.0 Evidence Closure: Entra Acquisition + Native Evaluation"
PERMISSION_MAP={
 "conditional_access":["Policy.Read.All"],
 "users":["User.Read.All"],
 "service_principals":["Application.Read.All"],
 "directory_roles":["RoleManagement.Read.Directory"],
 "credential_metadata":["Application.Read.All"]}
class CollectRequest(BaseModel):
 customer_id:str="syntura"; environment_id:str="production"; tenant_id:str|None=None

def now(): return datetime.now(timezone.utc).isoformat()
def read(p,default=None):
 if not p.exists(): return {} if default is None else default
 return json.loads(p.read_text(encoding="utf-8-sig"))
def write(p,v): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding="utf-8")
def token_env(): return os.getenv("CLOUDOPT_GRAPH_ACCESS_TOKEN")
def token_cli():
 try:
  exe="az.cmd" if os.name=="nt" else "az"
  p=subprocess.run([exe,"account","get-access-token","--resource-type","ms-graph","--query","accessToken","-o","tsv"],capture_output=True,text=True,timeout=30)
  return p.stdout.strip() if p.returncode==0 else None
 except Exception:return None
def token_client_credentials(tenant):
 cid=os.getenv("CLOUDOPT_ENTRA_CLIENT_ID"); secret=os.getenv("CLOUDOPT_ENTRA_CLIENT_SECRET")
 if not (tenant and cid and secret): return None
 body=urllib.parse.urlencode({"client_id":cid,"client_secret":secret,"scope":"https://graph.microsoft.com/.default","grant_type":"client_credentials"}).encode()
 req=urllib.request.Request(f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",data=body,headers={"Content-Type":"application/x-www-form-urlencoded"})
 try:return json.loads(urllib.request.urlopen(req,timeout=30).read()).get("access_token")
 except Exception:return None
def acquire_token(tenant):
 for mode,fn in [("environment",token_env),("azure_cli",token_cli),("client_credentials",lambda:token_client_credentials(tenant))]:
  t=fn()
  if t:return t,mode
 raise HTTPException(409,"No Microsoft Graph token. Set CLOUDOPT_GRAPH_ACCESS_TOKEN, sign in with Azure CLI, or provide CLOUDOPT_ENTRA_CLIENT_SECRET for the configured client ID.")
def graph(token,path):
 url=path if path.startswith("http") else GRAPH+path; rows=[]
 while url:
  req=urllib.request.Request(url,headers={"Authorization":"Bearer "+token,"Accept":"application/json"})
  try:
   data=json.loads(urllib.request.urlopen(req,timeout=60).read())
  except urllib.error.HTTPError as e:
   body=e.read().decode(errors="replace"); code="PERMISSION_REQUIRED" if e.code in (401,403) else "ERROR"
   return {"state":code,"records":0,"data":[],"http_status":e.code,"error":body[:1000]}
  if isinstance(data,dict) and "value" in data: rows+=data.get("value") or []; url=data.get("@odata.nextLink")
  else:return {"state":"COLLECTED","records":1,"data":data,"http_status":200,"error":None}
 return {"state":"COLLECTED","records":len(rows),"data":rows,"http_status":200,"error":None}
def collect(req:CollectRequest):
 token,auth=acquire_token(req.tenant_id or os.getenv("CLOUDOPT_ENTRA_TENANT_MODE"))
 endpoints={
  "conditional_access": "/v1.0/identity/conditionalAccess/policies?$select=id,displayName,state,createdDateTime,modifiedDateTime,conditions,grantControls,sessionControls",
  "users": "/v1.0/users?$select=id,userPrincipalName,accountEnabled,userType,createdDateTime,lastPasswordChangeDateTime,passwordPolicies",
  "service_principals": "/v1.0/servicePrincipals?$select=id,displayName,appId,servicePrincipalType,accountEnabled,passwordCredentials,keyCredentials",
  "directory_roles": "/v1.0/roleManagement/directory/roleAssignments?$select=id,principalId,roleDefinitionId,directoryScopeId",
  "role_definitions":"/v1.0/roleManagement/directory/roleDefinitions?$select=id,displayName,isPrivileged,templateId"}
 datasets={k:graph(token,v) for k,v in endpoints.items()}
 states=[x["state"] for x in datasets.values()]; state="COLLECTED" if all(x=="COLLECTED" for x in states) else ("PERMISSION_REQUIRED" if "PERMISSION_REQUIRED" in states else "PARTIAL")
 records=sum(x.get("records",0) for x in datasets.values())
 doc={"release":RELEASE,"contract":"cloudopt.azure.entra-evidence.v1","customer_id":req.customer_id,"environment_id":req.environment_id,"tenant_id":req.tenant_id or os.getenv("CLOUDOPT_ENTRA_TENANT_MODE"),"collected_at":now(),"state":state,"records":records,"authentication":auth,"required_permissions":PERMISSION_MAP,"datasets":datasets,"truth_guardrail":"Permission failures remain PERMISSION_REQUIRED. Missing evidence never becomes FAIL. Tokens and secrets are never persisted."}
 write(LATEST,doc)
 closure=read(CLOSURE,{"domains":[]}); domains=[d for d in closure.get("domains") or [] if str(d.get("name") or "").lower()!="entra"]
 domains.append({"name":"Entra","state":state,"records":records,"data":doc,"error":None if state=="COLLECTED" else "One or more Microsoft Graph datasets were unavailable.","collected_at":doc["collected_at"]})
 closure["domains"]=domains; closure["collected_at"]=now(); write(CLOSURE,closure)
 return doc
@router.post("/collect")
def api_collect(req:CollectRequest): return collect(req)
@router.get("/latest")
def latest():
 if not LATEST.exists(): raise HTTPException(404,"No Entra evidence collection exists.")
 return read(LATEST)
@router.get("/status")
def status():
 d=read(LATEST,{})
 return {"release":RELEASE,"available":bool(d),"state":d.get("state","NOT_COLLECTED"),"records":d.get("records",0),"collected_at":d.get("collected_at")}

