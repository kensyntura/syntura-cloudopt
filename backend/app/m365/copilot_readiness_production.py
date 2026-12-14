from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from .trust_api import trust
BASE=Path(__file__).resolve().parents[2]; FIN=BASE/'data'/'m365_licensing_finops_live.json'

def _load(): return json.loads(FIN.read_text(encoding='utf-8-sig')) if FIN.exists() else {}
def _feed(fin,name):
    return next((x for x in fin.get('feature_utilization',[]) if x.get('feature')==name),{})
def build():
    t=trust(); fin=_load(); w=t.get('workloads',{})
    def cov(name): return float((w.get(name) or {}).get('coverage') or 0)
    spo=_feed(fin,'sharepoint'); od=_feed(fin,'onedrive'); teamsfeed=_feed(fin,'teams'); apps=_feed(fin,'m365_apps'); cop=_feed(fin,'copilot')
    # Assessment coverage supplies configuration assurance. Live feeds prove operational evidence exists.
    data_access_evidence=100.0 if int(spo.get('rows') or 0)>0 and int(od.get('rows') or 0)>0 else 0.0
    dimensions={
      'identity_access':{'score':cov('entra'),'weight':15,'source':'assessment','critical':True},
      'endpoint_management':{'score':cov('intune'),'weight':10,'source':'assessment','critical':True},
      'defender_security':{'score':cov('defender'),'weight':10,'source':'assessment','critical':True},
      'purview_data_protection':{'score':cov('purview'),'weight':15,'source':'assessment','critical':True},
      'sharepoint_onedrive_governance':{'score':round(cov('sharepoint')*.65+data_access_evidence*.35,2),'weight':25,'source':'assessment+live_activity','critical':True},
      'teams_collaboration':{'score':round(cov('teams')*.8+(100 if int(teamsfeed.get('rows') or 0)>0 else 0)*.2,2),'weight':10,'source':'assessment+live_activity','critical':False},
      'm365_apps_adoption_evidence':{'score':100.0 if int(apps.get('rows') or 0)>0 else 0.0,'weight':5,'source':'live_activity','critical':False},
      'licensing_usage_evidence':{'score':100.0 if fin.get('sku_count') and fin.get('user_count') else 0.0,'weight':5,'source':'live_graph','critical':False},
      'copilot_usage_evidence':{'score':100.0 if cop.get('state')=='COLLECTED' else 0.0,'weight':5,'source':'copilot_report','critical':False},
    }
    score=round(sum(v['score']*v['weight'] for v in dimensions.values())/sum(v['weight'] for v in dimensions.values()),2)
    blockers=[];recommendations=[]
    for k,v in dimensions.items():
        if v['critical'] and v['score']<90:blockers.append({'dimension':k,'score':v['score'],'severity':'CRITICAL' if v['score']<70 else 'HIGH','reason':'Critical readiness dimension is below the 90% publication target.'})
    if cov('sharepoint')==0 and int(spo.get('rows') or 0)>0:
        blockers.append({'dimension':'sharepoint_normalization','score':0,'severity':'HIGH','reason':'Live SharePoint activity exists, but assessment control mapping still reports 0% coverage. Configuration assurance remains unresolved.'})
        recommendations.append('Repair SharePoint assessment normalization and run governance/oversharing controls; do not infer governance readiness from activity alone.')
    if cop.get('state')!='COLLECTED':
        recommendations.append('Collect Copilot usage report when a supported/licensed Copilot population exists; current absence is an evidence limitation, not zero usage.')
    if cov('intune')<90:recommendations.append('Close critical Endpoint/Intune evidence gaps before broad Copilot enablement.')
    if cov('defender')<90:recommendations.append('Close remaining Defender prerequisites/permission gaps to strengthen AI security monitoring.')
    if cov('purview')>=90:recommendations.append('Maintain Purview sensitivity, DLP and audit controls as the governed data foundation for Copilot.')
    state='READY' if score>=90 and not [b for b in blockers if b['severity'] in ('HIGH','CRITICAL')] else 'PARTIAL'
    return {'release':'0.5.4-r12-copilot-production','assessment_id':t.get('assessment_id'),'state':state,'score':score,'dimensions':dimensions,'blockers':blockers,'recommendations':recommendations,'evidence':{'sharepoint_activity_rows':spo.get('rows',0),'onedrive_activity_rows':od.get('rows',0),'teams_activity_rows':teamsfeed.get('rows',0),'m365_apps_rows':apps.get('rows',0),'copilot_report_state':cop.get('state','NOT_COLLECTED'),'licensed_skus':fin.get('sku_count',0),'licensed_users':fin.get('user_count',0)},'principles':['Copilot respects existing Microsoft 365 permissions; readiness therefore treats data access governance as critical.','Operational activity is evidence of use, not evidence of secure governance.','Missing evidence never becomes a PASS.','Readiness recommendations remain review-only until remediation workflows are explicitly approved.']}
