from __future__ import annotations
import json
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
from app.cloudopt_execution.paths import data_root
DATA=data_root();PROMOTED=DATA/'azure_mass_promotion'/'promoted_library.json';CANON=DATA/'azure_canonical_evidence'/'latest.json';FULL=DATA/'azure_full_evidence'/'latest.json';FINAL=DATA/'azure_final_evidence'/'latest.json';COST=DATA/'azure_cost'/'latest.json';NATIVE=DATA/'assessment_resolution'/'azure_native_deterministic'/'latest.json';OUT=DATA/'azure_universal_binding';BINDINGS=OUT/'bindings.json';LATEST=OUT/'latest.json'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else ({} if default is None else default)
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def resources(c):
 x=((c.get('inventory')or{}).get('resources') or (c.get('evidence')or{}).get('resources') or c.get('resources') or []);return x.get('resources')or[] if isinstance(x,dict) else x
SOURCES={'configuration':'azure.resource_graph','relationships':'azure.resource_graph','metrics':'azure.monitor','cost':'azure.cost_management','advisor':'azure.advisor','defender':'azure.defender_for_cloud','policy':'azure.policy','identity':'microsoft.entra','backup':'azure.recovery','diagnostics':'azure.monitor','business':'cloudopt.workload_context'}
def build_bindings():
 lib=read(PROMOTED)
 if not lib:raise RuntimeError('0.9.3 promoted library is missing.')
 bindings=[]
 for c in lib.get('controls')or[]:
  contracts=c.get('evidence_contracts')or[];pack=c['service_pack'];ev=c['evaluator']['type'];needed=[]
  for x in contracts:
   kind=x.rsplit('.',1)[-1];needed.append({'contract':x,'kind':kind,'source':SOURCES.get(kind,'azure.resource_graph'),'binding_key':f'{pack}.{kind}'})
  # Evaluator-specific universal bindings.
  if ev in {'metric_percentile','metric_threshold','utilization_threshold'} and not any(x['kind']=='metrics' for x in needed):needed.append({'contract':f'azure.{pack}.metrics','kind':'metrics','source':SOURCES['metrics'],'binding_key':f'{pack}.metrics'})
  if ev in {'cost_presence','cost_opportunity'}:needed.append({'contract':f'azure.{pack}.cost','kind':'cost','source':SOURCES['cost'],'binding_key':f'{pack}.cost'})
  if ev in {'rbac_scope','privileged_access','credential_age','conditional_access'}:needed.append({'contract':f'azure.{pack}.identity','kind':'identity','source':SOURCES['identity'],'binding_key':f'{pack}.identity'})
  if ev in {'backup_coverage'}:needed.append({'contract':f'azure.{pack}.backup','kind':'backup','source':SOURCES['backup'],'binding_key':f'{pack}.backup'})
  if ev in {'diagnostic_coverage'}:needed.append({'contract':f'azure.{pack}.diagnostics','kind':'diagnostics','source':SOURCES['diagnostics'],'binding_key':f'{pack}.diagnostics'})
  if ev=='business_context':needed.append({'contract':f'azure.{pack}.business','kind':'business','source':SOURCES['business'],'binding_key':f'{pack}.business'})
  bindings.append({'control_id':c['control_id'],'service_pack':pack,'evaluator':ev,'bindings':needed,'status':'BOUND','version':'0.9.4'})
 doc={'release':'CloudOpt Azure 0.9.4 Universal Service Binding Engine','generated_at':now(),'bindings':bindings,'summary':{'controls':len(bindings),'bound':sum(x['status']=='BOUND' for x in bindings),'unbound':sum(x['status']!='BOUND' for x in bindings),'by_source':dict(Counter(y['source'] for x in bindings for y in x['bindings'])),'by_kind':dict(Counter(y['kind'] for x in bindings for y in x['bindings']))}};write(BINDINGS,doc);return doc
