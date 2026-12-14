from __future__ import annotations
import json
from collections import Counter
from pathlib import Path
from .trust_api import trust
BASE=Path(__file__).resolve().parents[2];LIVE=BASE/'data'/'m365_defender_live.json'
def build():
    t=trust();data=json.loads(LIVE.read_text(encoding='utf-8-sig')) if LIVE.exists() else {};w=t.get('workloads',{}).get('defender') or {};inc=data.get('incidents',[]);alerts=data.get('alerts',[])
    severity=Counter(str(x.get('severity') or 'unknown').lower() for x in inc);status=Counter(str(x.get('status') or 'unknown').lower() for x in inc)
    high=[x for x in inc if str(x.get('severity')).lower()=='high' and str(x.get('status')).lower() not in ('resolved','redirected')]
    findings=[]
    if high:findings.append({'type':'OPEN_HIGH_SEVERITY_INCIDENTS','severity':'HIGH','count':len(high),'recommendation':'Review active high-severity Defender XDR incidents and confirm ownership, containment and resolution status.'})
    collections=data.get('collections',[]);limitations=[x for x in collections if x.get('state')!='COLLECTED']
    coverage=float(w.get('coverage') or 0);state='READY' if coverage>=90 and not high and not limitations else 'EVIDENCE_LIMITED'
    return {'release':'0.5.4-r12-defender','assessment_id':t.get('assessment_id'),'state':state,'assessment_coverage':coverage,'assessment_evaluated':w.get('evaluated',0),'assessment_total':w.get('total',0),'assessment_gaps':w.get('gaps',0),'assessment_critical_gaps':w.get('critical_gaps',0),'products':[{'name':'Defender XDR','state':'CONNECTED' if any(x.get('name')=='xdr_incidents' and x.get('state')=='COLLECTED' for x in collections) else 'LIMITED'},{'name':'Defender for Endpoint','state':'CAPABILITY_DISCOVERY_REQUIRED'},{'name':'Defender for Identity','state':'CAPABILITY_DISCOVERY_REQUIRED'},{'name':'Defender for Office 365','state':'ASSESSMENT_EVIDENCE_AVAILABLE'},{'name':'Defender for Cloud Apps','state':'CAPABILITY_DISCOVERY_REQUIRED'},{'name':'App Governance','state':'CAPABILITY_DISCOVERY_REQUIRED'}],'incident_count':len(inc),'alert_count':len(alerts),'incident_severity':dict(severity),'incident_status':dict(status),'open_high_severity':len(high),'collections':collections,'limitations':limitations,'findings':findings,'incidents':inc[:100],'guardrails':['Unavailable Defender capabilities remain explicit limitations, not FAIL outcomes.','Incident counts reflect the accessible retention window and RBAC scope.','Defender remediation remains review-only.']}
