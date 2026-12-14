from __future__ import annotations
import json, re
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict
BACKEND=Path(__file__).resolve().parents[2]
DATA=BACKEND/'data'; CANON=DATA/'m365_canonical_evidence'; LIC=DATA/'m365_licensing_finops_live.json'; OUT=DATA/'m365_complete'
RANK={'CRITICAL':4,'HIGH':3,'MEDIUM':2,'LOW':1}
def load():
 p=CANON/'latest.json'
 if not p.exists(): raise FileNotFoundError('Run the final property collector first.')
 ev=json.loads(p.read_text(encoding='utf-8-sig'))
 lic=json.loads(LIC.read_text(encoding='utf-8-sig')) if LIC.exists() else {}
 return ev,lic
def W(ev,n):return ((ev.get('workloads') or {}).get(n) or {})
def L(x):
 if x is None:return []
 return x if isinstance(x,list) else [x]
def val(x,k,default=None):
 if isinstance(x,dict): return x.get(k,default)
 try:return getattr(x,k,default)
 except:return default
def add(findings,area,title,severity,observed,expected,recommendation,source,kind='SECURITY',affected=None):
 findings.append({'finding_id':f'M365-{len(findings)+1:03d}','area':area,'kind':kind,'title':title,'severity':severity,'observed':str(observed),'expected':expected,'recommendation':recommendation,'source':source,'affected_objects':affected or [],'status':'ACTION_REQUIRED'})
def eval_sharepoint(ev,f):
 d=(W(ev,'sharepoint').get('data') or {}).get('tenant') or {}
 if not d:return
 if d.get('ExternalUserExpirationRequired') is False:add(f,'SharePoint & OneDrive','External guest access does not require expiration','HIGH','ExternalUserExpirationRequired=False','External access should follow an approved expiry/lifecycle policy.','Enable and tune external-user expiration to the customer collaboration policy.','SharePoint Online tenant configuration')
 if d.get('RequireAcceptingAccountMatchInvitedAccount') is False:add(f,'SharePoint & OneDrive','Guest invitation redemption is not bound to the invited account','HIGH','RequireAcceptingAccountMatchInvitedAccount=False','Invitation redemption should align to the approved identity-governance policy.','Require the accepting account to match the invited account where compatible with business requirements.','SharePoint Online tenant configuration')
 if str(d.get('DefaultLinkPermission','')).lower()=='edit':add(f,'SharePoint & OneDrive','Default SharePoint link permission allows editing','MEDIUM','DefaultLinkPermission=Edit','Default sharing permission should follow least privilege for the customer collaboration model.','Review whether View should be the default link permission, then validate business exceptions.','SharePoint Online tenant configuration')
def eval_exchange(ev,f,verify):
 d=W(ev,'exchange').get('data') or {}
 if not d:verify.append(('Exchange Online','Protection policy configuration was not collected.'));return
 for p in L(d.get('safe_links')):
  if p.get('EnableSafeLinksForEmail') is False:add(f,'Exchange & Email Security',f"Safe Links is disabled for email in {p.get('Name')}",'HIGH','EnableSafeLinksForEmail=False','Safe Links enabled for applicable email recipients.','Enable Safe Links for the approved recipient scope after testing.','Exchange Online Safe Links policy')
  if p.get('AllowClickThrough') is True:add(f,'Exchange & Email Security',f"Safe Links allows user click-through in {p.get('Name')}",'MEDIUM','AllowClickThrough=True','User bypass should follow the approved threat-protection policy.','Review and disable click-through where the customer security policy requires enforced protection.','Exchange Online Safe Links policy')
 for p in L(d.get('safe_attachments')):
  if p.get('Enable') is False:add(f,'Exchange & Email Security',f"Safe Attachments is disabled in {p.get('Name')}",'HIGH','Enable=False','Safe Attachments enabled for applicable recipients.','Enable Safe Attachments for the approved scope.','Exchange Online Safe Attachments policy')
 for p in L(d.get('anti_phish')):
  if p.get('EnableSpoofIntelligence') is False:add(f,'Exchange & Email Security',f"Spoof intelligence is disabled in {p.get('Name')}",'HIGH','EnableSpoofIntelligence=False','Spoof intelligence enabled.','Enable spoof intelligence and validate sender exceptions.','Exchange Online anti-phishing policy')
 tr=d.get('transport') or {}
 if tr.get('SmtpClientAuthenticationDisabled') is False:add(f,'Exchange & Email Security','Authenticated SMTP is not disabled tenant-wide','MEDIUM','SmtpClientAuthenticationDisabled=False','Authenticated SMTP disabled unless a documented workload exception exists.','Disable SMTP AUTH tenant-wide and retain only approved mailbox-level exceptions.','Exchange Online transport configuration')
 for r in L(d.get('remote_domains')):
  if r.get('AutoForwardEnabled') is True:add(f,'Exchange & Email Security',f"External auto-forwarding is enabled for {r.get('DomainName')}",'HIGH','AutoForwardEnabled=True','External forwarding restricted to approved exceptions.','Disable broad external forwarding and document required business exceptions.','Exchange Online remote-domain configuration')
