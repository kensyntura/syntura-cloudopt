from __future__ import annotations
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from app.cloudopt_execution.paths import data_root
DATA=data_root()
OUT=DATA/'cloudopt_integrity_gate'; LATEST=OUT/'latest.json'
RES=DATA/'azure_product_resolution'/'latest.json'; FED=DATA/'azure_evidence_federation'/'latest.json'; FW=DATA/'azure_framework_mapping'/'latest.json'
COMPLETE=DATA/'azure_complete_control_library'/'library.json'; PROMOTED=DATA/'azure_mass_promotion'/'promoted_library.json'; BIND=DATA/'azure_universal_binding'/'bindings.json'
def read(p, default=None):
    if not p.exists(): return {} if default is None else default
    return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def count(doc,*keys):
    for k in keys:
        v=doc.get(k)
        if isinstance(v,list): return len(v)
    return int((doc.get('summary') or {}).get('controls') or 0)
def run_gate(provider='azure'):
    complete,promoted,bindings=read(COMPLETE),read(PROMOTED),read(BIND); fed,res,fw=read(FED),read(RES),read(FW)
    c=count(complete,'controls'); p=count(promoted,'controls'); b=count(bindings,'bindings','results')
    cov=res.get('coverage') or {}; catalogue=int(cov.get('catalogue') or 0); applicable=int(cov.get('applicable') or 0); resolved=int(cov.get('resolved') or 0); partial=int(cov.get('partial') or 0)
    resolved_pct=float(cov.get('resolved_evidence_coverage_pct') or 0); assisted_pct=float(cov.get('evidence_assisted_coverage_pct') or 0)
    fsum=fed.get('summary') or {}; sources=int(fsum.get('sources') or 0); fcounts=fsum.get('counts') or {}
    registry=int(fw.get('registry_records') or 0); mcsb=int(fw.get('mcsb_v1_atomic') or 0); stable=int(fw.get('stable_records') or 0); preview=int(fw.get('preview_records') or 0)
    gates=[]
    def gate(name,ok,detail,blocking=True): gates.append({'name':name,'pass':bool(ok),'blocking':blocking,'detail':detail})
    gate('catalogue_integrity', c==p==b==catalogue==4144, {'complete':c,'promoted':p,'bindings':b,'resolved_catalogue':catalogue})
    gate('resolution_reconciliation', bool(cov.get('reconciled')) and applicable==resolved+partial, {'applicable':applicable,'resolved':resolved,'partial':partial})
    gate('coverage_truth', resolved_pct<=assisted_pct<=100.0, {'resolved_pct':resolved_pct,'assisted_pct':assisted_pct})
    gate('evidence_federation', sources==16 and bool(fsum.get('reconciled')), {'sources':sources,'counts':fcounts})
    gate('framework_integrity', registry==209 and mcsb==86 and stable+preview==registry and bool(fw.get('reconciled')), {'registry':registry,'mcsb_v1_atomic':mcsb,'stable':stable,'preview':preview})
    # Evidence gaps remain explicit. They make readiness conditional, not failed, unless structural gates fail.
    unavailable=sum(int(v) for k,v in fcounts.items() if k!='COLLECTED')
    evidence_gaps=[{'state':k,'count':int(v)} for k,v in fcounts.items() if k!='COLLECTED' and int(v)>0]
    unsupported=[]
    structural_fail=[g for g in gates if g['blocking'] and not g['pass']]
    state='BLOCKED' if structural_fail else ('CONDITIONAL' if unavailable or partial else 'READY')
    doc={'release':'CloudOpt Azure 1.0 Product Integration Build 5','generated_at':datetime.now(timezone.utc).isoformat(),'provider':provider,'state':state,'gates':gates,
         'technical':{'catalogue':catalogue,'applicable':applicable,'resolved':resolved,'partial':partial,'resolved_evidence_coverage_pct':resolved_pct,'evidence_assisted_coverage_pct':assisted_pct},
         'evidence':{'sources':sources,'counts':fcounts,'gaps':evidence_gaps,'unavailable_sources':unavailable},
         'frameworks':{'snapshot_records':registry,'mcsb_v1_atomic':mcsb,'stable_records':stable,'preview_records':preview,'global_completeness_claim':False},
         'unsupported_services':unsupported,
         'truth_guardrail':'Missing, partial, permission-limited, not-verifiable, or errored evidence remains explicit and never becomes PASS or FAIL.',
         'reconciled':not structural_fail}
    write(LATEST,doc); return doc
def latest(): return read(LATEST)
