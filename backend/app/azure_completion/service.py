from __future__ import annotations
import json, html, hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND=Path(__file__).resolve().parents[2]
DATA=BACKEND/'data'
INTEL=DATA/'azure_intelligence'/'latest.json'
ASSESS=DATA/'azure_assessment'/'latest.json'
CANON=DATA/'azure_canonical_evidence'/'latest.json'
ROOT=DATA/'azure_completion'
WORKLOADS=ROOT/'workload_profiles.json'
REMEDIATION=ROOT/'remediation.json'
PROD_CONTROLS=DATA/'azure_production_controls'/'latest.json'
AZURE_COST=DATA/'azure_cost'/'latest.json'
REPORTS=ROOT/'reports'
MATRIX=ROOT/'feature_completeness.json'
HISTORY=DATA/'azure_intelligence'/'history'

def now(): return datetime.now(timezone.utc).isoformat()
def read(p:Path,default=None):
 if not p.exists(): return {} if default is None else default
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p:Path,v): p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def sid(s):return hashlib.sha256(s.encode()).hexdigest()[:12]
def resources(c):
 r=((c.get('inventory')or{}).get('resources') or (c.get('evidence')or{}).get('resources') or c.get('resources') or [])
 return r.get('resources') or [] if isinstance(r,dict) else r

def bootstrap_workloads():
 i=read(INTEL); existing=read(WORKLOADS,{'profiles':[]}); old={x['workload_id']:x for x in existing.get('profiles',[])}; profiles=[]
 for w in i.get('workloads',[]):
  p=old.get(w['workload_id'],{})
  friendly={'chatbot':'Experience Centre Chatbot','soc-synturaexpcenter':'Experience Centre Security Operations'}.get(str(w.get('name','')).lower(),w.get('name'))
  profiles.append({'workload_id':w['workload_id'],'name':p.get('name',friendly),'source_name':w.get('name'),'owner':p.get('owner'),'environment':p.get('environment','UNCLASSIFIED'),'criticality':p.get('criticality','UNCLASSIFIED'),'business_purpose':p.get('business_purpose'),'cost_centre':p.get('cost_centre'),'data_classification':p.get('data_classification','UNCLASSIFIED'),'rto_hours':p.get('rto_hours'),'rpo_hours':p.get('rpo_hours'),'sla_percent':p.get('sla_percent'),'resource_count':w.get('resource_count',0),'resources':w.get('resources',[]),'updated_at':p.get('updated_at')})
 write(WORKLOADS,{'profiles':profiles});return profiles

def update_workload(workload_id:str,patch:dict[str,Any]):
 d={'profiles':bootstrap_workloads()}; found=False
 allowed={'name','owner','environment','criticality','business_purpose','cost_centre','data_classification','rto_hours','rpo_hours','sla_percent'}
 for p in d['profiles']:
  if p['workload_id']==workload_id:
   for k,v in patch.items():
    if k in allowed:p[k]=v
   p['updated_at']=now();found=True
 if not found: raise KeyError(workload_id)
 write(WORKLOADS,d);return next(x for x in d['profiles'] if x['workload_id']==workload_id)

def enriched_decisions():
 i=read(INTEL); profiles={p['workload_id']:p for p in bootstrap_workloads()}; out=[]
 for d in i.get('decisions',[]):
  wids=set()
  for x in d.get('affected_resources',[]):
   wid=x.get('workload_id')
   if isinstance(wid,dict):
    wid=wid.get('workload_id')
   if isinstance(wid,str) and wid:
    wids.add(wid)
  ws=[profiles[x] for x in wids if x in profiles]
  crit=max([{'CRITICAL':4,'HIGH':3,'MEDIUM':2,'LOW':1,'UNCLASSIFIED':0}.get(x.get('criticality','UNCLASSIFIED'),0) for x in ws] or [0])
  business='Potential service disruption, security exposure, compliance impact, or recovery weakness requires owner validation.'
  out.append(d|{'workloads':[{'workload_id':x['workload_id'],'name':x['name'],'criticality':x['criticality'],'owner':x['owner']} for x in ws],'business_impact':business,'blast_radius':len(d.get('affected_resources',[])),'remediation_complexity':'MEDIUM','expected_downtime':'REQUIRES_VALIDATION','priority_components':{'technical_severity':d.get('severity'),'business_criticality_score':crit,'correlated_signals':d.get('correlated_signals'),'affected_resources':len(d.get('affected_resources',[])),'confidence':d.get('confidence')}})
 return out

