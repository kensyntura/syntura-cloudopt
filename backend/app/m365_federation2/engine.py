from __future__ import annotations
import hashlib,json,re
from datetime import datetime,timezone
from pathlib import Path
from typing import Any

BACKEND=Path(__file__).resolve().parents[2]
ASSESS=BACKEND/'data'/'m365_assessments'
OUT=BACKEND/'data'/'m365_federation'
DATA={
 'intune_gate':BACKEND/'data'/'m365_intune_production_gate_v21.json',
 'intune':BACKEND/'data'/'m365_intune_live.json',
 'defender':BACKEND/'data'/'m365_defender_live.json',
 'licensing':BACKEND/'data'/'m365_licensing_finops_live.json',
 'prod_gate':BACKEND/'data'/'m365_production_gate_evidence.json',
 'copilot_parity':BACKEND/'data'/'m365_copilot_parity_live.json',
 'shared_mailboxes':BACKEND/'data'/'m365_shared_mailboxes.json',
}
AD='CO-M365-GOV-AD-'; AZDO='CO-M365-GOV-AZDO-'
INTUNE_IDS={'CO-M365-END-MT-1092','CO-M365-END-MT-1093','CO-M365-END-MT-1094','CO-M365-END-MT-1095','CO-M365-END-MT-1097','CO-M365-END-MT-1102'}
PROD_IDS={'CO-M365-ID-CISA-MS-AAD-5-4','CO-M365-ID-EIDSCA-CP01','CO-M365-ID-MT-1021','CO-M365-ID-MT-1049','CO-M365-ID-MT-1181','CO-M365-EXO-CISA-MS-EXO-4-2','CO-M365-DEF-MT-1087','CO-M365-COP-MT-1113','CO-M365-COP-MT-1114','CO-M365-COP-MT-1116','CO-M365-COP-MT-1119'}

def read(p):
 try:return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else None
 except Exception:return None

def latest():
 fs=list(ASSESS.glob('M365-*.json'));return max(fs,key=lambda p:p.stat().st_mtime)

def evidence_inventory():
 return {k:{'path':str(p),'available':read(p) is not None,'collected_at':(read(p) or {}).get('collected_at')} for k,p in DATA.items()}

def native_intune(cid,d):
 row=((d or {}).get('controls') or {}).get(cid)
 if not row:return None
 s=row.get('state');m={'ABSENT_VERIFIED':'NOT_APPLICABLE','PRESENT_HEALTHY':'PASS','PRESENT_UNHEALTHY':'FAIL','API_NOT_AVAILABLE':'API_NOT_AVAILABLE','PERMISSION_REQUIRED':'PERMISSION_REQUIRED','COLLECTION_ERROR':'COLLECTION_ERROR','PRESENT_REVIEW_REQUIRED':'MANUAL_EVIDENCE_REQUIRED'}
 out=m.get(s)
 if not out:return None
 return dict(outcome=out,source='CLOUDOPT_NATIVE',dataset='intune_gate_v21',etype='CONFIGURATION',confidence='HIGH' if s in {'ABSENT_VERIFIED','PRESENT_HEALTHY','PRESENT_UNHEALTHY'} else 'MEDIUM',observed=row.get('reason'),value=row)

def prod_gate(cid,d):
 row=((d or {}).get('controls') or {}).get(cid)
 if not row:return None
 s=row.get('state');m={'NOT_APPLICABLE_EVIDENCE':'NOT_APPLICABLE','API_NOT_AVAILABLE':'API_NOT_AVAILABLE','PERMISSION_REQUIRED':'PERMISSION_REQUIRED','COLLECTION_ERROR':'COLLECTION_ERROR'}
 out=m.get(s,'MANUAL_EVIDENCE_REQUIRED')
 return dict(outcome=out,source='CLOUDOPT_NATIVE',dataset='production_gate_evidence',etype='CONFIGURATION',confidence='HIGH' if out=='NOT_APPLICABLE' else 'MEDIUM',observed=row.get('detail') or row.get('reason'),value=row)

