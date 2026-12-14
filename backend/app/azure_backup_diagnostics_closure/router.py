from __future__ import annotations
import json,os,subprocess
from datetime import datetime,timezone
from pathlib import Path
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel
router=APIRouter(prefix='/api/azure/backup-diagnostics-closure',tags=['azure-backup-diagnostics-closure'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';CANON=DATA/'azure_canonical_evidence'/'latest.json';CLOSURE=DATA/'azure_evidence_closure'/'latest.json';LATEST=DATA/'azure_backup_diagnostics_closure'/'latest.json';RELEASE='CloudOpt Azure Backup + Diagnostics Evidence Closure v1.1 - Scope + Collection Fix'
class Req(BaseModel):customer_id:str='syntura';environment_id:str='production';timeout_seconds:int=30
def now():return datetime.now(timezone.utc).isoformat()
def read(p,d=None):
 if not p.exists():return {} if d is None else d
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def az(args,timeout):
 # Run az.cmd via powershell on Windows to avoid cmd.exe parsing defects seen in prior collectors.
 if os.name=='nt': cmd=['powershell','-NoProfile','-NonInteractive','-Command','& az @args','--%']
 exe='az.cmd' if os.name=='nt' else 'az'
 try:p=subprocess.run([exe,*args],capture_output=True,text=True,timeout=timeout,shell=False)
 except subprocess.TimeoutExpired:return None,'TIMEOUT','Azure CLI command timed out.'
 if p.returncode:
  e=(p.stderr or p.stdout).strip();lo=e.lower()
  if 'resourcetypenotsupported' in lo or 'does not support diagnostic settings' in lo:return None,'NOT_APPLICABLE',e[:1200]
  st='PERMISSION_REQUIRED' if any(x in lo for x in ('forbidden','authorizationfailed','permission')) else 'CLI_INVOCATION_ERROR' if 'was unexpected at this time' in lo else 'ERROR';return None,st,e[:1200]
 try:return json.loads(p.stdout),'COLLECTED',None
 except Exception:return None,'ERROR','Azure CLI returned non-JSON output.'
def subscription_ids(c):
 out=[]
 for x in c.get('subscriptions') or []:
  if isinstance(x,str):sid=x
  elif isinstance(x,dict):sid=x.get('subscription_id') or x.get('subscriptionId') or x.get('id')
  else:sid=None
  if sid and sid not in out:out.append(sid)
 return out
def collect(req):
 c=read(CANON,{});resources=(c.get('inventory') or {}).get('resources') or [];diagnostics=[]
 for r in resources:
  rid=r.get('id');
  if not rid:continue
  d,st,err=az(['monitor','diagnostic-settings','list','--resource',rid,'--output','json'],req.timeout_seconds);vals=(d or {}).get('value') or [] if isinstance(d,dict) else []
  diagnostics.append({'resource_id':rid,'resource_type':r.get('type'),'state':st,'configured':bool(vals) if st=='COLLECTED' else None,'settings':vals,'error':err})
 backup=[]
 for sub in subscription_ids(c):
  classic,st,err=az(['backup','vault','list','--subscription',sub,'--output','json'],req.timeout_seconds)
  if st!='COLLECTED':backup.append({'subscription_id':sub,'provider':'RecoveryServices','state':st,'error':err,'vaults':[]});classic=[]
  for v in classic or []:
   vid=v.get('id') or '';name=v.get('name');rg=vid.split('/resourceGroups/')[-1].split('/')[0] if '/resourceGroups/' in vid else None;items=[];ist='COLLECTED';ierr=None
   if name and rg:
    data,ist,ierr=az(['backup','item','list','--vault-name',name,'--resource-group',rg,'--subscription',sub,'--output','json'],req.timeout_seconds);items=data if isinstance(data,list) else []
   backup.append({'subscription_id':sub,'provider':'RecoveryServices','vault_id':vid,'vault_name':name,'resource_group':rg,'state':ist,'protected_items':items,'records':len(items),'error':ierr})
  dp,dst,derr=az(['resource','list','--subscription',sub,'--resource-type','Microsoft.DataProtection/backupVaults','--output','json'],req.timeout_seconds)
  if dst!='COLLECTED':backup.append({'subscription_id':sub,'provider':'DataProtection','state':dst,'error':derr,'vaults':[]})
  else:
   for v in dp or []:backup.append({'subscription_id':sub,'provider':'DataProtection','vault_id':v.get('id'),'vault_name':v.get('name'),'resource_group':v.get('resourceGroup'),'state':'COLLECTED','protected_items':[],'records':0,'evidence_state':'VAULT_DISCOVERED_ITEMS_NOT_ENUMERATED','error':None})
 diag_success=[x for x in diagnostics if x['state']=='COLLECTED'];diag_na=[x for x in diagnostics if x['state']=='NOT_APPLICABLE'];diag_bad=[x for x in diagnostics if x['state'] not in {'COLLECTED','NOT_APPLICABLE'}]
 ds={'name':'Diagnostic Settings','state':'COLLECTED' if diag_success and not diag_bad else 'PARTIAL','records':sum(bool(x['configured']) for x in diag_success),'data':diagnostics,'error':None,'collected_at':now(),'summary':{'queried':len(diagnostics),'collected':len(diag_success),'not_applicable':len(diag_na),'errors':len(diag_bad),'configured':sum(bool(x['configured']) for x in diag_success)}}
 bsuccess=[x for x in backup if x['state']=='COLLECTED'];bbad=[x for x in backup if x['state'] not in {'COLLECTED','NOT_APPLICABLE'}];bs={'name':'Backup','state':'COLLECTED' if bsuccess and not bbad else ('NOT_COLLECTED' if not backup else 'PARTIAL'),'records':sum(x.get('records',0) for x in bsuccess),'data':backup,'error':None,'collected_at':now(),'summary':{'subscriptions':len(subscription_ids(c)),'entries':len(backup),'collected':len(bsuccess),'errors':len(bbad),'protected_items':sum(x.get('records',0) for x in bsuccess)}}
 closure=read(CLOSURE,{'domains':[]});domains=[x for x in closure.get('domains') or [] if str(x.get('name') or '').lower() not in {'diagnostic settings','backup'}];domains.extend([ds,bs]);closure['domains']=domains;closure['collected_at']=now();write(CLOSURE,closure);doc={'release':RELEASE,'customer_id':req.customer_id,'environment_id':req.environment_id,'collected_at':now(),'diagnostics':ds,'backup':bs,'truth_guardrail':'Unsupported diagnostic resource types are NOT_APPLICABLE. Collection failures never become FAIL. Backup absence remains unresolved unless evaluator scope is explicit.'};write(LATEST,doc);return doc
@router.post('/collect')
def api_collect(req:Req):return collect(req)
@router.get('/latest')
def latest():
 if not LATEST.exists():raise HTTPException(404,'No v1.1 Backup + Diagnostics result.')
 return read(LATEST)
