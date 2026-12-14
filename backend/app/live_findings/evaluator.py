from datetime import datetime, timezone

def evaluate_projection(p):
    ident=p.get('m365_identity',{}); meta=p.get('integration',{}).get('m365_identity',{})
    tenant=meta.get('tenant',{}); confidence=int(meta.get('confidence',0) or 0)
    findings=[]
    def add(cid,title,severity,outcome,observed,expected,remediation,affected=None):
        findings.append({'id':cid,'control_id':cid,'title':title,'provider':'Microsoft 365','domain':'Identity & Access','severity':severity,'outcome':outcome,'confidence':confidence,'source':'LIVE','tenant':tenant,'observed':observed,'expected':expected,'remediation':remediation,'affected_objects':affected or [],'frameworks':['CloudOpt M365 Identity Baseline'],'evaluated_at':datetime.now(timezone.utc).isoformat()})
    # These are evidence-derived inventory findings only. Do not infer MFA posture from counts.
    guests=int(ident.get('guests',0) or 0)
    if guests>0:
        add('CO-M365-ID-GUEST-001','Guest identities require lifecycle review','Medium','MANUAL_REVIEW',f'{guests} guest identities were collected in the live tenant.','Guest access has a documented owner, purpose, review cycle and expiry where appropriate.','Review guest lifecycle, sponsorship, access reviews and stale guest removal.',[{'type':'GuestPopulation','count':guests}])
    roles=int(ident.get('role_assignments',0) or 0)
    if roles>0:
        add('CO-M365-ID-ROLE-001','Privileged role assignments require governance review','High','MANUAL_REVIEW',f'{roles} directory role assignments were collected.','Privileged roles use least privilege, appropriate assignment duration and periodic review.','Review standing privileged assignments, eligible assignment where supported, ownership and access review.',[{'type':'RoleAssignments','count':roles}])
    apps=int(ident.get('applications',0) or 0)
    if apps>0:
        add('CO-M365-ID-APP-001','Enterprise application inventory requires governance review','Medium','MANUAL_REVIEW',f'{apps} applications were collected in the live identity inventory.','Applications have accountable owners, reviewed permissions, credential hygiene and lifecycle governance.','Review application ownership, consent, permissions, credentials and stale applications.',[{'type':'Applications','count':apps}])
    ca=int(ident.get('conditional_access_policies',0) or 0)
    if ca==0:
        add('CO-M365-ID-CA-001','Conditional Access evidence requires assessment','High','NOT_COLLECTED','No Conditional Access policy count is present in the normalized projection.','Conditional Access configuration evidence is available and evaluated against the CloudOpt baseline.','Confirm Policy.Read.All/effective access and recollect Conditional Access evidence.')
    return {'state':'LIVE','tenant':tenant,'confidence':confidence,'finding_count':len(findings),'findings':findings}
