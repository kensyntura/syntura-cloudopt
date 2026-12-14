from __future__ import annotations
import json
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from .trust_api import trust
BASE=Path(__file__).resolve().parents[2];LIVE=BASE/'data'/'m365_intune_live.json'
def build():
 t=trust();data=json.loads(LIVE.read_text(encoding='utf-8-sig')) if LIVE.exists() else {};dev=data.get('devices',[]);now=datetime.now(timezone.utc)
 os=Counter((x.get('operating_system') or 'Unknown') for x in dev); comp=Counter((x.get('compliance_state') or 'unknown') for x in dev); owner=Counter((x.get('managed_device_owner_type') or 'unknown') for x in dev)
 stale=[x for x in dev if x.get('last_sync_age_days') is not None and x['last_sync_age_days']>=30];very_stale=[x for x in dev if x.get('last_sync_age_days') is not None and x['last_sync_age_days']>=90];unencrypted=[x for x in dev if x.get('encrypted') is False];noncompliant=[x for x in dev if str(x.get('compliance_state')).lower() not in ('compliant','unknown','')];
 findings=[]
 if noncompliant:findings.append({'type':'NONCOMPLIANT_DEVICES','severity':'HIGH','count':len(noncompliant),'recommendation':'Review device compliance failures and remediate affected devices before relying on device compliance for Conditional Access or Copilot rollout.'})
 if very_stale:findings.append({'type':'STALE_DEVICES_90D','severity':'MEDIUM','count':len(very_stale),'recommendation':'Validate ownership and retire or clean up devices that have not synchronized for 90+ days.'})
 if unencrypted:findings.append({'type':'UNENCRYPTED_DEVICES','severity':'HIGH','count':len(unencrypted),'recommendation':'Confirm platform encryption policy and remediate devices reporting encryption disabled.'})
 wc=(t.get('workloads',{}).get('intune') or {});coverage=float(wc.get('coverage') or 0)
 state='READY' if coverage>=90 and not any(x['severity']=='HIGH' for x in findings) else 'EVIDENCE_LIMITED'
 return {'release':'0.5.4-r12-endpoint-intune','assessment_id':t.get('assessment_id'),'state':state,'assessment_coverage':coverage,'assessment_evaluated':wc.get('evaluated',0),'assessment_total':wc.get('total',0),'assessment_gaps':wc.get('gaps',0),'device_count':len(dev),'compliance':dict(comp),'operating_systems':dict(os),'ownership':dict(owner),'stale_30d':len(stale),'stale_90d':len(very_stale),'unencrypted':len(unencrypted),'noncompliant':len(noncompliant),'compliance_policy_count':len(data.get('compliance_policies',[])),'configuration_count':len(data.get('device_configurations',[])),'autopilot_count':len(data.get('autopilot_devices',[])),'collections':data.get('collections',[]),'findings':findings,'devices':dev,'guardrails':['Unavailable Intune evidence is disclosed, never converted to FAIL.','Device remediation remains review-only.','Inventory counts describe observed management data, not all physical devices in the organization.']}
