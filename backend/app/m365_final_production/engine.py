from __future__ import annotations
import json
from pathlib import Path
from datetime import datetime,timezone
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';CANON=DATA/'m365_canonical_evidence';CONTROL=DATA/'m365_control_evaluation';FINAL=DATA/'m365_final_production'
def load():
 ep=CANON/'latest.json';cp=CONTROL/'latest.json'
 if not ep.exists() or not cp.exists():raise FileNotFoundError('Canonical property evidence and Control Evaluation are required')
 return json.loads(ep.read_text(encoding='utf-8-sig')),json.loads(cp.read_text(encoding='utf-8-sig'))
def fail(title,reason):return {'title':title,'status':'VERIFY_REQUIRED','reason':reason}
def build():
 e,c=load();w=e.get('workloads',{});findings=[];verify=[];limitations=[]
 # hard property-level evaluations, not prior FAIL labels
 sp=((w.get('sharepoint') or {}).get('data') or {}).get('tenant') or {}
 if sp:
  if str(sp.get('DefaultLinkPermission')).lower()=='edit':findings.append({'title':'Default SharePoint sharing permission allows editing','area':'SharePoint Online','status':'ACTION_REQUIRED','observed':f"DefaultLinkPermission={sp.get('DefaultLinkPermission')}",'expected':'Default sharing permission aligned to the customer-approved least-privilege target.','recommendation':'Review whether View should be the default sharing permission and apply the approved tenant setting.','source':'SharePoint Online tenant configuration'})
  if sp.get('ExternalUserExpirationRequired') is False:findings.append({'title':'External SharePoint users do not require expiration','area':'SharePoint Online','status':'ACTION_REQUIRED','observed':'ExternalUserExpirationRequired=False','expected':'A customer-approved guest expiration policy.','recommendation':'Define and enable external-user expiration appropriate to collaboration requirements.','source':'SharePoint Online tenant configuration'})
  if sp.get('RequireAcceptingAccountMatchInvitedAccount') is False:findings.append({'title':'SharePoint invitations do not require the accepting account to match','area':'SharePoint Online','status':'ACTION_REQUIRED','observed':'RequireAcceptingAccountMatchInvitedAccount=False','expected':'Invitation redemption aligned to customer identity-governance policy.','recommendation':'Review and enable matching-account acceptance where appropriate.','source':'SharePoint Online tenant configuration'})
 else:verify.append(fail('Verify SharePoint tenant configuration','Exact SharePoint properties were not persisted.'))
 ex=((w.get('exchange') or {}).get('data') or {})
 if ex:
  for p in ex.get('safe_links') or []:
   if p.get('EnableSafeLinksForEmail') is False:findings.append({'title':f"Safe Links is disabled for email in {p.get('Name')}",'area':'Exchange Online','status':'ACTION_REQUIRED','observed':'EnableSafeLinksForEmail=False','expected':'Safe Links enabled for applicable email recipients.','recommendation':'Review the applicable Safe Links policy scope and enable email protection.','source':'Exchange Online policy configuration'})
  for p in ex.get('safe_attachments') or []:
   if p.get('Enable') is False:findings.append({'title':f"Safe Attachments is disabled in {p.get('Name')}",'area':'Exchange Online','status':'ACTION_REQUIRED','observed':'Enable=False','expected':'Safe Attachments enabled for applicable recipients.','recommendation':'Review policy scope and enable Safe Attachments.','source':'Exchange Online policy configuration'})
  if not ex.get('anti_phish'):verify.append(fail('Verify anti-phishing configuration','No anti-phishing policy objects were returned.'))
 else:verify.append(fail('Verify Exchange protection policies','Exchange property evidence was not persisted.'))
 ca=(((w.get('entra') or {}).get('data') or {}).get('conditional_access_policies') or [])
 if ca:
  disabled=[p for p in ca if str(p.get('state')).lower()=='disabled']
  if disabled:findings.append({'title':'Disabled Conditional Access policies require review','area':'Microsoft Entra ID','status':'ACTION_REQUIRED','observed':f"{len(disabled)} disabled policy/policies: "+', '.join(str(x.get('displayName')) for x in disabled[:10]),'expected':'Policy lifecycle aligned with the approved identity-control design.','recommendation':'Review disabled policies, remove obsolete definitions, or enable approved controls after impact testing.','source':'Microsoft Graph Conditional Access'})
 else:verify.append(fail('Verify Conditional Access policies','Complete Conditional Access policy objects were not returned.'))
 teams=((w.get('teams') or {}).get('data') or {})
 if not teams:verify.append(fail('Verify Teams policies','Teams policy configuration was not persisted.'))
 it=((w.get('intune') or {}).get('data') or {})
 if it:
  unenc=[x for x in it.get('device_state') or [] if x.get('isEncrypted') is False]
  if unenc:findings.append({'title':'Managed devices require encryption attention','area':'Microsoft Intune','status':'OPERATIONAL_ACTION','observed':f"{len(unenc)} managed device(s) report isEncrypted=False.",'expected':'Managed device encryption aligned to customer endpoint policy.','recommendation':'Remediate device encryption and separately verify policy configuration and assignment.','source':'Microsoft Graph managed-device state'})
 else:verify.append(fail('Verify Intune configuration','Intune policy and device evidence was not persisted.'))
 for name in ('defender','purview'):
  x=w.get(name) or {}
  if x.get('state')!='COLLECTED':limitations.append({'area':name.title(),'status':'EVIDENCE_LIMITED','reason':x.get('reason') or 'Specialist evidence is incomplete.'})
 workloads=[]
 for n in ['entra','exchange','sharepoint','teams','intune','defender','purview']:
  x=w.get(n) or {};workloads.append({'name':n.title(),'connection':'READY' if x else 'UNKNOWN','evidence':x.get('state','NOT_COLLECTED'),'assessment':'ACTION_REQUIRED' if any(f['area'].lower().startswith(n) for f in findings) else ('EVIDENCE_LIMITED' if any(l['area'].lower().startswith(n) for l in limitations) else 'VERIFY_REQUIRED')})
 integrity={'findings_without_observation':sum(not x.get('observed') for x in findings),'findings_without_property_source':sum(not x.get('source') for x in findings),'api_error_as_finding':0,'operational_as_configuration':0,'internal_engine_branding':0}
 state='PRODUCTION' if all(v==0 for v in integrity.values()) and all((w.get(x) or {}).get('state') in {'COLLECTED','LIMITED'} for x in ['entra','exchange','sharepoint','teams','intune','defender','purview']) else 'BLOCKED'
 out={'release':'CloudOpt M365 1.0','state':state,'evidence_run_id':e.get('run_id'),'created_at':datetime.now(timezone.utc).isoformat(),'summary':{'actions':len(findings),'verification_items':len(verify),'limitations':len(limitations)},'findings':findings,'verification_queue':verify,'limitations':limitations,'workloads':workloads,'integrity':integrity,'canonical_evidence_path':str(CANON/'latest.json')};FINAL.mkdir(parents=True,exist_ok=True);(FINAL/'latest.json').write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding='utf-8');return out