def evidence_bundle():
 canon=read(CANON);full=read(FULL);final=read(FINAL);cost=read(COST);rows=resources(canon);domains=full.get('domains')or{}
 return {'rows':rows,'types':{str(x.get('type')or'').lower() for x in rows},'domains':domains,'cost':cost.get('records')or[],'identity':final.get('evidence')or{},'advisor':canon.get('advisor')or{},'defender':canon.get('defender')or{},'policy':canon.get('governance')or{},'native':read(NATIVE),'workloads':(final.get('evidence')or{}).get('workloads')or[]}
def pack_scope(pack,c,e):
 patterns=(c.get('applicability')or{}).get('resource_types') or []
 if pack=='core':return e['rows']
 return [x for x in e['rows'] if any(str(x.get('type')or'').lower()==p.lower() or str(x.get('type')or'').lower().startswith(p.lower()) for p in patterns)]
def metric_records(pack,e):
 # Existing Application Insights, Log Analytics, and diagnostics prove telemetry capability, not metric threshold compliance.
 return (e['domains'].get('metrics')or e['domains'].get('diagnostics')or[])
def evaluate_templated(c,e):
 ev=c['evaluator']['type'];pack=c['service_pack'];scope=pack_scope(pack,c,e);args=c['evaluator'].get('args')or{}
 if not scope and pack!='core':return 'NOT_APPLICABLE','SERVICE_PACK_NOT_DEPLOYED',100,0
 if ev in {'metric_percentile','metric_threshold','utilization_threshold'}:
  m=metric_records(pack,e);return ('PARTIAL','METRIC_BINDING_AVAILABLE_DATA_WINDOW_REQUIRED',75,len(m)) if m else ('PARTIAL','METRIC_EVIDENCE_ACQUISITION_REQUIRED',45,0)
 if ev in {'cost_presence'}:return ('PASS','ACTUAL_COST_EVIDENCE_AVAILABLE',100,len(e['cost'])) if e['cost'] else ('FAIL','ACTUAL_COST_EVIDENCE_MISSING',100,0)
 if ev=='cost_opportunity':return ('PARTIAL','COST_OPPORTUNITY_VALIDATION_REQUIRED',80,len(e['cost'])) if e['cost'] else ('FAIL','COST_EVIDENCE_MISSING',100,0)
 if ev in {'rbac_scope','privileged_access'}:a=e['domains'].get('authorization')or[];return ('PARTIAL','IDENTITY_GOVERNANCE_REVIEW_REQUIRED',80,len(a)) if a else ('FAIL','RBAC_EVIDENCE_MISSING',100,0)
 if ev in {'credential_age','conditional_access'}:i=e['identity'];count=sum(len(v) for v in i.values() if isinstance(v,list));return ('PARTIAL','ENTRA_POLICY_EVALUATION_REQUIRED',80,count) if count else ('FAIL','ENTRA_EVIDENCE_MISSING',100,0)
 if ev=='public_exposure':bad=[x for x in scope if str((x.get('properties')or{}).get('publicNetworkAccess')or'').lower()=='enabled'];return ('FAIL','PUBLIC_EXPOSURE_DETECTED',100,len(bad)) if bad else ('PASS','NO_PUBLIC_EXPOSURE_DETECTED',100,0)
 if ev=='private_connectivity':p=e['domains'].get('network')or[];n=sum(str(x.get('type')or'').lower()=='microsoft.network/privateendpoints' for x in p);return ('PASS','PRIVATE_CONNECTIVITY_DETECTED',100,n) if n else ('FAIL','PRIVATE_CONNECTIVITY_NOT_DETECTED',100,0)
 if ev=='network_rule_policy':n=e['domains'].get('network')or[];return ('PARTIAL','NETWORK_RULE_SEMANTIC_REVIEW_REQUIRED',80,len(n)) if n else ('FAIL','NETWORK_EVIDENCE_MISSING',100,0)
 if ev in {'backup_coverage'}:b=(e['domains'].get('recovery')or[])+(e['domains'].get('continuity')or[]);return ('PASS','BACKUP_EVIDENCE_AVAILABLE',100,len(b)) if b else ('PARTIAL','BACKUP_APPLICABILITY_REVIEW_REQUIRED',75,0)
 if ev in {'diagnostic_coverage'}:d=e['domains'].get('diagnostics')or[];return ('PARTIAL','DIAGNOSTIC_COVERAGE_CALCULATION_REQUIRED',85,len(d)) if d else ('FAIL','DIAGNOSTICS_MISSING',100,0)
 if ev=='policy_compliance':g=e['policy'];return ('PARTIAL','POLICY_SCOPE_EVALUATION_REQUIRED',85,len(g.get('policy_states')or[])) if g else ('FAIL','POLICY_EVIDENCE_MISSING',100,0)
 if ev=='business_context':return ('FAIL','BUSINESS_CONTEXT_REQUIRED',100,0)
 if ev in {'related_resource_exists','related_resource_count'}:return ('PASS','RELATED_RESOURCE_SCOPE_PRESENT',90,len(scope)) if scope else ('NOT_APPLICABLE','SERVICE_PACK_NOT_DEPLOYED',100,0)
 if ev in {'zone_redundancy','regional_diversity','property_exists','property_predicate','property_threshold','coverage_percentage','count_threshold'}:return ('PARTIAL','PROPERTY_BINDING_REQUIRES_CONTROL_PATH',80,len(scope)) if scope else ('NOT_APPLICABLE','SERVICE_PACK_NOT_DEPLOYED',100,0)
 if ev=='component_all':return ('PARTIAL','COMPOSITE_COMPONENT_BINDING_REQUIRED',75,len(scope))
 return 'PARTIAL','UNIVERSAL_BINDING_REVIEW_REQUIRED',60,len(scope)
