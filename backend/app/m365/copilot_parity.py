from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from .copilot_readiness_production import build as base_readiness
BASE=Path(__file__).resolve().parents[2]
LIVE=BASE/'data'/'m365_copilot_parity_live.json'

def build():
    base=base_readiness()
    live=json.loads(LIVE.read_text(encoding='utf-8-sig')) if LIVE.exists() else {'collections':{},'entra':{},'power_platform':{},'copilot_studio':{},'agent365':{},'purview':{}}
    collections=live.get('collections',{})
    def collected(name): return (collections.get(name) or {}).get('state')=='COLLECTED'
    def score(names):
        if not names:return 0.0
        return round(100*sum(1 for n in names if collected(n))/len(names),2)
    parity={
      'identity_risk':{'score':score(['risky_users','risk_detections','conditional_access','authorization_policy','organization']),'sources':['risky_users','risk_detections','conditional_access','authorization_policy','organization']},
      'power_platform_governance':{'score':score(['power_platform_environments','power_platform_dlp']),'sources':['power_platform_environments','power_platform_dlp']},
      'copilot_studio':{'score':score(['copilot_studio_inventory']),'sources':['copilot_studio_inventory']},
      'agent365':{'score':score(['agent365_inventory']),'sources':['agent365_inventory']},
      'purview_governance':{'score':score(['purview_dlp','purview_labels']),'sources':['purview_dlp','purview_labels']},
    }
    blockers=list(base.get('blockers',[]))
    for k,v in parity.items():
        if v['score']<100: blockers.append({'dimension':k,'score':v['score'],'severity':'EVIDENCE','reason':'Specialized Copilot/agent governance evidence is incomplete or unavailable; this does not imply a failed control.'})
    rec=list(base.get('recommendations',[]))
    if parity['power_platform_governance']['score']<100:rec.append('Complete Power Platform environment and DLP governance collection before broad agent enablement.')
    if parity['copilot_studio']['score']<100:rec.append('Inventory Copilot Studio agents, owners, authentication, knowledge sources, actions/connectors and publication channels.')
    if parity['agent365']['score']<100:rec.append('Complete Agent 365 package/agent inventory and governance evidence when the tenant supports the required APIs and roles.')
    return {**base,'release':'0.5.4-r12-copilot-parity','parity_dimensions':parity,'parity_collections':collections,'blockers':blockers,'recommendations':rec,'live':live,'parity_principles':['Unavailable specialist APIs remain evidence limitations.','Agent inventory is not equivalent to agent safety.','Power Platform DLP and connector governance are treated as AI readiness evidence.','Identity risk and Conditional Access remain first-class Copilot readiness evidence.']}