def eval_entra(ev,f,verify):
 d=W(ev,'entra').get('data') or {}; policies=d.get('conditional_access_policies') or []
 if not policies:verify.append(('Microsoft Entra ID','Complete Conditional Access policy objects were not collected.'));return
 policies=L(policies)
 enabled=[p for p in policies if str(p.get('state','')).lower()=='enabled']
 disabled=[p for p in policies if str(p.get('state','')).lower()=='disabled']
 if disabled:add(f,'Identity & Access','Disabled Conditional Access policies require lifecycle review','MEDIUM',f"{len(disabled)} disabled policy/policies: "+', '.join(str(x.get('displayName')) for x in disabled[:10]),'Conditional Access policy lifecycle aligned to the approved identity design.','Remove obsolete policies or validate and enable required controls after impact testing.','Microsoft Graph Conditional Access')
 # Strongly reproducible checks only.
 has_mfa=False;has_block_legacy=False
 for p in enabled:
  grants=(p.get('grantControls') or {}).get('builtInControls') or []
  if 'mfa' in [str(x).lower() for x in grants]:has_mfa=True
  cond=p.get('conditions') or {}; clients=[str(x).lower() for x in (cond.get('clientAppTypes') or [])]
  if 'block' in [str(x).lower() for x in grants] and any(x in clients for x in ['exchangeactivesync','other']):has_block_legacy=True
 if not has_mfa:verify.append(('Identity & Access','No collected enabled Conditional Access policy explicitly demonstrated an MFA grant control. Verify policy scope before concluding tenant-wide MFA coverage.'))
 if not has_block_legacy:verify.append(('Identity & Access','No collected enabled Conditional Access policy reproducibly demonstrated legacy-authentication blocking.'))
def eval_teams(ev,f,verify):
 d=W(ev,'teams').get('data') or {}
 if not d:verify.append(('Microsoft Teams','Teams policy evidence was not collected.'));return
 for p in L(d.get('meeting_policies')):
  if p.get('AllowAnonymousUsersToStartMeeting') is True:add(f,'Microsoft Teams',f"Anonymous users can start meetings in {p.get('Identity')}",'HIGH','AllowAnonymousUsersToStartMeeting=True','Anonymous meeting start disabled unless explicitly approved.','Disable anonymous meeting start for the relevant meeting policy.','Microsoft Teams meeting policy')
 fed=d.get('federation') or {}
 if fed.get('AllowTeamsConsumer') is True:add(f,'Microsoft Teams','Teams consumer federation is allowed','MEDIUM','AllowTeamsConsumer=True','Consumer federation aligned to the approved external-access policy.','Review Teams consumer access and restrict it if not required.','Microsoft Teams federation configuration')
def eval_intune(ev,f,verify):
 w=W(ev,'intune');d=w.get('data') or {}
 if w.get('state')!='COLLECTED':verify.append(('Microsoft Intune',w.get('reason') or 'Intune policy evidence is incomplete.'));return
 devices=L(d.get('device_state'))
 unenc=[x for x in devices if x.get('isEncrypted') is False]
 nonc=[x for x in devices if str(x.get('complianceState','')).lower() not in {'compliant','unknown'}]
 if unenc:add(f,'Endpoint & Intune','Managed devices require encryption attention','HIGH',f"{len(unenc)} managed device(s) report isEncrypted=False.",'Managed endpoints encrypted according to customer policy.','Remediate device encryption and separately verify the applicable disk-encryption policy and assignment.','Microsoft Graph managed-device state','OPERATIONAL',[x.get('deviceName') for x in unenc])
 if nonc:add(f,'Endpoint & Intune','Managed devices are noncompliant','HIGH',f"{len(nonc)} managed device(s) report noncompliant state.",'Managed endpoints compliant with assigned policies.','Review noncompliance reasons and remediate affected devices before broad access or Copilot rollout.','Microsoft Graph managed-device state','OPERATIONAL',[x.get('deviceName') for x in nonc])
def eval_defender_purview(ev,limits):
 for n,label in [('defender','Microsoft Defender'),('purview','Microsoft Purview')]:
  w=W(ev,n)
  if w.get('state')!='COLLECTED':limits.append({'area':label,'reason':w.get('reason') or 'Evidence incomplete.'})
  elif n=='purview' and ((w.get('data') or {}).get('limitation')):limits.append({'area':label,'reason':(w.get('data') or {}).get('limitation')})
