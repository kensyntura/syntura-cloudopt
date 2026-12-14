from __future__ import annotations
import json,re
from pathlib import Path
from collections import defaultdict
from datetime import datetime,timezone
BACKEND=Path(__file__).resolve().parents[2]; FINAL=BACKEND/'data'/'m365_finalization'; OUT=BACKEND/'data'/'m365_evidence_intelligence'
SOURCE={'MAESTER':'CloudOpt configuration evidence','CLOUDOPT_NATIVE':'CloudOpt native evidence','CLOUDOPT_CATALOGUE_SEMANTIC':'CloudOpt assurance model','CLOUDOPT_SCOPE':'CloudOpt applicability model'}
SEMANTICS=[
 ('android_enterprise',re.compile(r'android enterprise|managed google play',re.I),'Android Enterprise connection','Endpoint & Intune'),
 ('mfa_admin',re.compile(r'mfa.*admin|administrator.*mfa|phishing-resistant.*(admin|privileged)|privileged.*authentication',re.I),'Privileged authentication','Identity & Access'),
 ('mfa_all',re.compile(r'mfa.*all users|multifactor authentication.*all users|phishing-resistant mfa.*all users',re.I),'Workforce MFA coverage','Identity & Access'),
 ('legacy_auth',re.compile(r'legacy authentication|smtp auth',re.I),'Legacy authentication','Identity & Access'),
 ('ca_risk',re.compile(r'user risk|sign-in risk|risky sign-in|high-risk users',re.I),'Identity risk controls','Identity & Access'),
 ('privileged_roles',re.compile(r'global administrator|privileged role|pim|permanent role|eligible role|break.?glass|emergency access',re.I),'Privileged role governance','Identity & Access'),
 ('app_consent',re.compile(r'app registration|application password|admin consent|user consent|service principal|application access|app owner',re.I),'Application & consent governance','Identity & Access'),
 ('sharepoint_sharing',re.compile(r'sharepoint|onedrive|sharing link|external sharing|guest.*share',re.I),'SharePoint & OneDrive sharing','SharePoint & OneDrive'),
 ('safe_links',re.compile(r'safe links',re.I),'Safe Links protection','Exchange & Email Security'),
 ('safe_attachments',re.compile(r'safe attachment|attachment filter',re.I),'Attachment protection','Exchange & Email Security'),
 ('mail_auth',re.compile(r'dmarc|dkim|spf',re.I),'Email domain authentication','Exchange & Email Security'),
 ('mail_phish',re.compile(r'anti-phish|phish|impersonation|mailbox intelligence|spoof',re.I),'Anti-phishing protection','Exchange & Email Security'),
 ('mail_forwarding',re.compile(r'forwarding|direct send',re.I),'Mail forwarding & relay controls','Exchange & Email Security'),
 ('purview_dlp',re.compile(r'dlp|data loss prevention',re.I),'Data Loss Prevention','Purview & Governance'),
 ('purview_labels',re.compile(r'sensitivity label|information protection',re.I),'Sensitivity labeling','Purview & Governance'),
 ('audit',re.compile(r'audit|diagnostic|log.*(siem|monitor|storage)|monitoring',re.I),'Audit & monitoring','Microsoft 365 Governance'),
 ('bitlocker',re.compile(r'bitlocker|disk encryption',re.I),'Device encryption','Endpoint & Intune'),
 ('asr',re.compile(r'asr|attack surface reduction',re.I),'Attack Surface Reduction','Endpoint & Intune'),
 ('app_control',re.compile(r'app control|application control',re.I),'Application Control','Endpoint & Intune'),
 ('copilot_agent',re.compile(r'copilot|ai agent|agent identity|agent risk|agent ',re.I),'Copilot & agent governance','Copilot & AI'),
]
def latest():
 fs=list(FINAL.glob('*-FINAL1.json'))
 if not fs:raise FileNotFoundError('No FINAL1 publication')
 return max(fs,key=lambda p:p.stat().st_mtime)
def semantic(c):
 text=' '.join(str(c.get(k) or '') for k in ('title','domain','expected'))
 for key,p,title,area in SEMANTICS:
  if p.search(text):return key,title,area
 return 'other:'+str(c.get('domain') or 'other'),str(c.get('domain') or 'Microsoft 365'),str(c.get('domain') or 'Microsoft 365')
