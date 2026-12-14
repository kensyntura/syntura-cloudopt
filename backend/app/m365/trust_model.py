from __future__ import annotations
from collections import Counter, defaultdict

def _u(v): return str(v or '').upper().replace(' ','_')
def _sev(row): return _u(row.get('severity') or 'MEDIUM')
def build_trust(r6:dict, r7:dict, semantics:dict|None=None):
    controls=r7.get('controls') or r6.get('controls') or []
    s=r7.get('summary') or r6.get('summary') or {}
    evaluated=int(s.get('evaluated',0)); passed=int(s.get('pass',0)); failed=int(s.get('fail',0)); total=int(s.get('catalogue',len(controls))); oos=int(s.get('out_of_scope',0)); in_scope=int(s.get('in_scope_population', max(0,total-oos)))
    posture=round(100*passed/evaluated,2) if evaluated else None
    coverage=round(100*evaluated/in_scope,2) if in_scope else 0
    reasons=Counter(); workloads=defaultdict(lambda:{'total':0,'evaluated':0,'gaps':0,'critical_gaps':0})
    sem_by_id={x.get('control_id'):x for x in (semantics or {}).get('rows',[])}
    critical_total=critical_eval=0
    for row in controls:
        if row.get('scope_state')=='OUT_OF_SCOPE': continue
        product=row.get('product_family') or 'microsoft-365'; w=workloads[product];w['total']+=1
        outcome=_u(row.get('outcome'))
        if _sev(row) in {'CRITICAL','HIGH'}: critical_total+=1
        if outcome in {'PASS','FAIL'}:
            w['evaluated']+=1
            if _sev(row) in {'CRITICAL','HIGH'}:critical_eval+=1
            continue
        w['gaps']+=1
        if _sev(row) in {'CRITICAL','HIGH'}:w['critical_gaps']+=1
        cid=row.get('cloudopt_id') or row.get('control_id'); reason=(sem_by_id.get(cid) or {}).get('classification') or row.get('closure_reason') or row.get('reconciliation_reason') or 'EVIDENCE_NOT_COLLECTED';reasons[reason]+=1
    critical_cov=round(100*critical_eval/critical_total,2) if critical_total else 100
    # confidence rewards verified semantics but never treats unavailable evidence as evaluated.
    explained=sum(v for k,v in reasons.items() if k!='EVIDENCE_NOT_COLLECTED')
    gaps=max(0,in_scope-evaluated); explained_ratio=(explained/gaps) if gaps else 1
    confidence=round(min(100, coverage*0.75 + critical_cov*0.20 + explained_ratio*100*0.05),2)
    blockers=[]
    if coverage<90:blockers.append(f'Effective evidence coverage {coverage}% is below the 90% production gate.')
    if critical_cov<90:blockers.append(f'Critical/high evidence coverage {critical_cov}% is below 90%.')
    if reasons.get('PERMISSION_REQUIRED',0): blockers.append(f"{reasons['PERMISSION_REQUIRED']} control(s) require additional permission evidence.")
    if reasons.get('WORKLOAD_NOT_CONNECTED',0): blockers.append(f"{reasons['WORKLOAD_NOT_CONNECTED']} control(s) belong to disconnected workloads.")
    if reasons.get('EVIDENCE_NOT_COLLECTED',0): blockers.append(f"{reasons['EVIDENCE_NOT_COLLECTED']} in-scope control(s) remain unexplained evidence gaps.")
    state='PUBLICATION_READY' if coverage>=90 and critical_cov>=90 and not reasons.get('PERMISSION_REQUIRED',0) and not reasons.get('EVIDENCE_NOT_COLLECTED',0) else 'EVIDENCE_LIMITED'
    for k,w in workloads.items():
        w['coverage']=round(100*w['evaluated']/w['total'],2) if w['total'] else 0
        w['state']='READY' if w['coverage']>=90 else 'EVIDENCE_LIMITED'
    return {'release':'0.5.4-r10','assessment_id':r7.get('assessment_id') or r6.get('assessment_id'),'posture':posture,'effective_coverage':coverage,'raw_coverage':round(100*evaluated/total,2) if total else 0,'assessment_confidence':confidence,'critical_evidence_coverage':critical_cov,'publication_state':state,'population':{'catalogue':total,'out_of_scope':oos,'in_scope':in_scope,'evaluated':evaluated,'gaps':gaps,'pass':passed,'fail':failed},'limitation_reasons':dict(reasons),'workloads':dict(workloads),'blockers':blockers,'principles':['Missing evidence never becomes FAIL.','OUT_OF_SCOPE remains distinct from NOT_APPLICABLE.','Security posture uses evaluated controls only.','Coverage may improve only from evaluated evidence or verified assessment semantics.']}