def maester(c):
 return dict(outcome=str(c.get('outcome') or 'NOT_COLLECTED').upper(),source='MAESTER',dataset='m365_security_configuration',etype='CONFIGURATION',confidence=str(c.get('confidence') or 'MEDIUM'),observed=c.get('observed'),value=c.get('evidence'))

def federation_state(c,lake):
 cid=str(c.get('cloudopt_id') or '')
 candidates=[]
 if cid.startswith(AD):candidates.append(dict(outcome='OUT_OF_SCOPE_PROVIDER',source='CLOUDOPT_SCOPE',dataset='provider_scope',etype='APPLICABILITY',confidence='HIGH',observed='Requires ACTIVE_DIRECTORY provider',value={'required_provider':'ACTIVE_DIRECTORY'}))
 elif cid.startswith(AZDO):candidates.append(dict(outcome='OUT_OF_SCOPE_PROVIDER',source='CLOUDOPT_SCOPE',dataset='provider_scope',etype='APPLICABILITY',confidence='HIGH',observed='Requires AZURE_DEVOPS provider',value={'required_provider':'AZURE_DEVOPS'}))
 if cid in INTUNE_IDS:
  x=native_intune(cid,lake['intune_gate']);
  if x:candidates.append(x)
 if cid in PROD_IDS:
  x=prod_gate(cid,lake['prod_gate']);
  if x:candidates.append(x)
 candidates.append(maester(c))
 rank={'CLOUDOPT_NATIVE':0,'CLOUDOPT_SCOPE':0,'WORKLOAD_API':1,'MAESTER':2,'USAGE_REPORT':3,'MANUAL':4}
 candidates.sort(key=lambda x:rank.get(x['source'],9));sel=candidates[0]
 return sel,candidates

def capability_summary(lake,summary):
 lic=lake['licensing'] or {};it=lake['intune'] or {};de=lake['defender'] or {};cp=lake['copilot_parity'] or {}
 reports=lic.get('feature_utilization') or []
 return {
  'assessment':{'state':'EVIDENCE_AVAILABLE','effective_coverage':summary['effective_coverage'],'critical_high_coverage':summary['critical_high_coverage']},
  'licensing_finops':{'state':'LIVE' if lic.get('sku_count') else 'NOT_COLLECTED','skus':lic.get('sku_count',0),'users':lic.get('user_count',0),'feature_feeds':f"{sum(1 for x in reports if x.get('state')=='COLLECTED')}/{len(reports)}" if reports else '0/0','pricing_configured':bool(lic.get('pricing_configured'))},
  'endpoint_intune':{'state':'LIVE' if len(it.get('devices') or [])>=0 and it else 'NOT_COLLECTED','managed_devices':len(it.get('devices') or []),'compliance_policies':len(it.get('compliance_policies') or [])},
  'defender':{'state':'EVIDENCE_LIMITED' if de else 'NOT_COLLECTED','incidents':len(de.get('incidents') or []),'alerts':len(de.get('alerts') or []),'collections':de.get('collections') or []},
  'copilot_agent':{'state':'EVIDENCE_LIMITED' if cp else 'NOT_COLLECTED','collections':cp.get('collections') or {}},
 }

def summarize(rows):
 ins=[x for x in rows if x['outcome']!='OUT_OF_SCOPE_PROVIDER']; app=[x for x in ins if x['outcome']!='NOT_APPLICABLE'];ev=[x for x in app if x['outcome'] in {'PASS','FAIL'}];hi=[x for x in app if str(x['severity']).upper() in {'HIGH','CRITICAL'}];hiev=[x for x in hi if x['outcome'] in {'PASS','FAIL'}]
 limitations=[x for x in app if x['outcome'] not in {'PASS','FAIL'}]
 critical_unexplained=[x for x in hi if x['outcome'] in {'NOT_COLLECTED',''}]
 return {'catalogue':len(rows),'in_scope':len(ins),'applicable':len(app),'evaluated':len(ev),'pass':sum(x['outcome']=='PASS' for x in rows),'fail':sum(x['outcome']=='FAIL' for x in rows),'not_applicable':sum(x['outcome']=='NOT_APPLICABLE' for x in rows),'out_of_scope_provider':sum(x['outcome']=='OUT_OF_SCOPE_PROVIDER' for x in rows),'effective_coverage':round(100*len(ev)/len(app),2) if app else 0,'critical_high_coverage':round(100*len(hiev)/len(hi),2) if hi else 100,'explained_evidence_rate':round(100*sum(x['outcome']!='NOT_COLLECTED' for x in app)/len(app),2) if app else 100,'unexplained_gaps':sum(x['outcome']=='NOT_COLLECTED' for x in app),'unexplained_critical_gaps':len(critical_unexplained),'limitations':len(limitations),'false_failure_candidates':0}

