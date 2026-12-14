from __future__ import annotations
import json,re
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict
BACKEND=Path(__file__).resolve().parents[2]
FINAL=BACKEND/'data'/'m365_finalization'; ENRICH=BACKEND/'data'/'m365_evidence_enrichment'; OUT=BACKEND/'data'/'m365_control_evaluation'
CONFIG='CONFIGURATION'; INVENTORY='INVENTORY'; OPERATIONAL='OPERATIONAL'; SECURITY='SECURITY'; USAGE='USAGE'; LICENSING='LICENSING'; LIMITATION='LIMITATION'
SAFE_NATIVE={'android_enterprise':CONFIG,'mfa':CONFIG,'conditional_access':CONFIG,'privileged':CONFIG,'sharepoint_sharing':CONFIG,'anti_phish':CONFIG,'safe_links':CONFIG,'safe_attachments':CONFIG,'mail_forwarding':CONFIG,'mail_auth':CONFIG,'dlp':CONFIG,'labels':CONFIG,'bitlocker':CONFIG,'asr':CONFIG,'app_control':CONFIG,'intune_diag':CONFIG,'audit':CONFIG,'copilot':CONFIG}
# Families that must contain exact config properties to support configuration conclusions.
REQUIRED_HINTS={
'android_enterprise':['bindstatus','androidenterprise'],
'mfa':['grantcontrols','builtInControls','authenticationStrength','mfa'],
'conditional_access':['conditionalaccess','grantcontrols','conditions','state'],
'privileged':['role','privileged','globaladministrator','pim'],
'sharepoint_sharing':['sharingcapability','defaultsharinglinktype','defaultlinkpermission','externaluserexpiration','requireacceptingaccount'],
'anti_phish':['antiphish','impersonation','phishthreshold'],
'safe_links':['safelinks'],
'safe_attachments':['safeattachment'],
'mail_forwarding':['forwarding','smtpclientauthentication','autoforward'],
'mail_auth':['dmarc','dkim','spf'],
'dlp':['dlp','datallossprevention'],
'labels':['sensitivity','label'],
'bitlocker':['bitlocker','encryptionmethod','requiredeviceencryption'],
'asr':['attacksurfacereduction','asrrule'],
'app_control':['appcontrol','applicationcontrol','wdac'],
'intune_diag':['diagnostic','auditlog'],
'audit':['diagnostic','audit','loganalytics','eventhub'],
'copilot':['copilot','agent']}
def latest(pattern,root):
 fs=list(root.glob(pattern));return max(fs,key=lambda p:p.stat().st_mtime) if fs else None
def load():
 fp=latest('*-FINAL1.json',FINAL); ep=ENRICH/'latest.json'
 if not fp or not ep.exists():raise FileNotFoundError('FINAL1 and Evidence Enrichment latest.json are required')
 return json.loads(fp.read_text(encoding='utf-8-sig')),json.loads(ep.read_text(encoding='utf-8-sig'))
def textobs(obs):
 return ' '.join(str(x.get('property',''))+' '+str(x.get('value','')) for x in obs).lower().replace('_','')
def evidence_type(rec):
 key=rec['semantic_key'];obs=rec.get('observations') or []
 # Explicit limitations are not configuration evidence.
 if any(isinstance(x.get('value'),dict) and str(x.get('value',{}).get('state','')).upper() in {'NOT_COLLECTED','PERMISSION_REQUIRED','API_NOT_AVAILABLE','COLLECTION_ERROR'} for x in obs):return LIMITATION
 # Operational device facts cannot prove policy configuration.
 if key=='bitlocker' and any('device' in str(x.get('property','')).lower() and 'encrypt' in str(x.get('property','')).lower() for x in obs):return OPERATIONAL
 return SAFE_NATIVE.get(key,CONFIG)
def exact_enough(rec,etype):
 if etype!=CONFIG:return False
 hints=REQUIRED_HINTS.get(rec['semantic_key'],[]);t=textobs(rec.get('observations') or [])
 return any(h.lower().replace('_','') in t for h in hints)
def evaluate(rec):
 outcome=rec.get('outcome');etype=evidence_type(rec);explicit=rec.get('evidence_state')=='EXPLICIT';exact=exact_enough(rec,etype)
 status='VERIFY_REQUIRED';reason='The control has a result but CloudOpt does not have exact admissible configuration evidence for the required control semantics.'
 if outcome not in {'PASS','FAIL'}:
  status='EVIDENCE_LIMITED';reason='The control is not evaluable from the current evidence publication.'
 elif etype==LIMITATION:
  status='EVIDENCE_LIMITED';reason='The available observation describes a collection or API limitation rather than the tenant configuration.'
 elif explicit and exact:
  status='MEETS_BASELINE' if outcome=='PASS' else 'ACTION_REQUIRED';reason='Exact matching configuration evidence is present for this control family.'
 elif explicit and etype in {OPERATIONAL,INVENTORY,USAGE,LICENSING}:
  status='VERIFY_REQUIRED';reason=f'{etype.title()} evidence is present, but this control requires configuration evidence.'
 return {**rec,'evidence_type':etype,'admissible_exact_evidence':bool(explicit and exact),'customer_status':status,'evaluation_reason':reason,'expected_expression':rec.get('expected'),'observed_expression':'; '.join(str(x.get('value')) for x in rec.get('observations',[]) if x.get('value') not in (None,'',{},[]))[:1400] or None}
def build():
 final,enriched=load();emap={x['control_id']:x for x in enriched['records']};rows=[]
 for c in final.get('controls') or []:
  rec=emap.get(c.get('cloudopt_id')) or {'control_id':c.get('cloudopt_id'),'semantic_key':'other','title':c.get('title'),'domain':c.get('domain'),'outcome':c.get('outcome'),'severity':c.get('severity'),'expected':c.get('expected'),'evidence_state':'RESULT_ONLY','observations':[],'affected_objects':c.get('affected_objects') or [],'verification':c.get('verification')}
  rows.append(evaluate(rec))
 failed=[x for x in rows if x['outcome']=='FAIL'];metrics={'failed_controls':len(failed),'action_required':sum(x['customer_status']=='ACTION_REQUIRED' for x in failed),'verify_required':sum(x['customer_status']=='VERIFY_REQUIRED' for x in failed),'evidence_limited':sum(x['customer_status']=='EVIDENCE_LIMITED' for x in failed),'exact_evidence_ratio':round(100*sum(x['customer_status']=='ACTION_REQUIRED' for x in failed)/len(failed),2) if failed else 0}
 fam=defaultdict(lambda:{'controls':0,'action_required':0,'verify_required':0,'evidence_limited':0})
 for x in failed:
  z=fam[x['semantic_key']];z['controls']+=1;z[x['customer_status'].lower()]+=1
 out={'publication_id':final.get('publication_id'),'engine':'CloudOpt Control Evaluation 1.0','created_at':datetime.now(timezone.utc).isoformat(),'metrics':metrics,'families':dict(fam),'controls':rows,'guardrails':['Configuration controls require configuration evidence.','Operational state cannot prove policy configuration.','API/collection limitation evidence cannot support a FAIL.','ACTION_REQUIRED requires exact admissible evidence; otherwise VERIFY_REQUIRED.']};OUT.mkdir(parents=True,exist_ok=True);(OUT/'latest.json').write_text(json.dumps(out,indent=2,ensure_ascii=False,default=str),encoding='utf-8');return out
