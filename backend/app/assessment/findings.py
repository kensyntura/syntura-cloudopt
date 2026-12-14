from __future__ import annotations
import uuid

def create_findings(results):
    findings=[]
    for r in results:
        if r.outcome!='FAIL' or r.confidence < 90: continue
        findings.append({'finding_id':'F-'+uuid.uuid4().hex[:12],'control_id':r.control_id,'domain':r.domain,'severity':r.severity,
            'title':r.title,'status':'OPEN','confidence':r.confidence,'expected':r.expected,'observed':r.observed,
            'affected_objects':r.affected_objects,'evidence_ids':r.evidence_ids,'provenance':r.provenance,
            'remediation':r.remediation,'verification':r.verification})
    return findings
