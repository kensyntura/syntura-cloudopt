from __future__ import annotations
from datetime import datetime, timezone
from typing import Any

def _reason(test):
    code=str(test.get('ReasonCode') or '')
    detail=str(test.get('ReasonDetail') or test.get('ResultDetail',{}).get('SkippedReason') or '')
    text=(code+' '+detail).lower()
    if 'notapplicable' in text or 'does not apply' in text: return 'NOT_APPLICABLE'
    if 'permission' in text or 'access denied' in text: return 'PERMISSION_REQUIRED'
    if 'not connected' in text or 'connect' in text: return 'WORKLOAD_NOT_CONNECTED'
    if 'preview' in text: return 'PREVIEW_TEST_NOT_EXECUTED'
    return code or detail or 'UPSTREAM_TEST_NOT_EXECUTED'

def _translate(test):
    result=str(test.get('Result') or '').upper()
    if result=='PASSED': return 'COLLECTED', True, 100, None
    if result=='FAILED': return 'COLLECTED', False, 100, None
    if result=='INVESTIGATE': return 'MANUAL_EVIDENCE_REQUIRED', None, 0, 'UPSTREAM_INVESTIGATE'
    if result=='ERROR': return 'COLLECTION_ERROR', None, 0, 'UPSTREAM_ERROR'
    reason=_reason(test)
    if reason=='NOT_APPLICABLE': return 'NOT_COLLECTED', None, 0, 'UPSTREAM_NOT_APPLICABLE'
    return 'NOT_COLLECTED', None, 0, reason

def adapt(security: dict[str,Any], mappings: dict[str,Any]):
    tests={str(t.get('Id')):t for t in security.get('Tests',[]) if t.get('Id')}
    evidence={}
    services=set()
    for control_id,spec in mappings.items():
        workload=spec.get('workload','m365'); services.add(workload)
        ids=spec.get('test_ids',[])
        selected=[tests[x] for x in ids if x in tests]
        if not ids:
            evidence[control_id]={'state':'NOT_COLLECTED','confidence':0,'observed':None,'reason':'NO_APPROVED_UPSTREAM_MAPPING','provenance':[]}; continue
        if len(selected)!=len(ids):
            missing=[x for x in ids if x not in tests]
            evidence[control_id]={'state':'NOT_COLLECTED','confidence':0,'observed':None,'reason':'UPSTREAM_TEST_NOT_FOUND:'+','.join(missing),'provenance':[]}; continue
        translated=[_translate(t) for t in selected]
        provenance=[]
        for t in selected:
            provenance.append({'test_id':t.get('Id'),'upstream_result':t.get('Result'),'title':t.get('Title'),'source':t.get('Source'),
                'suite':t.get('Suite'),'help_url':t.get('HelpUrl'),'reason_code':t.get('ReasonCode'),'reason_detail':t.get('ReasonDetail'),
                'result_detail':t.get('ResultDetail'),'severity':t.get('Severity'),'product':t.get('Product'),'block':t.get('Block')})
        if any(x[0] != 'COLLECTED' for x in translated):
            bad=next(x for x in translated if x[0]!='COLLECTED')
            evidence[control_id]={'state':bad[0],'confidence':bad[2],'observed':None,'reason':bad[3],'provenance':provenance}; continue
        values=[x[1] for x in translated]
        aggregation=spec.get('aggregation','all_must_pass')
        observed=all(values) if aggregation=='all_must_pass' else any(values)
        evidence[control_id]={'state':'COLLECTED','confidence':min(x[2] for x in translated),'observed':observed,'reason':None,
            'source':'Maester/ORCA canonical adapter','collector':'cloudopt-m365-maester','provenance':provenance}
    rid=security.get('RunMetadata',{}).get('RunId') or security.get('ExecutedAt') or datetime.now(timezone.utc).isoformat()
    return {'context':{'assessment_id':str(rid),'tenant_id':security.get('TenantId'),'tenant_name':security.get('TenantName'),
        'services':sorted(services),'source_schema_version':security.get('SchemaVersion'),'catalog_version':security.get('CatalogVersion')},
        'upstream_evidence':evidence}