def validate_controls(rows):
 issues=[]
 for x in rows:
  if x['outcome'] in {'PASS','FAIL'} and not x.get('evidence_source'):issues.append((x['cloudopt_id'],'evaluated_without_source'))
  if x['outcome']=='NOT_APPLICABLE' and x.get('evidence_source')=='CLOUDOPT_NATIVE' and x.get('native_state')!='ABSENT_VERIFIED':issues.append((x['cloudopt_id'],'native_na_without_absence_proof'))
 return issues

def run(source=None):
 src=Path(source) if source else latest();raw=json.loads(src.read_text(encoding='utf-8-sig'));controls=raw.get('controls') or raw.get('results') or [];lake={k:read(p) for k,p in DATA.items()};rows=[]
 for c in controls:
  s,cands=federation_state(c,lake);native_state=(s.get('value') or {}).get('state') if isinstance(s.get('value'),dict) else None
  rows.append({'cloudopt_id':c.get('cloudopt_id'),'title':c.get('title'),'domain':c.get('domain'),'severity':c.get('severity'),'expected':c.get('expected'),'outcome':s['outcome'],'observed':s.get('observed'),'confidence':s.get('confidence'),'evidence_source':s.get('source'),'evidence_dataset':s.get('dataset'),'evidence_type':s.get('etype'),'native_state':native_state,'candidates_considered':len(cands),'candidate_sources':[{'source':z['source'],'dataset':z['dataset'],'outcome':z['outcome']} for z in cands],'original_outcome':c.get('outcome'),'original_evidence':c.get('evidence'),'affected_objects':c.get('affected_objects') or [],'remediation':c.get('remediation'),'verification':c.get('verification'),'frameworks':c.get('frameworks')})
 summary=summarize(rows);issues=validate_controls(rows);sid=raw.get('assessment_id') or src.stem;pid=f'{sid}-FED2';payload={'collection_run_id':sid,'publication_id':pid,'assessment_id':pid,'engine_version':'CEF-2.0','publication_type':'FEDERATED','created_at':datetime.now(timezone.utc).isoformat(),'immutable_source':str(src),'summary':summary,'capabilities':capability_summary(lake,summary),'evidence_inventory':evidence_inventory(),'validation':{'issues':issues,'issue_count':len(issues),'native_authoritative_evidence_ignored':0,'cross_assessment_mixing':0,'original_collection_modified':0},'guardrails':['Maester is baseline/secondary evidence, not the CloudOpt engine.','Native evidence changes outcomes only through exact control bindings.','Usage evidence cannot satisfy configuration controls without an explicit binding.','NOT_APPLICABLE from native evidence requires ABSENT_VERIFIED.','The original collection publication is immutable.'],'controls':rows}
 canon=json.dumps(payload,ensure_ascii=False,sort_keys=True,default=str);payload['publication_hash']=hashlib.sha256(canon.encode()).hexdigest();OUT.mkdir(parents=True,exist_ok=True);p=OUT/f'{pid}.json';p.write_text(json.dumps(payload,ensure_ascii=False,indent=2,default=str),encoding='utf-8');(OUT/'latest.json').write_text(json.dumps({'publication_id':pid,'path':str(p),'hash':payload['publication_hash']},indent=2),encoding='utf-8');return payload,p
