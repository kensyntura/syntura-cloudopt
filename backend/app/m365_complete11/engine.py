from __future__ import annotations
import json,re
from pathlib import Path
from datetime import datetime,timezone
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';CANON=DATA/'m365_canonical_evidence';LIC=DATA/'m365_licensing_finops_live.json';OUT=DATA/'m365_complete11'
def read(p):
 try:return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else {}
 except:return {}
def load():
 e=read(CANON/'latest.json');l=read(LIC)
 if not e:raise FileNotFoundError('Canonical M365 evidence missing. Run property collection first.')
 return e,l
def w(e,n):return ((e.get('workloads') or {}).get(n) or {})
def L(x):return [] if x is None else (x if isinstance(x,list) else [x])
def add(fs,area,title,sev,obs,exp,rec,src,kind='SECURITY',affected=None):fs.append({'finding_id':f'M365-{len(fs)+1:03d}','area':area,'kind':kind,'title':title,'severity':sev,'status':'ACTION_REQUIRED','observed':str(obs),'expected':exp,'recommendation':rec,'source':src,'affected_objects':affected or []})
def security(e):
 fs=[];verify=[];limits=[]
 # SharePoint
 sp=(w(e,'sharepoint').get('data') or {}).get('tenant') or {}
 if sp:
  if sp.get('ExternalUserExpirationRequired') is False:add(fs,'SharePoint & OneDrive','External guest access does not require expiration','HIGH','ExternalUserExpirationRequired=False','Approved guest lifecycle/expiry policy.','Enable and tune external-user expiration to collaboration requirements.','SharePoint Online tenant configuration')
  if sp.get('RequireAcceptingAccountMatchInvitedAccount') is False:add(fs,'SharePoint & OneDrive','Guest invitation redemption is not bound to the invited account','HIGH','RequireAcceptingAccountMatchInvitedAccount=False','Approved invitation-redemption identity policy.','Require the accepting account to match the invited account where business compatible.','SharePoint Online tenant configuration')
  if str(sp.get('DefaultLinkPermission','')).lower()=='edit':add(fs,'SharePoint & OneDrive','Default sharing-link permission allows editing','MEDIUM','DefaultLinkPermission=Edit','Customer-approved least-privilege sharing default.','Review whether View should be the default sharing permission.','SharePoint Online tenant configuration')
 else:verify.append({'area':'SharePoint & OneDrive','reason':'Exact SharePoint tenant properties unavailable.'})
 # Exchange
 ex=w(e,'exchange').get('data') or {}
 if ex:
  for p in L(ex.get('safe_links')):
   if p.get('EnableSafeLinksForEmail') is False:add(fs,'Exchange & Email Security',f"Safe Links is disabled for email in {p.get('Name')}",'HIGH','EnableSafeLinksForEmail=False','Safe Links enabled for applicable mail recipients.','Enable Safe Links after validating policy scope.','Exchange Online Safe Links policy')
   if p.get('AllowClickThrough') is True:add(fs,'Exchange & Email Security',f"Safe Links allows user click-through in {p.get('Name')}",'MEDIUM','AllowClickThrough=True','User bypass aligned to approved threat-protection policy.','Disable click-through where enforced URL protection is required.','Exchange Online Safe Links policy')
  for p in L(ex.get('safe_attachments')):
   if p.get('Enable') is False:add(fs,'Exchange & Email Security',f"Safe Attachments is disabled in {p.get('Name')}",'HIGH','Enable=False','Safe Attachments enabled for applicable recipients.','Enable Safe Attachments after validating scope.','Exchange Online Safe Attachments policy')
  for p in L(ex.get('anti_phish')):
   if p.get('EnableSpoofIntelligence') is False:add(fs,'Exchange & Email Security',f"Spoof intelligence is disabled in {p.get('Name')}",'HIGH','EnableSpoofIntelligence=False','Spoof intelligence enabled.','Enable spoof intelligence and validate sender exceptions.','Exchange Online anti-phishing policy')
  tr=ex.get('transport') or {}
  if tr.get('SmtpClientAuthenticationDisabled') is False:add(fs,'Exchange & Email Security','Authenticated SMTP is not disabled tenant-wide','MEDIUM','SmtpClientAuthenticationDisabled=False','SMTP AUTH disabled unless documented exceptions exist.','Disable SMTP AUTH tenant-wide and retain only approved mailbox exceptions.','Exchange Online transport configuration')
  for r in L(ex.get('remote_domains')):
   if r.get('AutoForwardEnabled') is True:add(fs,'Exchange & Email Security',f"External auto-forwarding is enabled for {r.get('DomainName')}",'HIGH','AutoForwardEnabled=True','External forwarding restricted to approved exceptions.','Disable broad external forwarding and document required exceptions.','Exchange Online remote-domain configuration')
 else:verify.append({'area':'Exchange & Email Security','reason':'Exchange protection policy evidence unavailable.'})
 # Entra CA detailed deterministic checks
 en=w(e,'entra').get('data') or {};pol=L(en.get('conditional_access_policies'))
 if pol:
  enabled=[p for p in pol if str(p.get('state','')).lower()=='enabled'];disabled=[p for p in pol if str(p.get('state','')).lower()=='disabled']
  if disabled:add(fs,'Identity & Access','Disabled Conditional Access policies require lifecycle review','MEDIUM',f"{len(disabled)} disabled: "+', '.join(str(x.get('displayName')) for x in disabled[:12]),'Policy lifecycle aligned to approved identity design.','Remove obsolete policies or validate and enable required policies after impact testing.','Microsoft Graph Conditional Access')
  def builtins(p):return [str(x).lower() for x in ((p.get('grantControls') or {}).get('builtInControls') or [])]
  if not any('mfa' in builtins(p) for p in enabled):verify.append({'area':'Identity & Access','reason':'No enabled Conditional Access policy explicitly demonstrated an MFA grant control; verify policy scope and authentication-strength coverage.'})
  legacy=[]
  for p in enabled:
   clients=[str(x).lower() for x in ((p.get('conditions') or {}).get('clientAppTypes') or [])]
   if 'block' in builtins(p) and any(x in clients for x in ['exchangeactivesync','other']):legacy.append(p)
  if not legacy:verify.append({'area':'Identity & Access','reason':'No enabled policy reproducibly demonstrated blocking legacy authentication clients.'})
 else:verify.append({'area':'Identity & Access','reason':'Complete Conditional Access policy objects unavailable.'})
 # Teams
 td=w(e,'teams').get('data') or {}
 if td:
  for p in L(td.get('meeting_policies')):
   if p.get('AllowAnonymousUsersToStartMeeting') is True:add(fs,'Microsoft Teams',f"Anonymous users can start meetings in {p.get('Identity')}",'HIGH','AllowAnonymousUsersToStartMeeting=True','Anonymous meeting start disabled unless approved.','Disable anonymous meeting start in the relevant policy.','Microsoft Teams meeting policy')
  fed=td.get('federation') or {}
  if fed.get('AllowTeamsConsumer') is True:add(fs,'Microsoft Teams','Teams consumer federation is allowed','MEDIUM','AllowTeamsConsumer=True','Consumer federation aligned to approved external-access policy.','Review and restrict Teams consumer access if not explicitly required.','Microsoft Teams federation configuration')
 else:verify.append({'area':'Microsoft Teams','reason':'Teams configuration evidence unavailable.'})
 # Intune
 iw=w(e,'intune');it=iw.get('data') or {}
 if iw.get('state')=='COLLECTED':
  dev=L(it.get('device_state'));un=[x for x in dev if x.get('isEncrypted') is False];nc=[x for x in dev if str(x.get('complianceState','')).lower() not in {'compliant','unknown'}]
  if un:add(fs,'Endpoint & Intune','Managed devices require encryption attention','HIGH',f"{len(un)} device(s) report isEncrypted=False",'Managed endpoints encrypted according to customer policy.','Remediate device encryption and independently validate assigned encryption policy.','Microsoft Graph managed-device state','OPERATIONAL',[x.get('deviceName') for x in un])
  if nc:add(fs,'Endpoint & Intune','Managed devices are noncompliant','HIGH',f"{len(nc)} device(s) report noncompliant",'Managed endpoints compliant with assigned policies.','Review noncompliance reasons and remediate affected devices.','Microsoft Graph managed-device state','OPERATIONAL',[x.get('deviceName') for x in nc])
 else:verify.append({'area':'Endpoint & Intune','reason':iw.get('reason') or 'Intune evidence unavailable.'})
 # Defender/Purview
 for n,label in [('defender','Microsoft Defender'),('purview','Microsoft Purview')]:
  q=w(e,n)
  if q.get('state')!='COLLECTED':limits.append({'area':label,'reason':q.get('reason') or 'Evidence incomplete.'})
  elif n=='purview' and ((q.get('data') or {}).get('limitation')):limits.append({'area':label,'reason':(q.get('data') or {}).get('limitation')})
 # de-dupe
 out=[];seen=set()
 for x in fs:
  k=(x['title'],x['observed'])
  if k not in seen:seen.add(k);out.append(x)
 return out,verify,limits