def licensing(lic):
 skus=lic.get('sku_count',0);users=lic.get('user_count',0);feeds=lic.get('feature_utilization') or []
 candidates=lic.get('candidates') or lic.get('optimization_candidates') or []
 return {'state':'AVAILABLE' if lic else 'LIMITED','sku_count':skus,'user_count':users,'feature_feeds_collected':sum(1 for x in feeds if x.get('state')=='COLLECTED'),'feature_feeds_total':len(feeds),'candidates':candidates,'candidate_count':len(candidates) if isinstance(candidates,list) else 0,'pricing_configured':bool(lic.get('pricing_configured')),'savings':'AVAILABLE' if lic.get('pricing_configured') else 'PRICING_REQUIRED'}
def copilot(findings,limits,lic):
 areas={x['area'] for x in findings};limareas={x['area'] for x in limits}
 gates={
 'Identity':'ACTION_REQUIRED' if 'Identity & Access' in areas else 'VERIFY_REQUIRED',
 'Endpoint':'ACTION_REQUIRED' if 'Endpoint & Intune' in areas else 'READY',
 'Collaboration & SharePoint':'ACTION_REQUIRED' if 'SharePoint & OneDrive' in areas else 'READY',
 'Threat Protection':'ACTION_REQUIRED' if 'Exchange & Email Security' in areas else ('EVIDENCE_LIMITED' if 'Microsoft Defender' in limareas else 'VERIFY_REQUIRED'),
 'Data Governance':'EVIDENCE_LIMITED' if 'Microsoft Purview' in limareas else 'VERIFY_REQUIRED',
 'Licensing':'READY' if lic.get('state')=='AVAILABLE' else 'EVIDENCE_LIMITED',
 'AI / Agent Governance':'EVIDENCE_LIMITED'}
 blockers=[k for k,v in gates.items() if v in {'ACTION_REQUIRED','EVIDENCE_LIMITED'}]
 return {'overall':'NOT_READY' if blockers else 'READY','broad_deployment':'NOT_RECOMMENDED' if blockers else 'READY','controlled_pilot':'POSSIBLE','gates':gates,'blockers':blockers,'rollout':['Close evidence-backed identity, endpoint and collaboration actions.','Verify Purview and threat-protection assurance limitations.','Confirm eligible licensing and target pilot cohort.','Run a controlled pilot with governance monitoring.','Expand only after blocker verification.']}
def build():
 ev,lic=load();findings=[];verify=[];limits=[]
 eval_sharepoint(ev,findings);eval_exchange(ev,findings,verify);eval_entra(ev,findings,verify);eval_teams(ev,findings,verify);eval_intune(ev,findings,verify);eval_defender_purview(ev,limits)
 licx=licensing(lic);cop=copilot(findings,limits,licx)
 # Deduplicate by title + observed
 unique=[];seen=set()
 for x in findings:
  k=(x['title'],x['observed'])
  if k not in seen:seen.add(k);unique.append(x)
 findings=unique
 integrity={'finding_without_observed':sum(not x.get('observed') for x in findings),'finding_without_source':sum(not x.get('source') for x in findings),'internal_engine_branding':sum('maester' in json.dumps(x).lower() for x in findings),'api_error_as_finding':sum('badrequest' in str(x.get('observed','')).lower() or 'forbidden' in str(x.get('observed','')).lower() for x in findings),'operational_claimed_as_configuration':sum(x.get('kind')=='OPERATIONAL' and 'policy' in x.get('title','').lower() for x in findings)}
 workloads=[{'name':n,'state':W(ev,n).get('state','NOT_COLLECTED'),'reason':W(ev,n).get('reason')} for n in ['entra','exchange','sharepoint','teams','intune','defender','purview']]
 product={'security_assessment':{'findings':len(findings),'verification_items':len(verify),'limitations':len(limits),'domains':dict((a,sum(x['area']==a for x in findings)) for a in sorted({x['area'] for x in findings}))},'licence_optimization':licx,'copilot_readiness':cop}
 state='PRODUCTION_READY' if all(v==0 for v in integrity.values()) and all(x['state'] in {'COLLECTED','LIMITED'} for x in workloads) else 'BLOCKED'
 out={'release':'CloudOpt Microsoft 365 1.0','state':state,'evidence_run_id':ev.get('run_id'),'created_at':datetime.now(timezone.utc).isoformat(),'product':product,'findings':findings,'verification_queue':[{'area':a,'reason':r} for a,r in verify],'limitations':limits,'workloads':workloads,'integrity':integrity,'guardrails':['CloudOpt evaluates persisted Microsoft properties directly.','Baseline engines do not create customer findings.','Operational evidence produces operational findings only.','Missing exact evidence produces Verification or Limitation, never fabricated PASS/FAIL.']}
 OUT.mkdir(parents=True,exist_ok=True);(OUT/'latest.json').write_text(json.dumps(out,indent=2,ensure_ascii=False,default=str),encoding='utf-8');return out