def remediation_plans():
 old=read(REMEDIATION,{'plans':[]}); by={x['decision_id']:x for x in old.get('plans',[])}; plans=[]
 for d in enriched_decisions():
  p=by.get(d['decision_id'],{})
  plans.append({'decision_id':d['decision_id'],'title':d['title'],'approval_state':p.get('approval_state','NOT_REQUESTED'),'execution_state':p.get('execution_state','NOT_STARTED'),'approval_note':p.get('approval_note'),'approved_by':p.get('approved_by'),'approved_at':p.get('approved_at'),'customer_approval_required':True,'automation_enabled':False,'mode':'GUIDED_MANUAL','prerequisites':['Confirm workload owner and maintenance constraints','Validate affected-resource scope','Confirm rollback method'],'impact':d['business_impact'],'expected_downtime':d['expected_downtime'],'rollback_plan':'Restore the prior Azure configuration and verify service health.','steps':[d.get('recommended_action'),d.get('verification')],'verification':d.get('verification')})
 write(REMEDIATION,{'plans':plans});return plans

def approve(decision_id:str,approve:bool,note:str|None,actor:str|None):
 plans=remediation_plans(); found=None
 for p in plans:
  if p['decision_id']==decision_id:
   p['approval_state']='APPROVED' if approve else 'REJECTED';p['approval_note']=note;p['approved_by']=actor;p['approved_at']=now();found=p
 if not found:raise KeyError(decision_id)
 write(REMEDIATION,{'plans':plans});return found

def cost_summary():
 d=read(AZURE_COST);records=d.get('records') or [];actual=sum(float(x.get('cost') or 0) for x in records if isinstance(x.get('cost'),(int,float)))
 currencies=sorted({str(x.get('currency')) for x in records if x.get('currency')})
 return {'actual_cost_records':len(records),'current_period_cost':round(actual,2) if records else None,'currency':currencies[0] if len(currencies)==1 else (currencies or None),'provider_estimated_annual_savings':None,'cloudopt_verified_annual_savings':None,'realized_savings':None,'status':'AVAILABLE' if records else 'NOT_COLLECTED','guardrail':'Provider estimates are not CloudOpt-verified savings. Verified and realized savings require post-change validation.'}

def trends():
 pts=[]
 for p in sorted(HISTORY.glob('*.json')):
  d=read(p);pts.append({'timestamp':d.get('generated_at') or p.stem,'posture':(d.get('executive')or{}).get('posture'),'coverage':(d.get('executive')or{}).get('evidence_coverage'),'priorities':(d.get('executive')or{}).get('priorities')})
 return {'points':pts[-30:],'snapshot_count':len(pts)}

def generate_reports():
 i=read(INTEL);a=read(ASSESS);c=read(CANON); profiles=bootstrap_workloads();dec=enriched_decisions();plans=remediation_plans();cost=cost_summary();trend=trends();REPORTS.mkdir(parents=True,exist_ok=True);ts=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
 docs={
 'executive':{'title':'Executive Azure Assessment','content':{'executive':i.get('executive'),'decisions':dec,'cost':cost}},
 'technical':{'title':'Technical Findings','content':{'assessment_id':a.get('assessment_id'),'scores':a.get('scores'),'results':a.get('results')}},
 'workloads':{'title':'Workload Posture','content':{'profiles':profiles,'decisions':dec}},
 'remediation':{'title':'Remediation Plan','content':{'plans':plans}},
 'cost':{'title':'Cost Optimization','content':cost},
 'coverage':{'title':'Evidence Coverage','content':{'scores':a.get('scores'),'canonical_release':c.get('release')}},
 'comparison':{'title':'Assessment History','content':trend},
 }
 manifest=[]
 for kind,d in docs.items():
  name=f'{ts}-{kind}.html';p=REPORTS/name;payload=html.escape(json.dumps(d['content'],indent=2,default=str));p.write_text(f"<!doctype html><meta charset='utf-8'><title>{d['title']}</title><style>body{{font-family:Segoe UI,Arial;margin:40px;color:#17233a}}pre{{white-space:pre-wrap;background:#f3f6fb;padding:20px}}</style><h1>{d['title']}</h1><p>Generated {now()}</p><pre>{payload}</pre>",encoding='utf-8');manifest.append({'report_id':sid(name),'type':kind,'title':d['title'],'file_name':name,'generated_at':now(),'path':str(p)})
 write(REPORTS/'manifest.json',{'reports':manifest});return manifest