def optimize(lic):
 # Accept several historical shapes. Never recommend downgrade if service-plan dependency evidence is missing.
 users=L(lic.get('users') or lic.get('user_licensing') or lic.get('user_assignments'));cands=L(lic.get('candidates') or lic.get('optimization_candidates'))
 plans=lic.get('service_plans') or {};sku_count=lic.get('sku_count',0);user_count=lic.get('user_count',len(users));feeds=L(lic.get('feature_utilization'))
 recs=[]
 for c in cands:
  if not isinstance(c,dict):continue
  recs.append({**c,'recommendation':c.get('recommendation') or 'Review licence assignment and measured service usage.','confidence':c.get('confidence') or 'MEDIUM'})
 # Infer candidates only when per-user SKU + usage evidence exists.
 for u in users:
  if not isinstance(u,dict):continue
  sku=str(u.get('sku') or u.get('license') or u.get('skuPartNumber') or '');usage=u.get('usage') or u.get('services') or {}
  email_used=bool(usage.get('exchange') or usage.get('email') or usage.get('outlook')) if isinstance(usage,dict) else False
  other_used=any(bool(usage.get(k)) for k in ['teams','sharepoint','onedrive','powerbi','intune','defender','purview','phone']) if isinstance(usage,dict) else False
  if 'E5' in sku.upper() and email_used and not other_used:recs.append({'user':u.get('userPrincipalName') or u.get('displayName'),'current_sku':sku,'suggested_sku':'Exchange Online Plan / Microsoft 365 lower-tier SKU subject to required mailbox, Office, archive, compliance and security features','reason':'Observed usage currently shows email activity without evidence of higher-tier workload usage.','dependencies_to_validate':['Mailbox size/archive/hold','Desktop Office entitlement','Entra ID P1/P2','Intune','Defender','Purview/compliance','Teams/Phone','Power BI'],'confidence':'LOW','action':'REVIEW_ONLY'})
 return {'state':'AVAILABLE' if lic else 'LIMITED','sku_count':sku_count,'user_count':user_count,'usage_feeds_collected':sum(1 for x in feeds if isinstance(x,dict) and x.get('state')=='COLLECTED'),'usage_feeds_total':len(feeds),'recommendations':recs,'recommendation_count':len(recs),'pricing_configured':bool(lic.get('pricing_configured')),'savings_state':'AVAILABLE' if lic.get('pricing_configured') else 'PRICING_REQUIRED','guardrail':'Downgrades are review-only until service-plan dependencies and required features are validated.'}
