from __future__ import annotations
import json, uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from app.cloudopt_execution.paths import data_root
DATA=data_root()
PROMOTED=DATA/'azure_mass_promotion'/'promoted_library.json'
BINDINGS=DATA/'azure_universal_binding'/'bindings.json'
FED=DATA/'azure_evidence_federation'/'latest.json'
LEGACY_BIND=DATA/'azure_universal_binding'/'latest.json'
OUT=DATA/'azure_product_resolution'; LATEST=OUT/'latest.json'
VALID={'PASS','FAIL','PARTIAL','NOT_APPLICABLE','NOT_COLLECTED','NOT_VERIFIABLE','PERMISSION_REQUIRED','ERROR'}

def read(p):
    if not p.exists(): return {}
    return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def now(): return datetime.now(timezone.utc).isoformat()
def _sources(fed):
    raw=fed.get('sources') or fed.get('evidence') or []
    if isinstance(raw,dict): return raw
    out={}
    for x in raw:
        if isinstance(x,dict): out[str(x.get('key') or x.get('name') or x.get('source') or '')]=x
    return out
def _source_state(src):
    s=str((src or {}).get('state') or (src or {}).get('status') or 'NOT_COLLECTED').upper()
    return s if s in {'COLLECTED','PARTIAL','NOT_COLLECTED','NOT_VERIFIABLE','PERMISSION_REQUIRED','ERROR','NOT_APPLICABLE'} else 'NOT_COLLECTED'
def _required_sources(binding): return sorted({str(x.get('source')) for x in (binding.get('bindings') or []) if x.get('source')})
def _applies(c,types):
    pack=c.get('service_pack'); pats=((c.get('applicability') or {}).get('resource_types') or [])
    if pack=='core' or not pats: return True
    return any(any(t==str(p).lower() or t.startswith(str(p).lower()) for p in pats) for t in types)
def _map_source(name,sources):
    aliases={'azure.resource_graph':['resource_graph','inventory'],'azure.policy':['policy','governance'],'azure.advisor':['advisor'],'azure.defender_for_cloud':['defender_assessments','defender_score','defender'],'azure.cost_management':['cost_management','cost'],'azure.monitor':['monitor_alerts','diagnostic_settings'],'microsoft.entra':['entra','rbac','pim'],'azure.recovery':['backup'],'cloudopt.workload_context':['workload_context']}
    for k in aliases.get(name,[name]):
        if k in sources:return sources[k]
    return {}
def _legacy_results(): return {x.get('control_id'):x for x in (read(LEGACY_BIND).get('results') or [])}
def _legacy_state(r):
    if not r:return None
    s=str(r.get('state') or '').upper()
    return s if s in {'PASS','FAIL','PARTIAL','NOT_APPLICABLE'} else None

def run_resolution():
    promoted=read(PROMOTED); binds=read(BINDINGS); fed=read(FED)
    controls=promoted.get('controls') or []; bindings={x.get('control_id'):x for x in (binds.get('bindings') or [])}; sources=_sources(fed)
    inventory=_map_source('azure.resource_graph',sources)
    data=inventory.get('data') or inventory.get('payload') or {}
    resources=(data.get('resources') if isinstance(data,dict) else None) or ((fed.get('canonical') or {}).get('inventory') or {}).get('resources') or []
    types={str(x.get('type') or '').lower() for x in resources if isinstance(x,dict)}
    legacy=_legacy_results(); results=[]
    for c in controls:
        cid=c.get('control_id'); b=bindings.get(cid) or {}; required=_required_sources(b)
        if not _applies(c,types): state='NOT_APPLICABLE'; reason='SERVICE_PACK_NOT_DEPLOYED'
        else:
            states=[_source_state(_map_source(s,sources)) for s in required]
            if any(s=='ERROR' for s in states): state='ERROR'; reason='EVIDENCE_SOURCE_ERROR'
            elif any(s=='PERMISSION_REQUIRED' for s in states): state='PERMISSION_REQUIRED'; reason='EVIDENCE_PERMISSION_REQUIRED'
            elif any(s=='NOT_VERIFIABLE' for s in states): state='NOT_VERIFIABLE'; reason='CUSTOMER_OR_ORGANIZATIONAL_EVIDENCE_REQUIRED'
            elif any(s=='NOT_COLLECTED' for s in states): state='NOT_COLLECTED'; reason='REQUIRED_EVIDENCE_NOT_COLLECTED'
            else:
                ls=_legacy_state(legacy.get(cid))
                if ls in {'PASS','FAIL','PARTIAL'}: state=ls; reason=str(legacy[cid].get('reason_code') or 'EXISTING_DETERMINISTIC_RESULT')
                else: state='PARTIAL'; reason='EVIDENCE_AVAILABLE_EVALUATOR_RESOLUTION_REQUIRED'
        results.append({'control_id':cid,'pillar':c.get('pillar'),'service_pack':c.get('service_pack'),'title':c.get('title'),'state':state,'reason_code':reason,'required_sources':required})
    counts=Counter(x['state'] for x in results); catalogue=len(results); applicable=catalogue-counts['NOT_APPLICABLE']; resolved=counts['PASS']+counts['FAIL']; assisted=resolved+counts['PARTIAL']
    metrics={'catalogue':catalogue,'applicable':applicable,'resolved':resolved,'partial':counts['PARTIAL'],'unresolved':applicable-resolved-counts['PARTIAL'],'counts':dict(counts),'catalogue_disposition_pct':round(sum(counts.values())/catalogue*100,2) if catalogue else 100.0,'applicability_coverage_pct':round(applicable/catalogue*100,2) if catalogue else 100.0,'resolved_evidence_coverage_pct':round(resolved/applicable*100,2) if applicable else 100.0,'evidence_assisted_coverage_pct':round(assisted/applicable*100,2) if applicable else 100.0,'reconciled':sum(counts.values())==catalogue,'truth_guardrail':'PARTIAL contributes to evidence-assisted coverage but never to resolved evidence coverage.'}
    by=defaultdict(Counter)
    for x in results: by[str(x.get('pillar'))][x['state']]+=1
    doc={'release':'CloudOpt Azure 1.0 Product Integration Build 3','run_id':'AZRES-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8],'generated_at':now(),'provider':'azure','frozen_assets':{'promoted_controls':len(controls),'universal_bindings':len(bindings)},'evidence_federation_run_id':fed.get('run_id'),'coverage':metrics,'by_pillar':{k:dict(v) for k,v in by.items()},'results':results,'state':'PASS' if catalogue==4144 and len(bindings)==4144 and metrics['reconciled'] else 'FAIL'}
    write(LATEST,doc); return doc