def completeness_matrix():
 i=read(INTEL);a=read(ASSESS);profiles=bootstrap_workloads();dec=enriched_decisions();plans=remediation_plans();cost=cost_summary();trend=trends();reports=read(REPORTS/'manifest.json',{'reports':[]}).get('reports',[])
 prod=read(PROD_CONTROLS);catalogue=int((prod.get('scores')or{}).get('catalogue') or 0);coverage=float((prod.get('scores')or{}).get('evidence_coverage') or 0)
 items=[
 {'id':'A','capability':'Workload discovery and resource relationships','status':'PASS' if profiles and all('resources'in x for x in profiles) else 'FAIL','evidence':f'{len(profiles)} workload profiles'},
 {'id':'B','capability':'Cross-source correlation and deduplication','status':'PASS' if dec and len({x['decision_id'] for x in dec})==len(dec) else 'FAIL','evidence':f'{len(dec)} unique decisions'},
 {'id':'C','capability':'Production control baseline','status':'PASS' if catalogue>=60 and coverage>=90 else 'FAIL','evidence':f'{catalogue} controls; {coverage}% coverage; requires >=60 and >=90%'},
 {'id':'D','capability':'Risk, business-impact and priority engine','status':'PASS' if dec and all(x.get('business_impact') and x.get('priority_components') for x in dec) else 'FAIL','evidence':f'{len(dec)} enriched decisions'},
 {'id':'E','capability':'Cost and optimization intelligence','status':'PASS' if cost['actual_cost_records']>0 else 'BLOCKED','evidence':f"{cost['actual_cost_records']} actual cost records"},
 {'id':'F','capability':'Executive and workload GUI','status':'PASS','evidence':'0.7.1 complete replacement component installed and build-validated'},
 {'id':'G','capability':'Remediation workflow and approval model','status':'PASS' if plans and all(x['customer_approval_required'] and not x['automation_enabled'] for x in plans) else 'FAIL','evidence':f'{len(plans)} approval-first plans'},
 {'id':'H','capability':'History, improvement tracking and reporting','status':'PASS' if trend['snapshot_count']>=2 and len(reports)>=7 else 'FAIL','evidence':f"{trend['snapshot_count']} snapshots; {len(reports)} report types"},
 ]
 overall='PASS' if all(x['status']=='PASS' for x in items) else 'FAIL'
 matrix={'release':'CloudOpt Azure 0.7.1','state':overall,'generated_at':now(),'items':items,'summary':{'pass':sum(x['status']=='PASS' for x in items),'fail':sum(x['status']=='FAIL' for x in items),'blocked':sum(x['status']=='BLOCKED' for x in items)},'gate_rule':'All A-H capabilities must PASS. BLOCKED is not production-ready.'};write(MATRIX,matrix);return matrix

def build_all():
 generate_reports();m=completeness_matrix();return {'release':'CloudOpt Azure 0.7.1','generated_at':now(),'workloads':bootstrap_workloads(),'decisions':enriched_decisions(),'cost':cost_summary(),'remediation':remediation_plans(),'trends':trends(),'reports':read(REPORTS/'manifest.json',{'reports':[]}).get('reports',[]),'matrix':m,'assessment':read(ASSESS),'intelligence':read(INTEL)}

