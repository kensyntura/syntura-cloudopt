from __future__ import annotations
import json,re
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';FINAL=DATA/'m365_finalization';OUT=DATA/'m365_evidence_enrichment'
FILES={
 'intune_gate':DATA/'m365_intune_production_gate_v21.json','intune':DATA/'m365_intune_live.json','defender':DATA/'m365_defender_live.json','licensing':DATA/'m365_licensing_finops_live.json','copilot':DATA/'m365_copilot_parity_live.json','prod_gate':DATA/'m365_production_gate_evidence.json','shared_mailboxes':DATA/'m365_shared_mailboxes.json'}
def read(p):
 try:return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else None
 except Exception:return None
def latest():
 fs=list(FINAL.glob('*-FINAL1.json'))
 if not fs:raise FileNotFoundError('No FINAL1')
 return max(fs,key=lambda p:p.stat().st_mtime)
def flatten(x,prefix=''):
 out={}
 if isinstance(x,dict):
  for k,v in x.items():out.update(flatten(v,f'{prefix}.{k}' if prefix else str(k)))
 elif isinstance(x,list):
  for i,v in enumerate(x[:50]):out.update(flatten(v,f'{prefix}[{i}]'))
 else:out[prefix]=x
 return out
def semantic(c):
 text=' '.join(str(c.get(k) or '') for k in ('title','domain','expected')).lower()
 rules=[('android_enterprise',['android enterprise','managed google play']),('mfa',['mfa','multifactor','phishing-resistant','authentication strength']),('conditional_access',['conditional access','sign-in risk','user risk']),('privileged',['global administrator','privileged','pim','emergency access']),('anti_phish',['anti-phish','phish','impersonation','spoof']),('safe_links',['safe links']),('safe_attachments',['safe attachment','attachment filter']),('mail_forwarding',['forwarding','direct send']),('mail_auth',['dmarc','dkim','spf']),('sharepoint_sharing',['sharepoint','sharing link','external sharing','guest expiration']),('dlp',['dlp','data loss prevention']),('labels',['sensitivity label','information protection']),('bitlocker',['bitlocker','disk encryption']),('asr',['asr','attack surface reduction']),('app_control',['app control','application control']),('intune_diag',['intune','diagnostic','audit logs']),('audit',['audit','diagnostic','monitor','siem']),('copilot',['copilot','agent '])]
 for k,terms in rules:
  if any(t in text for t in terms):return k
 return 'other'
def find_values(data,keywords):
 if not data:return []
 flat=flatten(data);rows=[]
 for p,v in flat.items():
  pl=p.lower()
  if any(k.lower() in pl for k in keywords):rows.append({'property':p,'value':v})
 return rows[:40]
def native_evidence(key,lake):
 if key=='android_enterprise':
  ctr=(lake['intune_gate'] or {}).get('controls',{}).get('CO-M365-END-MT-1095');
  return [{'source':'Microsoft Graph / Intune','dataset':'m365_intune_production_gate_v21','property':'androidEnterprise.bindStatus','value':ctr.get('bind_status') or ctr.get('reason'),'confidence':'HIGH'}] if ctr else []
 if key in {'mfa','conditional_access','privileged'}:
  org=(lake['copilot'] or {}).get('collections',{});ca=org.get('conditional_access',{});auth=org.get('authorization_policy',{});return [{'source':'Microsoft Graph / Entra ID','dataset':'m365_copilot_parity_live','property':'conditional_access.collection','value':ca,'confidence':'MEDIUM'},{'source':'Microsoft Graph / Entra ID','dataset':'m365_copilot_parity_live','property':'authorization_policy.collection','value':auth,'confidence':'MEDIUM'}]
 if key in {'anti_phish','safe_links','safe_attachments','mail_forwarding','mail_auth'}:
  # only enrich when exact Exchange properties are present in currently stored datasets
  vals=[]
  for n,d in lake.items():
   for r in find_values(d,{'anti_phish':['antiphish','phishthreshold','impersonation'],'safe_links':['safelinks','enableSafe'],'safe_attachments':['safeattachment'],'mail_forwarding':['forwarding','smtpclientauthentication'],'mail_auth':['dmarc','dkim','spf']}[key]):vals.append({'source':'Microsoft 365 configuration','dataset':n,**r,'confidence':'MEDIUM'})
  return vals[:20]
 if key=='sharepoint_sharing':
  vals=[]
  for n,d in lake.items():
   for r in find_values(d,['sharingcapability','defaultsharinglinktype','defaultlinkpermission','externaluserexpiration','requireacceptingaccount']):vals.append({'source':'SharePoint Online','dataset':n,**r,'confidence':'HIGH'})
  return vals[:20]
 if key in {'bitlocker','asr','app_control','intune_diag'}:
  kws={'bitlocker':['bitlocker','encryption'],'asr':['attackSurfaceReduction','asr'],'app_control':['appControl','applicationControl'],'intune_diag':['diagnostic','audit']}[key];return [{'source':'Microsoft Intune','dataset':n,**r,'confidence':'MEDIUM'} for n,d in lake.items() for r in find_values(d,kws)][:20]
 if key in {'dlp','labels','copilot'}:
  coll=(lake['copilot'] or {}).get('collections',{});name={'dlp':'purview_dlp','labels':'purview_labels','copilot':'copilot_studio_inventory'}[key];x=coll.get(name);return [{'source':'Microsoft 365 specialist API','dataset':'m365_copilot_parity_live','property':name,'value':x,'confidence':'MEDIUM'}] if x else []
 return []
