from __future__ import annotations
import json,os,subprocess
from datetime import datetime,timezone
from pathlib import Path
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel
router=APIRouter(prefix='/api/azure/rbac-native',tags=['azure-rbac-native'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';CANON=DATA/'azure_canonical_evidence'/'latest.json';CLOSURE=DATA/'azure_evidence_closure'/'latest.json';LATEST=DATA/'azure_rbac_native'/'latest.json';RELEASE='CloudOpt Azure 1.0 RBAC Native v1.1 - Assignment Collection Fix'
PRIV={'owner','user access administrator'}
class Req(BaseModel):customer_id:str='syntura';environment_id:str='production';timeout_seconds:int=30
def now():return datetime.now(timezone.utc).isoformat()
def read(p,d=None):
 if not p.exists():return {} if d is None else d
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def az(args,timeout):
 exe='az.cmd' if os.name=='nt' else 'az'
 try:p=subprocess.run([exe,*args],capture_output=True,text=True,timeout=timeout,shell=False)
 except subprocess.TimeoutExpired:return None,'TIMEOUT','Azure CLI command timed out.'
 if p.returncode:
  e=(p.stderr or p.stdout).strip();lo=e.lower();st='PERMISSION_REQUIRED' if any(x in lo for x in ('authorizationfailed','forbidden','permission')) else 'CLI_INVOCATION_ERROR' if 'was unexpected at this time' in lo else 'ERROR';return None,st,e[:1500]
 try:return json.loads(p.stdout),'COLLECTED',None
 except Exception:return None,'ERROR','Azure CLI returned non-JSON output.'
def subids(c):
 out=[]
 for x in c.get('subscriptions') or []:
  sid=x if isinstance(x,str) else (x.get('subscription_id') or x.get('subscriptionId') or x.get('id')) if isinstance(x,dict) else None
  if sid and sid not in out:out.append(sid)
 return out
def collect(req):
 c=read(CANON,{});subs=subids(c);assign=[];defs=[];errs=[]
 for sid in subs:
  scope='/subscriptions/'+sid
  a,ast,aerr=az(['role','assignment','list','--scope',scope,'--include-inherited','--output','json'],req.timeout_seconds)
  if ast=='COLLECTED':
   for x in a or []:assign.append({'subscription_id':sid,'id':x.get('id'),'principalId':x.get('principalId'),'principalName':x.get('principalName'),'principalType':x.get('principalType'),'roleDefinitionId':x.get('roleDefinitionId'),'roleDefinitionName':x.get('roleDefinitionName'),'scope':x.get('scope'),'condition':x.get('condition'),'conditionVersion':x.get('conditionVersion'),'createdBy':x.get('createdBy'),'createdOn':x.get('createdOn'),'updatedBy':x.get('updatedBy'),'updatedOn':x.get('updatedOn')})
  else:errs.append({'subscription_id':sid,'dataset':'assignments','state':ast,'error':aerr})
  d,dst,derr=az(['role','definition','list','--scope',scope,'--output','json'],req.timeout_seconds)
  if dst=='COLLECTED':
   for x in d or []:defs.append({'subscription_id':sid,'id':x.get('id'),'name':x.get('roleName') or x.get('name'),'type':x.get('type'),'permissions':x.get('permissions'),'assignableScopes':x.get('assignableScopes')})
  else:errs.append({'subscription_id':sid,'dataset':'definitions','state':dst,'error':derr})
 privileged=[x for x in assign if str(x.get('roleDefinitionName') or '').lower() in PRIV];broad=[x for x in privileged if str(x.get('scope') or '').lower().count('/')<=2];svc=[x for x in privileged if str(x.get('principalType') or '').lower() in {'serviceprincipal','foreigngroup'}]
 state='COLLECTED' if assign is not None and not errs else ('PERMISSION_REQUIRED' if any(x['state']=='PERMISSION_REQUIRED' for x in errs) else 'PARTIAL')
 doc={'release':RELEASE,'customer_id':req.customer_id,'environment_id':req.environment_id,'collected_at':now(),'state':state,'records':len(assign),'assignments':assign,'role_definitions':defs,'summary':{'subscriptions':len(subs),'assignments':len(assign),'definitions':len(defs),'privileged_assignments':len(privileged),'broad_scope_privileged':len(broad),'privileged_service_principals':len(svc),'errors':len(errs)},'errors':errs,'truth_guardrail':'RBAC findings are derived only from explicit role assignment facts. Least privilege and stale access remain PARTIAL unless the control has objective criteria.'};write(LATEST,doc)
 closure=read(CLOSURE,{'domains':[]});domains=[x for x in closure.get('domains') or [] if str(x.get('name') or '').lower()!='rbac'];domains.append({'name':'RBAC','state':state,'records':len(assign),'data':doc,'error':None if not errs else 'One or more RBAC datasets were unavailable.','collected_at':doc['collected_at']});closure['domains']=domains;closure['collected_at']=now();write(CLOSURE,closure);return doc
@router.post('/collect')
def api_collect(req:Req):return collect(req)
@router.get('/latest')
def latest():
 if not LATEST.exists():raise HTTPException(404,'No RBAC native collection exists.')
 return read(LATEST)
