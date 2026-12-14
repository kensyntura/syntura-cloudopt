from __future__ import annotations
import json, uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from .models import IntelligenceItem
from .prioritization import priority
from app.cloudopt_execution.paths import data_root

DATA=data_root()
GATE=DATA/'cloudopt_integrity_gate'/'latest.json'
RESOLUTION=DATA/'azure_product_resolution'/'latest.json'
FRAMEWORKS=DATA/'azure_framework_mapping'/'latest.json'
OUT=DATA/'cloudopt_customer_intelligence'
LATEST=OUT/'latest.json'

def now(): return datetime.now(timezone.utc).isoformat()
def read(path):
    if not path.exists(): raise RuntimeError(f'Required artifact missing: {path}')
    return json.loads(path.read_text(encoding='utf-8-sig'))
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False,default=str),encoding='utf-8')

def _evidence_refs(result):
    refs=[]
    for key in ('evidence_references','evidence_refs','provenance'):
        value=result.get(key)
        if isinstance(value,list):
            for x in value:
                if isinstance(x,str) and x.strip(): refs.append(x.strip())
                elif isinstance(x,dict):
                    v=x.get('id') or x.get('source') or x.get('key')
                    if v: refs.append(str(v))
    observed=result.get('observed')
    if isinstance(observed,dict):
        for k in ('resource_id','id','source','evidence_key'):
            if observed.get(k): refs.append(str(observed[k]))
    return sorted(set(refs))

def _mapping_index(framework_doc):
    idx={}
    for row in framework_doc.get('results') or framework_doc.get('mappings') or []:
        for cid in row.get('control_ids') or row.get('mapped_controls') or ([row.get('control_id')] if row.get('control_id') else []):
            idx.setdefault(str(cid),[]).append(str(row.get('source_id') or row.get('framework_id') or row.get('title') or 'framework'))
    return {k:sorted(set(v)) for k,v in idx.items()}

def _text(result,kind):
    title=result.get('title') or result.get('control_id') or 'Azure control'
    if kind=='CONFIRMED_FINDING': return f'Remediate the evidenced Azure control failure: {title}'
    if kind=='VERIFICATION_REQUIRED': return f'Collect control-specific evidence and complete verification for: {title}'
    if kind=='EVIDENCE_GAP': return f'Enable or authorize the required evidence source for: {title}'
    if kind=='CUSTOMER_ACTION_REQUIRED': return f'Complete the required customer or permission action for: {title}'
    if kind=='CUSTOMER_ATTESTATION_REQUIRED': return f'Provide documented customer attestation for: {title}'
    if kind=='ASSESSMENT_ERROR': return f'Resolve the evaluator or collection error and rerun: {title}'
    return f'Preserve the verified target state for: {title}'