def readiness(findings,verify,limits,opt):
 areas={x['area'] for x in findings};vars={x['area'] for x in verify};lims={x['area'] for x in limits}
 def gate(area,alt=None):
  if area in areas:return 'ACTION_REQUIRED'
  if area in lims:return 'EVIDENCE_LIMITED'
  if area in vars:return 'VERIFY_REQUIRED'
  return alt or 'READY'
 gates={'Identity':gate('Identity & Access'),'Endpoint':gate('Endpoint & Intune'),'Collaboration & SharePoint':gate('SharePoint & OneDrive'),'Threat Protection':'ACTION_REQUIRED' if 'Exchange & Email Security' in areas else gate('Microsoft Defender','VERIFY_REQUIRED'),'Data Governance':gate('Microsoft Purview','VERIFY_REQUIRED'),'Teams':gate('Microsoft Teams'),'Licensing':'READY' if opt['state']=='AVAILABLE' else 'EVIDENCE_LIMITED','AI / Agent Governance':'EVIDENCE_LIMITED'}
 blockers=[k for k,v in gates.items() if v in {'ACTION_REQUIRED','EVIDENCE_LIMITED'}]
 return {'overall':'NOT_READY' if blockers else ('PARTIAL' if any(v=='VERIFY_REQUIRED' for v in gates.values()) else 'READY'),'broad_deployment':'NOT_RECOMMENDED' if blockers else 'READY','controlled_pilot':'POSSIBLE','gates':gates,'blockers':blockers,'rollout':['Close evidence-backed security and collaboration actions.','Verify remaining Identity, Defender, Purview and Teams evidence gaps.','Validate licensing and dependency-safe pilot cohort.','Run a controlled pilot with security and governance monitoring.','Expand only when required readiness gates are satisfied or formally accepted.']}
