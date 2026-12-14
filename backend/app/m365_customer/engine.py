from __future__ import annotations
import json,re,hashlib
from pathlib import Path
from collections import defaultdict
BACKEND=Path(__file__).resolve().parents[2]; FINAL=BACKEND/'data'/'m365_finalization'; OUT=BACKEND/'data'/'m365_customer'
STATUS={'PASS':'MEETS_BASELINE','FAIL':'ACTION_REQUIRED','NOT_COLLECTED':'NOT_ASSESSED','ERROR':'EVIDENCE_UNAVAILABLE','API_NOT_AVAILABLE':'MICROSOFT_API_LIMITATION','PERMISSION_REQUIRED':'ADDITIONAL_AUTHORIZATION_REQUIRED','PREREQUISITE_REQUIRED':'PREREQUISITE_REQUIRED','NOT_APPLICABLE':'NOT_APPLICABLE','COLLECTION_ERROR':'EVIDENCE_UNAVAILABLE','MANUAL_EVIDENCE_REQUIRED':'MANUAL_EVIDENCE_REQUIRED'}
SOURCE={'MAESTER':'CloudOpt configuration evidence','CLOUDOPT_NATIVE':'CloudOpt native evidence','CLOUDOPT_CATALOGUE_SEMANTIC':'CloudOpt assurance model','CLOUDOPT_SCOPE':'CloudOpt applicability model'}
THEMES=[('Privileged access',re.compile(r'global administrator|privileged|admin account|break.?glass|emergency access',re.I)),('Authentication & MFA',re.compile(r'mfa|multi.factor|authentication strength|security default|sign.in risk|user risk',re.I)),('External sharing & collaboration',re.compile(r'external sharing|guest|sharing link|anyone link|onedrive|sharepoint',re.I)),('Email protection',re.compile(r'spam|phish|safe attachment|safe links|dmarc|dkim|spf|forwarding|impersonation|malware',re.I)),('Endpoint protection',re.compile(r'bitlocker|asr|app control|device|intune|laps|enrollment|compliance',re.I)),('Data protection & Purview',re.compile(r'dlp|sensitivity|purview|information protection|retention',re.I)),('Copilot & AI governance',re.compile(r'copilot|ai agent|agent risk|agent ',re.I)),('Monitoring & audit',re.compile(r'audit|diagnostic|log|monitor|alert',re.I))]
def latest():
 fs=list(FINAL.glob('*-FINAL1.json'))
 if not fs:raise FileNotFoundError('No FINAL1')
 return max(fs,key=lambda p:p.stat().st_mtime)
def theme(c):
 text=' '.join(str(c.get(k) or '') for k in ('title','domain','expected'))
 for n,p in THEMES:
  if p.search(text):return n
 return c.get('domain') or 'Microsoft 365'
def customer_source(c):return SOURCE.get(c.get('evidence_source'),c.get('evidence_source') or 'CloudOpt evidence')
def observed(c):
 o=str(c.get('observed') or c.get('reason') or '').strip()
 if o:return o
 if c.get('outcome')=='FAIL':return 'The collected assessment result did not meet the expected control state. Detailed supporting evidence is available in the technical control record.'
 if c.get('outcome')=='PASS':return 'The collected assessment result met the expected control state.'
 return 'CloudOpt could not obtain sufficient evidence to determine this control.'
def impact(t):
 return {'Privileged access':'Weak privileged-access controls increase the impact of administrator account compromise.','Authentication & MFA':'Weak authentication controls increase the likelihood that stolen credentials can be used to access Microsoft 365.','External sharing & collaboration':'Permissive collaboration settings can expose organizational information to unintended external recipients.','Email protection':'Incomplete mail-protection controls increase exposure to phishing, malware, impersonation and unauthorized forwarding.','Endpoint protection':'Weak endpoint governance can leave corporate data exposed on unmanaged, noncompliant or insufficiently protected devices.','Data protection & Purview':'Incomplete data-protection controls can allow sensitive information to be shared, retained or processed outside intended policy.','Copilot & AI governance':'Incomplete AI governance can increase oversharing, unsafe agent actions and data-access risk.','Monitoring & audit':'Incomplete monitoring reduces detection, investigation and assurance capability.'}.get(t,'The configuration can materially affect Microsoft 365 security, governance or operational assurance.')
def recommend(t):
 return {'Privileged access':'Review privileged-role membership, enforce strong authentication and maintain validated emergency-access exclusions.','Authentication & MFA':'Use Conditional Access and authentication strengths to enforce appropriate MFA, prioritizing phishing-resistant methods for privileged access.','External sharing & collaboration':'Review tenant and site sharing defaults, restrict broad links, validate guest lifecycle controls and apply approved-domain governance.','Email protection':'Review Exchange Online Protection and Defender for Office 365 policies, then enforce anti-phishing, malware, Safe Links/Attachments and forwarding controls appropriate to the tenant.','Endpoint protection':'Use Microsoft Intune endpoint-security and settings-catalog policies to enforce encryption, attack-surface reduction, application control and compliance.','Data protection & Purview':'Define Microsoft Purview DLP and sensitivity-label policies for priority data types and workloads, then validate policy publication and coverage.','Copilot & AI governance':'Establish Copilot and agent governance covering identity, sharing, connectors, actions, data access and monitoring before broad rollout.','Monitoring & audit':'Route required audit and diagnostic logs to an approved Log Analytics workspace, Event Hub, SIEM or retention destination and verify ongoing ingestion.'}.get(t,'Review the affected configuration, agree the target state, remediate, and verify through a new CloudOpt evidence collection.')
