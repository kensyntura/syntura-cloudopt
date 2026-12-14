from __future__ import annotations
import json, shutil, subprocess, time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';FINAL=DATA/'azure_final_assessment'/'latest.json';PROFILES=DATA/'azure_completion'/'workload_profiles.json';OUT=DATA/'azure_four_control_closure';EVIDENCE=OUT/'evidence.json';LATEST=OUT/'latest.json'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else ({} if default is None else default)
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def az_json(args):
 exe=shutil.which('az') or shutil.which('az.cmd')
 if not exe:raise RuntimeError('Azure CLI not found')
 for delay in (0,3,10):
  if delay:time.sleep(delay)
  cp=subprocess.run([exe]+args+['--only-show-errors','-o','json'],capture_output=True,text=True,timeout=180)
  if cp.returncode==0:return json.loads(cp.stdout or 'null')
  err=cp.stderr or cp.stdout or ''
  if '429' not in err and 'Too Many Requests' not in err:break
 raise RuntimeError(err[-5000:] or 'Azure CLI command failed')
def graph(path):return az_json(['rest','--method','get','--uri','https://graph.microsoft.com/v1.0'+path])
def collect_identity_activity():
 errors=[];role_changes=[];signins=[]
 try:
  r=graph('/auditLogs/directoryAudits?%24filter=activityDisplayName%20eq%20%27Add%20member%20to%20role%27') or {};role_changes=r.get('value',[])
 except Exception as e:errors.append({'domain':'directory_audits','error':str(e)})
 try:
  r=graph('/auditLogs/signIns') or {};signins=r.get('value',[])
 except Exception as e:errors.append({'domain':'sign_ins','error':str(e)})
 return {'role_change_events':role_changes,'sign_ins':signins,'errors':errors}
def template():
 profiles=(read(PROFILES,{'profiles':[]}).get('profiles') or [])
 changed=False
 for p in profiles:
  defaults={'owner':None,'environment':'UNCLASSIFIED','criticality':'UNCLASSIFIED','rto_hours':None,'rpo_hours':None,'restore_requirement':None,'restore_testing_frequency':None,'break_glass':{'defined':False,'accounts':[],'owner':None,'last_verified_at':None,'test_frequency':None}}
  for k,v in defaults.items():
   if k not in p:p[k]=v;changed=True
 if changed:save(PROFILES,{'profiles':profiles})
 return profiles
def collect():
 profiles=template();identity=collect_identity_activity();doc={'release':'CloudOpt Azure 0.7.6','collected_at':now(),'identity_activity':identity,'workload_context':profiles,'collection':{'complete':not identity['errors'],'errors':identity['errors']},'required_customer_fields':['owner','environment','criticality','rto_hours','rpo_hours','restore_requirement','restore_testing_frequency','break_glass.defined','break_glass.owner','break_glass.last_verified_at'],'guardrails':['Stale assignments are never inferred from role presence alone.','Break-glass governance requires explicit tenant/customer evidence.','RTO, RPO and restore requirements are customer-defined business evidence and are never fabricated.']};save(EVIDENCE,doc);return doc
def evaluate():
 base=read(FINAL);ev=collect();profiles=ev['workload_context'];identity=ev['identity_activity'];results=[]
 for x in base.get('results',[]):
  y=dict(x);cid=y.get('control_id')
  def setv(o,msg,obs,code,prov=[]):y.update(outcome=o,message=msg,observed=obs,confidence=100 if o in {'PASS','FAIL','NOT_APPLICABLE'} else 0,applicability_reason={'code':code,'text':msg},provenance=prov,evaluation_type='CONTROL_SPECIFIC')
  if cid=='CO-AZ-PROD-004':
   if identity['errors']:setv('NOT_COLLECTED','Privileged-assignment activity evidence could not be collected from Microsoft Graph.',None,'IDENTITY_ACTIVITY_PERMISSION_REQUIRED',identity['errors'])
   else:
    # Absence of add-to-role events in the returned audit window is not proof of no stale assignments. Treat as PARTIAL unless an explicit privileged-assignment review is recorded.
    reviews=[p for p in profiles if p.get('privileged_access_review') and p['privileged_access_review'].get('completed_at')]
    setv('PASS' if reviews else 'NOT_COLLECTED','Stale privileged assignments require a dated privileged-access review in addition to audit activity.',len(reviews),'PRIVILEGED_ACCESS_REVIEW_COMPLETE' if reviews else 'PRIVILEGED_ACCESS_REVIEW_REQUIRED',reviews)
  elif cid=='CO-AZ-PROD-007':
   configured=[p for p in profiles if isinstance(p.get('break_glass'),dict) and p['break_glass'].get('defined') and p['break_glass'].get('owner') and p['break_glass'].get('last_verified_at')]
   setv('PASS' if profiles and len(configured)==len(profiles) else 'NOT_COLLECTED','Break-glass governance requires defined accounts, owner and verification date for every workload/tenant profile.',{'configured':len(configured),'profiles':len(profiles)},'BREAK_GLASS_EVIDENCE_COMPLETE' if profiles and len(configured)==len(profiles) else 'BREAK_GLASS_EVIDENCE_REQUIRED',configured)
  elif cid=='CO-AZ-PROD-041':
   configured=[p for p in profiles if p.get('restore_requirement') and p.get('restore_testing_frequency')]
   setv('PASS' if profiles and len(configured)==len(profiles) else 'NOT_COLLECTED','Restore target and restore-testing frequency are required for every workload profile.',{'configured':len(configured),'profiles':len(profiles)},'RESTORE_CONTEXT_COMPLETE' if profiles and len(configured)==len(profiles) else 'RESTORE_CONTEXT_REQUIRED',configured)
  elif cid=='CO-AZ-PROD-046':
   configured=[p for p in profiles if p.get('criticality') not in {None,'UNCLASSIFIED'} and p.get('rto_hours') is not None and p.get('rpo_hours') is not None and p.get('owner')]
   setv('PASS' if profiles and len(configured)==len(profiles) else 'NOT_COLLECTED','Owner, criticality, RTO and RPO are required for every workload profile.',{'configured':len(configured),'profiles':len(profiles)},'WORKLOAD_CONTEXT_COMPLETE' if profiles and len(configured)==len(profiles) else 'CUSTOMER_CONTEXT_REQUIRED',configured)
  results.append(y)
 counts=Counter(x.get('outcome') for x in results);app=sum(x.get('outcome')!='NOT_APPLICABLE' for x in results);covered=counts['PASS']+counts['FAIL']+counts['PARTIAL'];unresolved=counts['NOT_COLLECTED'];doc={'release':'CloudOpt Azure 0.7.6','generated_at':now(),'results':results,'scores':{'catalogue':len(results),'applicable':app,'covered':covered,'not_applicable':counts['NOT_APPLICABLE'],'not_collected':unresolved,'catalogue_disposition':round((len(results)-unresolved)/len(results)*100,2),'evidence_coverage':round(covered/app*100,2) if app else 100,'counts':dict(counts),'reconciled':sum(counts.values())==len(results)},'unresolved':[{'control_id':x['control_id'],'title':x['title'],'reason':x.get('applicability_reason')} for x in results if x.get('outcome')=='NOT_COLLECTED'],'customer_input':{'profile_path':str(PROFILES),'profiles':profiles},'collection':ev['collection']};save(LATEST,doc);return doc