def build():
 d=json.loads(latest().read_text(encoding='utf-8-sig'));lake={k:read(p) for k,p in FILES.items()};records=[]
 for c in d.get('controls') or []:
  key=semantic(c);existing=str(c.get('observed') or c.get('reason') or '').strip();native=native_evidence(key,lake)
  observed=[]
  if existing:observed.append({'source':c.get('evidence_source') or 'CloudOpt','dataset':c.get('evidence_dataset'),'property':'assessment.observed','value':existing,'confidence':c.get('confidence') or 'MEDIUM'})
  observed.extend(native)
  explicit=bool(existing) or any(x.get('value') not in (None,{},[], '') for x in native)
  records.append({'control_id':c.get('cloudopt_id'),'semantic_key':key,'title':c.get('title'),'domain':c.get('domain'),'outcome':c.get('outcome'),'severity':c.get('severity'),'expected':c.get('expected'),'evidence_state':'EXPLICIT' if explicit else ('RESULT_ONLY' if c.get('outcome') in {'PASS','FAIL'} else 'LIMITATION'),'observations':observed,'affected_objects':c.get('affected_objects') or [],'verification':c.get('verification')})
 metrics={'failed':sum(x['outcome']=='FAIL' for x in records),'fail_explicit':sum(x['outcome']=='FAIL' and x['evidence_state']=='EXPLICIT' for x in records),'fail_result_only':sum(x['outcome']=='FAIL' and x['evidence_state']=='RESULT_ONLY' for x in records),'native_datasets_available':sum(v is not None for v in lake.values()),'native_datasets_total':len(lake)}
 groups=defaultdict(list)
 for r in records:
  if r['outcome']=='FAIL':groups[r['semantic_key']].append(r)
 families=[]
 for key,items in groups.items():
  explicit=[x for x in items if x['evidence_state']=='EXPLICIT'];families.append({'semantic_key':key,'controls':len(items),'explicit_controls':len(explicit),'result_only_controls':len(items)-len(explicit),'classification':'EVIDENCE_BACKED' if explicit else 'VERIFY_REQUIRED','sample_observations':[o for x in explicit for o in x['observations']][:8],'control_ids':[x['control_id'] for x in items]})
 families.sort(key=lambda x:(0 if x['classification']=='EVIDENCE_BACKED' else 1,-x['controls']))
 out={'publication_id':d.get('publication_id'),'engine':'CloudOpt Evidence Enrichment 1.0','created_at':datetime.now(timezone.utc).isoformat(),'metrics':metrics,'dataset_inventory':{k:{'available':v is not None,'path':str(FILES[k])} for k,v in lake.items()},'families':families,'records':records,'guardrails':['Existing evidence is reused before any new tenant collection.','A native dataset can enrich only a matching evidence-semantic family.','Dataset availability alone does not evaluate a control.','Missing exact properties remain VERIFY_REQUIRED.']};OUT.mkdir(parents=True,exist_ok=True);(OUT/'latest.json').write_text(json.dumps(out,indent=2,ensure_ascii=False,default=str),encoding='utf-8');return out