def csource(c):return SOURCE.get(c.get('evidence_source'),c.get('evidence_source') or 'CloudOpt evidence')
def explicit(c):
 o=str(c.get('observed') or c.get('reason') or '').strip()
 return o if o and o not in {'Technical verification required.','None'} else ''
def record(c):
 key,title,area=semantic(c);o=explicit(c);out=str(c.get('outcome') or '')
 evidence_state='EXPLICIT' if o else ('RESULT_ONLY' if out in {'PASS','FAIL'} else 'LIMITATION')
 return {'control_id':c.get('cloudopt_id'),'semantic_key':key,'semantic_title':title,'area':area,'control_title':c.get('title'),'outcome':out,'severity':c.get('severity'),'expected':c.get('expected'),'observed_value':o or None,'observed_properties':[],'affected_objects':c.get('affected_objects') or [],'evaluation_expression':c.get('verification') or None,'expected_expression':c.get('expected'),'evidence_source':csource(c),'evidence_dataset':c.get('evidence_dataset'),'evidence_timestamp':c.get('evidence_timestamp') or c.get('collected_at'),'confidence':c.get('confidence'),'evidence_state':evidence_state}
def build():
 d=json.loads(latest().read_text(encoding='utf-8-sig'));records=[record(c) for c in (d.get('controls') or [])];groups=defaultdict(list)
 for r in records:
  if r['outcome']=='FAIL':groups[r['semantic_key']].append(r)
 findings=[]
 for i,(key,items) in enumerate(groups.items(),1):
  explicits=[x for x in items if x['evidence_state']=='EXPLICIT'];confirmed=[x for x in explicits if x['evidence_source'] in {'CloudOpt native evidence','CloudOpt assurance model'}]
  if confirmed: classification='CONFIRMED';evidence=confirmed
  elif explicits: classification='SUPPORTED';evidence=explicits
  else: classification='VERIFY_REQUIRED';evidence=[]
  first=items[0];sev=max(items,key=lambda x:{'CRITICAL':4,'HIGH':3,'MEDIUM':2,'LOW':1}.get(str(x['severity']).upper(),0))['severity']
  observed='; '.join(dict.fromkeys(x['observed_value'] for x in evidence if x['observed_value']))[:1200] if evidence else 'The frozen publication contains failure outcomes for this evidence family but not the observed tenant properties required for a defensible customer statement.'
  findings.append({'finding_id':f'EI-M365-{i:03d}','semantic_key':key,'title':first['semantic_title'],'area':first['area'],'severity':sev,'classification':classification,'observed':observed,'control_count':len(items),'evidence_control_count':len(evidence),'control_ids':[x['control_id'] for x in items],'evidence_sources':sorted(set(x['evidence_source'] for x in evidence)),'affected_objects':sum((x['affected_objects'] for x in evidence),[]),'verification_required':classification=='VERIFY_REQUIRED'})
 findings.sort(key=lambda x:({'CONFIRMED':0,'SUPPORTED':1,'VERIFY_REQUIRED':2}[x['classification']],-{'CRITICAL':4,'HIGH':3,'MEDIUM':2,'LOW':1}.get(str(x['severity']).upper(),0),x['title']))
 metrics={'controls':len(records),'evaluated':sum(x['outcome'] in {'PASS','FAIL'} for x in records),'failed':sum(x['outcome']=='FAIL' for x in records),'fail_with_explicit_observation':sum(x['outcome']=='FAIL' and x['evidence_state']=='EXPLICIT' for x in records),'fail_result_only':sum(x['outcome']=='FAIL' and x['evidence_state']=='RESULT_ONLY' for x in records),'confirmed_findings':sum(x['classification']=='CONFIRMED' for x in findings),'supported_findings':sum(x['classification']=='SUPPORTED' for x in findings),'verification_findings':sum(x['classification']=='VERIFY_REQUIRED' for x in findings)}
 out={'publication_id':d.get('publication_id'),'engine':'CloudOpt Evidence Intelligence 1.0','created_at':datetime.now(timezone.utc).isoformat(),'metrics':metrics,'findings':findings,'evidence_records':records,'guardrails':['A FAIL without observed tenant properties cannot become a confirmed customer finding.','Evidence-semantic grouping is narrower than workload grouping.','A native observation can confirm only the matching evidence family, not unrelated controls.','Raw adapter branding is not customer-facing provenance.']};OUT.mkdir(parents=True,exist_ok=True);(OUT/'latest.json').write_text(json.dumps(out,indent=2,ensure_ascii=False,default=str),encoding='utf-8');return out
