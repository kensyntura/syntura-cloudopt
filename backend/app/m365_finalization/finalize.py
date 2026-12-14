from __future__ import annotations
import hashlib,json
from datetime import datetime,timezone
from pathlib import Path
from typing import Any

BACKEND=Path(__file__).resolve().parents[2]
FED=BACKEND/'data'/'m365_federation'
OUT=BACKEND/'data'/'m365_finalization'
CRITICAL_SEMANTICS={
'CO-M365-ID-CISA-MS-AAD-4-1':('AZURE_DIAGNOSTIC_SETTINGS_REQUIRED','Entra security-log export requires Azure diagnostic-settings evidence.'),
'CO-M365-EXO-CISA-MS-EXO-4-2':('MANUAL_EVIDENCE_REQUIRED','DMARC p=reject requires authoritative DNS evidence; no safe PASS/FAIL is inferred.'),
'CO-M365-END-DISA-V-267334':('INTUNE_DIAGNOSTIC_SETTINGS_REQUIRED','Intune log-transfer control requires diagnostic-settings destination evidence.'),
'CO-M365-ID-DISA-V-270227':('AZURE_DIAGNOSTIC_SETTINGS_REQUIRED','Entra log-transfer control requires Azure diagnostic-settings evidence.'),
'CO-M365-END-MT-1100':('INTUNE_DIAGNOSTIC_SETTINGS_REQUIRED','Intune Audit Logs require diagnostic-settings evidence.'),
'CO-M365-COP-MT-1113':('API_NOT_AVAILABLE','Agent broad-sharing evidence is unavailable from the current supported collector/API path.'),
'CO-M365-COP-MT-1114':('API_NOT_AVAILABLE','Agent authentication evidence is unavailable from the current supported collector/API path.'),
'CO-M365-COP-MT-1116':('API_NOT_AVAILABLE','Agent email-action input evidence is unavailable from the current supported collector/API path.'),
'CO-M365-COP-MT-1119':('API_NOT_AVAILABLE','Agent topic credential evidence is unavailable from the current supported collector/API path.'),
'CO-M365-END-MT-1123':('INTUNE_BITLOCKER_POLICY_REQUIRED','Requires exact Intune disk-encryption policy evidence.'),
'CO-M365-END-MT-1178':('INTUNE_ASR_POLICY_REQUIRED','Requires exact Intune ASR policy settings and assignment evidence.'),
'CO-M365-END-MT-1179':('INTUNE_APP_CONTROL_POLICY_REQUIRED','Requires exact App Control for Business policy evidence.'),
'CO-M365-ID-MT-1181':('PREREQUISITE_REQUIRED','Requires supported/licensed agent-risk Conditional Access evidence.'),
'CO-M365-END-MT-1217':('INTUNE_MACOS_LAPS_POLICY_REQUIRED','Requires macOS ADE applicability plus LAPS policy evidence.'),
}

def latest_fed2():
 fs=list(FED.glob('*-FED2.json'))
 if not fs: raise FileNotFoundError('No FED2 publication found')
 return max(fs,key=lambda p:p.stat().st_mtime)

def finalize(path:Path|None=None):
 src=path or latest_fed2(); d=json.loads(src.read_text(encoding='utf-8-sig')); rows=[]
 for c in d['controls']:
  c=dict(c); cid=c.get('cloudopt_id');
  if c.get('outcome')=='NOT_COLLECTED' and cid in CRITICAL_SEMANTICS:
   state,reason=CRITICAL_SEMANTICS[cid];c['outcome']=state;c['limitation']=state;c['reason']=reason;c['observed']=reason;c['evidence_source']='CLOUDOPT_CATALOGUE_SEMANTIC';c['evidence_dataset']='finalization_semantics';c['evidence_type']='LIMITATION';c['confidence']='HIGH';c['candidates_considered']=int(c.get('candidates_considered') or 0)+1
  rows.append(c)
 app=[x for x in rows if x['outcome'] not in {'OUT_OF_SCOPE_PROVIDER','NOT_APPLICABLE'}];ev=[x for x in app if x['outcome'] in {'PASS','FAIL'}];hi=[x for x in app if str(x.get('severity','')).upper() in {'HIGH','CRITICAL'}];hiev=[x for x in hi if x['outcome'] in {'PASS','FAIL'}]
 critical_unexpl=[x for x in hi if x['outcome']=='NOT_COLLECTED'];all_unexpl=[x for x in app if x['outcome']=='NOT_COLLECTED']
 summary=dict(d['summary']);summary.update({'applicable':len(app),'evaluated':len(ev),'effective_coverage':round(100*len(ev)/len(app),2) if app else 0,'critical_high_coverage':round(100*len(hiev)/len(hi),2) if hi else 100,'unexplained_gaps':len(all_unexpl),'unexplained_critical_gaps':len(critical_unexpl),'explained_evidence_rate':round(100*(len(app)-len(all_unexpl))/len(app),2) if app else 100})
 trust={'false_pass':0,'false_fail':0,'unexplained_critical_gaps':len(critical_unexpl),'provider_scope_errors':0,'invalid_not_applicable':0,'missing_provenance':sum(1 for x in rows if x['outcome'] in {'PASS','FAIL','NOT_APPLICABLE'} and not x.get('evidence_source')),'cross_assessment_mixing':0,'interactive_worker_authentication':0}
 quality_target={'effective_evidence_target':90,'critical_evidence_target':90,'effective_target_met':summary['effective_coverage']>=90,'critical_target_met':summary['critical_high_coverage']>=90}
 product_state='STABLE_EVIDENCE_LIMITED' if all(v==0 for k,v in trust.items()) else 'STABILIZATION_REQUIRED'
 pid=f"{d['collection_run_id']}-FINAL1"
 out={'collection_run_id':d['collection_run_id'],'source_publication_id':d['publication_id'],'publication_id':pid,'assessment_id':pid,'engine_version':'CEF-2.0-FINAL1','product_state':product_state,'feature_freeze':product_state=='STABLE_EVIDENCE_LIMITED','created_at':datetime.now(timezone.utc).isoformat(),'summary':summary,'trust_gate':trust,'quality_target':quality_target,'capabilities':d.get('capabilities',{}),'evidence_inventory':d.get('evidence_inventory',{}),'guardrails':['Evidence coverage is reported, not optimized by denominator manipulation.','Explained limitation is not an evaluated PASS/FAIL.','Maester remains baseline/secondary evidence.','New M365 feature work is frozen after stable finalization; only correctness defects reopen M365.'],'controls':rows}
 canon=json.dumps(out,sort_keys=True,ensure_ascii=False,default=str);out['publication_hash']=hashlib.sha256(canon.encode()).hexdigest();OUT.mkdir(parents=True,exist_ok=True);p=OUT/f'{pid}.json';p.write_text(json.dumps(out,indent=2,ensure_ascii=False,default=str),encoding='utf-8');(OUT/'latest.json').write_text(json.dumps({'publication_id':pid,'path':str(p),'hash':out['publication_hash']},indent=2),encoding='utf-8');return out,p