def build():
 e,l=load();fs,vq,lim=security(e);opt=optimize(l);cop=readiness(fs,vq,lim,opt)
 integrity={'finding_without_observation':sum(not x.get('observed') for x in fs),'finding_without_source':sum(not x.get('source') for x in fs),'internal_engine_branding':sum('maester' in json.dumps(x).lower() for x in fs),'api_error_as_finding':sum(any(t in x.get('observed','').lower() for t in ['badrequest','forbidden']) for x in fs),'operational_claimed_as_configuration':sum(x.get('kind')=='OPERATIONAL' and 'policy' in x['title'].lower() for x in fs),'unsafe_license_downgrade':sum(r.get('action') not in {None,'REVIEW_ONLY'} and r.get('confidence')=='LOW' for r in opt['recommendations'])}
 workloads=[{'name':n,'state':w(e,n).get('state','NOT_COLLECTED'),'reason':w(e,n).get('reason')} for n in ['entra','exchange','sharepoint','teams','intune','defender','purview']]
 state='PRODUCTION_READY' if all(v==0 for v in integrity.values()) else 'BLOCKED'
 out={'release':'CloudOpt M365 Complete 1.1','state':state,'evidence_run_id':e.get('run_id'),'created_at':datetime.now(timezone.utc).isoformat(),'security':{'findings':fs,'verification_queue':vq,'limitations':lim,'summary':{'findings':len(fs),'verification':len(vq),'limitations':len(lim),'by_area':dict((a,sum(x['area']==a for x in fs)) for a in sorted({x['area'] for x in fs}))}},'licence_optimization':opt,'copilot_ai_readiness':cop,'workloads':workloads,'integrity':integrity,'guardrails':['CloudOpt evaluates persisted Microsoft properties directly.','No raw baseline FAIL becomes a customer finding.','Operational state remains distinct from policy configuration.','Licence downgrade suggestions are review-only until service dependencies are validated.','Copilot readiness uses gates, not averages.']};OUT.mkdir(parents=True,exist_ok=True);(OUT/'latest.json').write_text(json.dumps(out,indent=2,ensure_ascii=False,default=str),encoding='utf-8');return out
