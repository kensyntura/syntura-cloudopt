from __future__ import annotations
import json,shutil,subprocess,time,re
from collections import Counter
from datetime import datetime,timezone,timedelta
from pathlib import Path
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';BASE=DATA/'azure_final_assessment'/'latest.json';PROFILES=DATA/'azure_completion'/'workload_profiles.json';ENTRA=DATA/'azure_final_evidence'/'latest.json';FULL=DATA/'azure_full_evidence'/'latest.json';OUT=DATA/'azure_auto_recommendation';LATEST=OUT/'latest.json'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else ({} if default is None else default)
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def az(args):
 exe=shutil.which('az') or shutil.which('az.cmd');
 if not exe:raise RuntimeError('Azure CLI not found')
 for delay in (0,3,10):
  if delay:time.sleep(delay)
  cp=subprocess.run([exe]+args+['--only-show-errors','-o','json'],capture_output=True,text=True,timeout=180)
  if cp.returncode==0:return json.loads(cp.stdout or 'null')
  err=cp.stderr or cp.stdout or ''
  if '429' not in err and 'Too Many Requests' not in err:break
 raise RuntimeError(err[-5000:] or 'Azure CLI/Graph request failed')
def graph(path):return az(['rest','--method','get','--uri','https://graph.microsoft.com/v1.0'+path])
def collect_users_and_roles():
 errors=[];users=[];roles=[];audits=[];signins=[]
 calls=[('users','/users?%24select=id,displayName,userPrincipalName,accountEnabled,userType,createdDateTime,onPremisesSyncEnabled'),('roles','/roleManagement/directory/roleAssignments'),('audits','/auditLogs/directoryAudits'),('signins','/auditLogs/signIns')]
 for name,path in calls:
  try:r=graph(path) or {};locals()[name] if False else None;vals=r.get('value',[]); users=vals if name=='users' else users;roles=vals if name=='roles' else roles;audits=vals if name=='audits' else audits;signins=vals if name=='signins' else signins
  except Exception as e:errors.append({'domain':name,'error':str(e)})
 return {'users':users,'role_assignments':roles,'directory_audits':audits,'sign_ins':signins,'errors':errors}
def emergency_candidates(identity):
 privileged=[]
 for r in identity['role_assignments']:
  role=(r.get('roleDefinition')or{}).get('displayName') or ''
  if role in {'Global Administrator','Privileged Role Administrator'}:
   p=r.get('principal')or{};privileged.append({'id':p.get('id') or r.get('principalId'),'displayName':p.get('displayName'),'userPrincipalName':p.get('userPrincipalName'),'accountEnabled':p.get('accountEnabled'),'role':role})
 byid={u.get('id'):u for u in identity['users']}
 cands=[]
 patterns=re.compile(r'(break.?glass|emergency|emerg|ea[-_ ]?admin|recovery.?admin)',re.I)
 for x in privileged:
  u=byid.get(x.get('id'),{});name=' '.join(str(v or '') for v in [x.get('displayName'),x.get('userPrincipalName')]);cloud_only=u.get('onPremisesSyncEnabled') is not True
  score=sum([bool(patterns.search(name))*4,cloud_only*2,(u.get('accountEnabled') is not False)*2,str(x.get('userPrincipalName')or'').lower().endswith('.onmicrosoft.com')*2])
  if score>=4:cands.append(x|{'cloud_only':cloud_only,'discovery_score':score})
 return cands,privileged