def run_intelligence(provider='azure'):
    gate=read(GATE); resolution=read(RESOLUTION); framework=read(FRAMEWORKS) if FRAMEWORKS.exists() else {}
    if gate.get('state') not in {'READY','CONDITIONAL'}: raise RuntimeError('Build 5 integrity gate does not permit customer intelligence.')
    if gate.get('reconciled') is not True: raise RuntimeError('Build 5 integrity gate is not reconciled.')
    technical=gate.get('technical') or {}
    if technical.get('catalogue')!=4144: raise RuntimeError('Build 5 technical catalogue gate failed.')
    catalogue_gate=next((x for x in gate.get('gates',[]) if x.get('name')=='catalogue_integrity'),None)
    if not catalogue_gate or catalogue_gate.get('pass') is not True: raise RuntimeError('Build 5 catalogue integrity gate is not PASS.')
    detail=catalogue_gate.get('detail') or {}
    if any(detail.get(k)!=4144 for k in ('complete','promoted','bindings','resolved_catalogue')): raise RuntimeError('Build 5 frozen Azure asset reconciliation failed.')
    mapping=_mapping_index(framework); items=[]; source_counts=Counter(); invalid_confirmed=0
    for r in resolution.get('results') or []:
        state=str(r.get('state') or '').upper(); source_counts[state]+=1
        if state=='NOT_APPLICABLE': continue
        refs=_evidence_refs(r)
        if state=='FAIL' and refs: kind='CONFIRMED_FINDING'
        elif state in {'FAIL','PARTIAL'}: kind='VERIFICATION_REQUIRED'
        elif state=='NOT_COLLECTED': kind='EVIDENCE_GAP'
        elif state=='NOT_VERIFIABLE': kind='CUSTOMER_ATTESTATION_REQUIRED'
        elif state=='PERMISSION_REQUIRED': kind='CUSTOMER_ACTION_REQUIRED'
        elif state=='ERROR': kind='ASSESSMENT_ERROR'
        elif state=='PASS': kind='ASSURANCE'
        else: kind='VERIFICATION_REQUIRED'
        if kind=='CONFIRMED_FINDING' and (state!='FAIL' or not refs): invalid_confirmed+=1
        cid=str(r.get('control_id') or 'UNKNOWN'); severity=str(r.get('severity') or ('HIGH' if r.get('pillar') in {'Security','Reliability'} else 'MEDIUM')).upper(); confidence=int(r.get('confidence') or (100 if state in {'PASS','FAIL'} else 50))
        recommendation=r.get('recommendation'); recommendation=recommendation if isinstance(recommendation,str) else _text(r,kind)
        item=IntelligenceItem(
            item_id='AZINT-'+uuid.uuid4().hex[:12].upper(),provider=provider,scope=str(r.get('scope') or r.get('service_pack') or 'assessment'),item_type=kind,control_id=cid,title=str(r.get('title') or cid),pillar=str(r.get('pillar') or 'Unclassified'),severity=severity,priority=priority(severity,kind,confidence),reason_code=str(r.get('reason_code') or state),observed=r.get('observed'),evidence_references=refs,recommendation=recommendation,remediation=recommendation,verification=str(r.get('verification') or 'Recollect Azure evidence and rerun the deterministic CloudOpt evaluator.'),confidence=confidence,framework_mappings=mapping.get(cid,[])
        )
        items.append(item.to_dict())
    type_counts=Counter(x['item_type'] for x in items)
    confirmed=[x for x in items if x['item_type']=='CONFIRMED_FINDING']
    bad_confirmed=[x for x in confirmed if not x['evidence_references']]
    actionable=[x for x in items if x['item_type']!='ASSURANCE']
    actionable.sort(key=lambda x:(-x['priority'],x['control_id']))
    doc={
      'release':'CloudOpt Azure 1.0 Product Integration Build 6 FIXED','run_id':'AZINT-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8],'generated_at':now(),'provider':provider,'state':'PASS','integrity_gate':gate.get('state'),'catalogue':technical.get('catalogue'),'applicable':technical.get('applicable'),'resolved':technical.get('resolved'),'partial':technical.get('partial'),'resolved_evidence_coverage_pct':technical.get('resolved_evidence_coverage_pct'),'evidence_assisted_coverage_pct':technical.get('evidence_assisted_coverage_pct'),'summary':{'items':len(items),'confirmed_findings':len(confirmed),'verification_queue':type_counts['VERIFICATION_REQUIRED'],'evidence_gaps':type_counts['EVIDENCE_GAP'],'customer_actions':type_counts['CUSTOMER_ACTION_REQUIRED'],'customer_attestations':type_counts['CUSTOMER_ATTESTATION_REQUIRED'],'assessment_errors':type_counts['ASSESSMENT_ERROR'],'assurance_items':type_counts['ASSURANCE'],'by_type':dict(type_counts),'source_states':dict(source_counts)},'items':actionable+[x for x in items if x['item_type']=='ASSURANCE'],'truth_guardrails':{'confirmed_findings_require_fail':True,'confirmed_findings_require_evidence':True,'partial_to_confirmed':0,'not_collected_to_confirmed':0,'not_verifiable_to_confirmed':0,'permission_required_to_confirmed':0,'error_to_confirmed':0,'invalid_confirmed':invalid_confirmed+len(bad_confirmed)},'reconciled':len(items)==sum(type_counts.values()) and not invalid_confirmed and not bad_confirmed}
    write(LATEST,doc); return doc

def latest_intelligence(): return read(LATEST)