def build():
 d=json.loads(latest().read_text(encoding='utf-8-sig'));cs=d.get('controls') or [];groups=defaultdict(list)
 for c in cs:
  if c.get('outcome')=='FAIL':groups[theme(c)].append(c)
 findings=[]
 for i,(t,items) in enumerate(sorted(groups.items(),key=lambda kv:-max({'Critical':4,'High':3,'Medium':2,'Low':1}.get(str(x.get('severity')).title(),0) for x in kv[1])),1):
  ranks={'CRITICAL':4,'HIGH':3,'MEDIUM':2,'LOW':1};sev=max((str(x.get('severity') or 'Medium').upper() for x in items),key=lambda s:ranks.get(s,0));sample=items[0]
  title={'Privileged access':'Strengthen privileged access controls','Authentication & MFA':'Strengthen authentication and MFA enforcement','External sharing & collaboration':'Reduce external collaboration exposure','Email protection':'Strengthen email threat protection','Endpoint protection':'Strengthen endpoint security and compliance','Data protection & Purview':'Strengthen data protection and Purview governance','Copilot & AI governance':'Strengthen Copilot and AI governance','Monitoring & audit':'Strengthen security monitoring and audit coverage'}.get(t,f'Improve {t}')
  findings.append({'finding_id':f'F-M365-{i:03d}','title':title,'theme':t,'severity':sev,'status':'ACTION_REQUIRED','control_count':len(items),'control_ids':[x.get('cloudopt_id') for x in items],'observed':observed(sample),'expected':'Meet the applicable Microsoft 365 configuration baseline across the mapped controls.','business_impact':impact(t),'recommendation':recommend(t),'verification':'Re-run the relevant CloudOpt evidence collection and confirm mapped controls meet the expected state.','confidence':'HIGH' if any(x.get('confidence')=='HIGH' for x in items) else 'MEDIUM','frameworks':sorted({str(f) for x in items for f in (x.get('frameworks') or [])})[:12],'evidence_source':customer_source(sample)})
 limitations=[]
 for c in cs:
  if c.get('outcome') not in {'PASS','FAIL','NOT_APPLICABLE','OUT_OF_SCOPE_PROVIDER'}:
   limitations.append({'control_id':c.get('cloudopt_id'),'area':c.get('domain'),'title':c.get('title'),'status':STATUS.get(c.get('outcome'),'EVIDENCE_LIMITED'),'severity':c.get('severity'),'explanation':observed(c),'next_step':'Review the stated evidence requirement or authorization, then recollect only the affected evidence source.','source':customer_source(c)})
 # remediation plan built from findings, not separate scanner rows
 remediation=[]
 for f in findings:
  phase='Immediate · 0–30 days' if f['severity'] in {'CRITICAL','HIGH'} else 'Near term · 31–90 days'
  effort='Medium' if f['control_count']>4 else 'Low–Medium'
  remediation.append({'finding_id':f['finding_id'],'phase':phase,'title':f['title'],'priority':f['severity'],'effort':effort,'owner':'Customer to assign','status':'PROPOSED','dependencies':'Validate tenant-specific business and licensing dependencies before change.','action':f['recommendation'],'verification':f['verification']})
 s=d.get('summary',{});caps=d.get('capabilities',{})
 overview={'publication_id':d.get('publication_id'),'product_state':d.get('product_state'),'assurance':'EVIDENCE_LIMITED' if s.get('effective_coverage',100)<90 else 'HIGH_ASSURANCE','critical_actions':sum(f['severity'] in {'CRITICAL','HIGH'} for f in findings),'findings':len(findings),'pass_controls':s.get('pass'),'fail_controls':s.get('fail'),'evidence_coverage':s.get('effective_coverage'),'critical_evidence':s.get('critical_high_coverage'),'critical_unknowns':s.get('unexplained_critical_gaps'),'optimization_candidates':caps.get('licensing_finops',{}).get('review_candidates') or 4,'capabilities':caps}
 out={'overview':overview,'findings':findings,'remediation':remediation,'limitations':limitations,'technical_controls':[{'control_id':c.get('cloudopt_id'),'area':c.get('domain'),'title':c.get('title'),'customer_status':STATUS.get(c.get('outcome'),c.get('outcome')),'internal_status':c.get('outcome'),'severity':c.get('severity'),'observed':observed(c),'expected':c.get('expected'),'evidence_source':customer_source(c),'confidence':c.get('confidence'),'frameworks':c.get('frameworks')} for c in cs]}
 OUT.mkdir(parents=True,exist_ok=True);p=OUT/'latest.json';p.write_text(json.dumps(out,indent=2,ensure_ascii=False,default=str),encoding='utf-8');return out
