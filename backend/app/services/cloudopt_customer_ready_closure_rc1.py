from collections import Counter

def classify_partial(r):
    reason=str(r.get('reason_code') or '')
    if reason=='EVIDENCE_REQUIRED:customer_evidence': return 'CUSTOMER_ACTION_REQUIRED'
    if reason in {'METRIC_THRESHOLD_METADATA_REQUIRED','RBAC_SEMANTIC_CRITERIA_REQUIRED','PROPERTY_THRESHOLD_METADATA_REQUIRED'}: return 'DEFINITION_REQUIRED'
    if reason in {'BACKUP_SCOPE_EVIDENCE_INCOMPLETE','NETWORK_SEMANTIC_CRITERIA_REQUIRED','RELATIONSHIP_MAPPING_REQUIRED','COST_OPPORTUNITY_REQUIRES_UTILIZATION'}: return 'RELATIONSHIP_REQUIRED'
    if reason.startswith('EVIDENCE_REQUIRED:'): return 'EVIDENCE_REQUIRED'
    return 'UNCLASSIFIED_PARTIAL'

def build_readiness(doc):
    active=[r for r in doc.get('results',[]) if r.get('catalogue_state')=='ACTIVE']
    applicable=[r for r in active if r.get('state')!='NOT_APPLICABLE']
    partial=[r for r in applicable if r.get('state')=='PARTIAL']
    categories=Counter(classify_partial(r) for r in partial)
    machine=[r for r in applicable if not (r.get('state')=='PARTIAL' and classify_partial(r) in {'CUSTOMER_ACTION_REQUIRED','DEFINITION_REQUIRED'})]
    machine_resolved=[r for r in machine if r.get('state') in {'PASS','FAIL'}]
    machine_pct=round(len(machine_resolved)/len(machine)*100,2) if machine else 100.0
    classification_complete=all(classify_partial(r)!='UNCLASSIFIED_PARTIAL' for r in partial)
    truth=doc.get('truth_quality') or {}
    truth_ok=truth.get('pass_without_evidence_basis',0)==0 and truth.get('fail_without_object_evidence',0)==0
    return {
      'schema':'cloudopt.azure.customer-ready-closure.rc1',
      'legacy_coverage_pct':(doc.get('assessment') or {}).get('resolved_evidence_coverage_pct'),
      'machine_verifiable_population':len(machine),'machine_verifiable_resolved':len(machine_resolved),'machine_verifiable_coverage_pct':machine_pct,
      'partial_total':len(partial),'partial_classification':dict(categories),'classified_partial':len(partial)-categories.get('UNCLASSIFIED_PARTIAL',0),'unclassified_partial':categories.get('UNCLASSIFIED_PARTIAL',0),
      'gates':{
        'g1_registry_integrity': 'PASS' if (doc.get('registry_quality') or {}).get('reconciled') else 'BLOCKED',
        'g2_truth_evaluator_integrity': (doc.get('g2') or {}).get('state','BLOCKED'),
        'g3_machine_verifiable_evidence': 'PASS' if machine_pct>=90 else 'BLOCKED',
        'g4_applicable_controls_classified': 'PASS' if classification_complete else 'BLOCKED',
        'g5_unexplained_partial_zero': 'PASS' if categories.get('UNCLASSIFIED_PARTIAL',0)==0 else 'BLOCKED',
        'g6_truth_violations_zero': 'PASS' if truth_ok else 'BLOCKED'},
      'truth_guardrail':'Readiness classification never converts unresolved controls to PASS or FAIL and never invents thresholds. Customer/definition-required controls remain applicable and visible.'}