def evaluate():
 base=read(BASE);identity=collect_users_and_roles();profiles=(read(PROFILES,{'profiles':[]}).get('profiles')or[]);existing=read(ENTRA);results=[];cands,priv=emergency_candidates(identity)
 for x in base.get('results',[]):
  y=dict(x);cid=y.get('control_id')
  def setv(o,msg,obs,code,rec,prov=[]):y.update(outcome=o,message=msg,observed=obs,confidence=100 if o in {'PASS','FAIL','NOT_APPLICABLE'} else 75 if o=='PARTIAL' else 0,applicability_reason={'code':code,'text':msg},recommendation={'summary':rec},provenance=prov,evaluation_type='AUTOMATED_DISCOVERY_RECOMMENDATION')
  if cid=='CO-AZ-PROD-004':
   if identity['errors']:setv('PARTIAL','CloudOpt could not acquire all Entra audit evidence required to prove privileged-assignment freshness.',{'privileged_assignments':len(priv)},'IDENTITY_AUDIT_PARTIAL','Grant/retain AuditLog.Read.All and Directory.Read.All, then rerun CloudOpt identity evidence acquisition.',identity['errors'])
   else:
    # Audit logs are retention-window evidence; CloudOpt flags lack of recency proof instead of fabricating stale status.
    setv('PARTIAL','Privileged assignments and current audit-window activity were discovered, but Azure does not provide perpetual assignment-age history in this evidence set.',{'privileged_assignments':len(priv),'audit_events':len(identity['directory_audits']),'sign_ins':len(identity['sign_ins'])},'PRIVILEGED_REVIEW_RECOMMENDED','Perform a periodic privileged-access review (for example quarterly), remove unnecessary privileged assignments, and use Microsoft Entra PIM where licensed.',identity['directory_audits'][:20])
  elif cid=='CO-AZ-PROD-007':
   if identity['errors'] and not priv:setv('PARTIAL','CloudOpt could not reliably enumerate privileged emergency-access candidates.',None,'ENTRA_DISCOVERY_PARTIAL','Resolve Microsoft Graph directory/audit permissions and rerun the assessment.',identity['errors'])
   elif len(cands)>=2:setv('PASS',f'CloudOpt discovered {len(cands)} candidate emergency-access accounts with privileged roles.','Candidates: '+str(len(cands)),'EMERGENCY_ACCESS_CANDIDATES_DISCOVERED','Validate emergency-access accounts regularly, monitor sign-ins, keep credentials securely controlled, and verify Conditional Access design.',cands)
   else:setv('FAIL',f'CloudOpt discovered fewer than two suitable emergency-access account candidates ({len(cands)} found).',{'candidates':len(cands),'privileged_accounts':len(priv)},'EMERGENCY_ACCESS_INSUFFICIENT','Create and govern at least two dedicated cloud-only Microsoft Entra emergency-access accounts with appropriate privileged access, strong phishing-resistant authentication, monitoring, secure credential custody, and regular validation.',priv)
  elif cid=='CO-AZ-PROD-041':
   # CloudOpt can evaluate technical restore capability, but business restore target is an objective. Missing objective becomes a customer action, not NOT_COLLECTED.
   missing=[p for p in profiles if not p.get('restore_requirement') or not p.get('restore_testing_frequency')]
   if missing:setv('FAIL','CloudOpt found workload(s) without defined restore requirements and restore-testing frequency.',{'missing_workloads':[p.get('name') for p in missing]},'RESTORE_REQUIREMENT_UNDEFINED','Define a restore target and restore-testing frequency for every business workload, then use CloudOpt backup/recovery evidence to verify the Azure design can meet those objectives.',missing)
   else:setv('PASS','Restore requirements and testing frequency are defined for every workload.',len(profiles),'RESTORE_REQUIREMENTS_DEFINED','Continue scheduled restore testing and retain evidence of successful tests.',profiles)
  elif cid=='CO-AZ-PROD-046':
   missing=[p for p in profiles if p.get('criticality') in {None,'UNCLASSIFIED'} or p.get('rto_hours') is None or p.get('rpo_hours') is None]
   if missing:setv('FAIL','CloudOpt found workload(s) without defined criticality, RTO and/or RPO.',{'missing_workloads':[p.get('name') for p in missing]},'RECOVERY_OBJECTIVES_UNDEFINED','Assign business criticality and approved RTO/RPO to every workload. CloudOpt will then compare Azure resilience, backup and recovery architecture against those objectives.',missing)
   else:setv('PASS','Criticality, RTO and RPO are defined for every workload.',len(profiles),'RECOVERY_OBJECTIVES_DEFINED','Reassess whenever workload criticality or recovery objectives change.',profiles)
  results.append(y)
 counts=Counter(x.get('outcome') for x in results);app=sum(x.get('outcome')!='NOT_APPLICABLE' for x in results);covered=counts['PASS']+counts['FAIL']+counts['PARTIAL'];unresolved=counts['NOT_COLLECTED'];doc={'release':'CloudOpt Azure 0.7.7','generated_at':now(),'results':results,'scores':{'catalogue':len(results),'applicable':app,'covered':covered,'not_applicable':counts['NOT_APPLICABLE'],'not_collected':unresolved,'catalogue_disposition':round((len(results)-unresolved)/len(results)*100,2),'evidence_coverage':round(covered/app*100,2) if app else 100,'counts':dict(counts),'reconciled':sum(counts.values())==len(results)},'automatic_discovery':{'privileged_accounts':len(priv),'emergency_access_candidates':len(cands),'directory_audit_events':len(identity['directory_audits']),'sign_ins':len(identity['sign_ins']),'collection_errors':identity['errors']},'customer_actions':[{'control_id':x['control_id'],'title':x['title'],'outcome':x['outcome'],'recommendation':x.get('recommendation')} for x in results if x['control_id'] in {'CO-AZ-PROD-004','CO-AZ-PROD-007','CO-AZ-PROD-041','CO-AZ-PROD-046'}]};save(LATEST,doc);return doc