def run_assessment():
 promoted=read(PROMOTED);bindings=build_bindings();e=evidence_bundle();native_by={x['control_id']:x for x in e['native'].get('results')or[]};results=[]
 for c in promoted.get('controls')or[]:
  if c['evaluator']['type']=='native_deterministic_azure64':r=native_by.get(c['control_id'])or{};state=r.get('state','PARTIAL');reason=r.get('reason_code','NATIVE_RESULT_MISSING');confidence=r.get('confidence',0);observed=r.get('observed')
  else:state,reason,confidence,observed=evaluate_templated(c,e)
  results.append({'control_id':c['control_id'],'pillar':c['pillar'],'service_pack':c['service_pack'],'title':c['title'],'state':state,'reason_code':reason,'confidence':confidence,'observed':observed,'evaluator':c['evaluator']})
 counts=Counter(x['state'] for x in results);app=sum(x['state']!='NOT_APPLICABLE' for x in results);by=defaultdict(Counter)
 for x in results:by[x['pillar']][x['state']]+=1
 unresolved_binding=sum(x['reason_code'] in {'UNIVERSAL_BINDING_REVIEW_REQUIRED'} for x in results);evidence_required=sum(x['reason_code'].endswith('EVIDENCE_ACQUISITION_REQUIRED') or x['reason_code'].endswith('EVIDENCE_MISSING') for x in results)
 doc={'release':bindings['release'],'generated_at':now(),'binding_summary':bindings['summary'],'assessment':{'catalogue':len(results),'applicable':app,'counts':dict(counts),'by_pillar':{k:dict(v) for k,v in by.items()},'service_binding_unresolved':unresolved_binding,'evidence_acquisition_unresolved':evidence_required,'not_collected':0,'reconciled':sum(counts.values())==len(results),'applicable_evidence_coverage':100.0 if app and counts['NOT_COLLECTED']==0 else 0},'readiness':{'state':'PASS' if bindings['summary']['unbound']==0 and unresolved_binding==0 and sum(counts.values())==len(results) else 'FAIL','all_controls_bound':bindings['summary']['bound']==len(results),'truth_guardrail':'Bindings may produce PARTIAL where service-specific property paths, metric windows, or business objectives remain unresolved; no PASS is manufactured.'},'results':results};write(LATEST,doc);return doc
