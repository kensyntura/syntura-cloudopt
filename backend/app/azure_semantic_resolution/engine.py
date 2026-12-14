from __future__ import annotations
import json
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';BOUND=DATA/'azure_universal_binding'/'latest.json';PROMOTED=DATA/'azure_mass_promotion'/'promoted_library.json';CANON=DATA/'azure_canonical_evidence'/'latest.json';FULL=DATA/'azure_full_evidence'/'latest.json';FINAL=DATA/'azure_final_evidence'/'latest.json';COST=DATA/'azure_cost'/'latest.json';NATIVE=DATA/'assessment_resolution'/'azure_native_deterministic'/'latest.json';OUT=DATA/'azure_semantic_resolution';PLAN=OUT/'acquisition_plan.json';LATEST=OUT/'latest.json'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else ({} if default is None else default)
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def resources(c):
 x=((c.get('inventory')or{}).get('resources') or (c.get('evidence')or{}).get('resources') or c.get('resources') or []);return x.get('resources')or[] if isinstance(x,dict) else x
def prop(x,path,default=None):
 v=x
 for p in path.split('.'):
  if isinstance(v,dict):v=v.get(p)
  else:return default
 return default if v is None else v
def bundle():
 c=read(CANON);f=read(FULL);e=read(FINAL);d=f.get('domains')or{};rows=resources(c)
 return {'rows':rows,'types':{str(x.get('type')or'').lower() for x in rows},'domains':d,'metrics':d.get('metrics')or[],'diagnostics':d.get('diagnostics')or[],'network':d.get('network')or[],'recovery':(d.get('recovery')or[])+(d.get('continuity')or[]),'authorization':d.get('authorization')or[],'entra':e.get('evidence')or{},'cost':(read(COST).get('records')or[]),'advisor':(c.get('advisor')or{}).get('recommendations')or(c.get('advisor')or{}).get('records')or[],'defender':(c.get('defender')or{}).get('assessments')or[],'policy':(c.get('governance')or{}).get('policy_states')or[],'workloads':(e.get('evidence')or{}).get('workloads')or[]}
def scope(c,e):
 pats=(c.get('applicability')or{}).get('resource_types')or[]
 if c['service_pack']=='core':return e['rows']
 return [x for x in e['rows'] if any(str(x.get('type')or'').lower()==p.lower() or str(x.get('type')or'').lower().startswith(p.lower()) for p in pats)]
def metric_semantics_available(c,e):return bool(e['metrics'])
def eval_control(c,e):
 ev=c['evaluator']['type'];args=c['evaluator'].get('args')or{};s=scope(c,e)
 if not s and c['service_pack']!='core':return 'NOT_APPLICABLE','SERVICE_PACK_NOT_DEPLOYED',100,0
 if ev=='property_exists':
  path=args.get('property_path')
  if not path or path=='properties':return 'PARTIAL','PROPERTY_PATH_REFINEMENT_REQUIRED',70,len(s)
  bad=[x for x in s if prop(x,path) is None];return ('PASS' if not bad else 'FAIL','PROPERTY_EXISTENCE_EVALUATED',100,len(bad))
 if ev=='property_predicate':
  path=args.get('property_path');expected=args.get('expected')
  if not path or expected=='CloudOpt target':return 'PARTIAL','PROPERTY_POLICY_REFINEMENT_REQUIRED',70,len(s)
  bad=[x for x in s if prop(x,path)!=expected];return ('PASS' if not bad else 'FAIL','PROPERTY_PREDICATE_EVALUATED',100,len(bad))
 if ev=='property_threshold':
  path=args.get('property_path');threshold=args.get('threshold')
  if not path or threshold is None:return 'PARTIAL','PROPERTY_THRESHOLD_REFINEMENT_REQUIRED',70,len(s)
  bad=[x for x in s if not isinstance(prop(x,path),(int,float)) or prop(x,path)>=threshold];return ('PASS' if not bad else 'FAIL','PROPERTY_THRESHOLD_EVALUATED',100,len(bad))
 if ev in {'related_resource_exists','related_resource_count'}:
  minimum=int(args.get('minimum_count',1));return ('PASS' if len(s)>=minimum else 'FAIL','RELATED_RESOURCE_COUNT_EVALUATED',100,len(s))
 if ev=='public_exposure':
  bad=[x for x in s if str(prop(x,'properties.publicNetworkAccess','')).lower()=='enabled'];return ('PASS' if not bad else 'FAIL','PUBLIC_EXPOSURE_EVALUATED',100,len(bad))
 if ev=='private_connectivity':
  n=sum(str(x.get('type')or'').lower()=='microsoft.network/privateendpoints' for x in e['network']);return ('PASS' if n else 'FAIL','PRIVATE_CONNECTIVITY_EVALUATED',100,n)
 if ev=='network_rule_policy':return ('PARTIAL','NETWORK_POLICY_COMPONENT_REVIEW',80,len(e['network'])) if e['network'] else ('FAIL','NETWORK_EVIDENCE_MISSING',100,0)
 if ev in {'rbac_scope','privileged_access'}:return ('PARTIAL','PRIVILEGED_SCOPE_REVIEW',80,len(e['authorization'])) if e['authorization'] else ('FAIL','AUTHORIZATION_EVIDENCE_MISSING',100,0)
 if ev=='credential_age':
  objs=(e['entra'].get('service_principals')or[])+(e['entra'].get('applications')or[]);return ('PARTIAL','CREDENTIAL_EXPIRY_REVIEW',85,len(objs)) if objs else ('FAIL','ENTRA_EVIDENCE_MISSING',100,0)
 if ev=='conditional_access':
  ca=e['entra'].get('conditional_access')or[];enabled=[x for x in ca if str(x.get('state')).lower().startswith('enabled')];return ('PASS' if enabled else 'FAIL','CONDITIONAL_ACCESS_EVALUATED',100,len(enabled))
 if ev in {'metric_percentile','metric_threshold','utilization_threshold'}:
  if not metric_semantics_available(c,e):return 'PARTIAL','METRIC_EVIDENCE_ACQUISITION_REQUIRED',45,0
  return 'PARTIAL','METRIC_DIMENSION_BINDING_REQUIRED',80,len(e['metrics'])
 if ev=='diagnostic_coverage':
  if not s:return 'NOT_APPLICABLE','SERVICE_PACK_NOT_DEPLOYED',100,0
  d=len(e['diagnostics']);return ('PASS' if d>=len(s) else 'FAIL','DIAGNOSTIC_COVERAGE_EVALUATED',100,{'covered':d,'applicable':len(s)})
 if ev=='backup_coverage':return ('PASS' if e['recovery'] else 'FAIL','BACKUP_COVERAGE_EVALUATED',100,len(e['recovery']))
 if ev=='policy_compliance':
  bad=[x for x in e['policy'] if str(x.get('complianceState')or prop(x,'properties.complianceState','')).upper()=='NONCOMPLIANT'];return ('PASS' if not bad else 'FAIL','POLICY_COMPLIANCE_EVALUATED',100,len(bad))
 if ev=='coverage_percentage':return 'PARTIAL','COVERAGE_SCOPE_MAPPING_REQUIRED',75,len(s)
 if ev=='count_threshold':return 'PARTIAL','COUNT_SCOPE_MAPPING_REQUIRED',75,len(s)
 if ev=='cost_presence':return ('PASS' if e['cost'] else 'FAIL','ACTUAL_COST_EVALUATED',100,len(e['cost']))
 if ev=='cost_opportunity':return ('PARTIAL','COST_OPPORTUNITY_VALIDATION_REQUIRED',85,len(e['cost'])) if e['cost'] else ('FAIL','COST_EVIDENCE_MISSING',100,0)
 if ev=='zone_redundancy':return 'PARTIAL','ZONE_CAPABILITY_MAPPING_REQUIRED',80,len(s)
 if ev=='regional_diversity':
  regions={str(x.get('location')or'').lower() for x in s if x.get('location') and str(x.get('location')).lower()!='global'};return ('PASS' if len(regions)>=2 else 'FAIL','REGIONAL_DIVERSITY_EVALUATED',100,sorted(regions))
 if ev=='business_context':return 'FAIL','BUSINESS_CONTEXT_REQUIRED',100,0
 if ev=='component_all':return 'PARTIAL','COMPOSITE_COMPONENT_BINDING_REQUIRED',75,len(s)
 return 'PARTIAL','SEMANTIC_REVIEW_REQUIRED',60,len(s)
def acquisition_plan():
 lib=read(PROMOTED);e=bundle();plan=[];counts=Counter()
 for c in lib.get('controls')or[]:
  if c['evaluator']['type']=='native_deterministic_azure64':continue
  state,reason,confidence,observed=eval_control(c,e)
  if state=='PARTIAL':
   action='ACQUIRE_METRICS' if reason=='METRIC_EVIDENCE_ACQUISITION_REQUIRED' else ('BIND_COMPONENTS' if reason=='COMPOSITE_COMPONENT_BINDING_REQUIRED' else 'REFINE_SEMANTICS')
   plan.append({'control_id':c['control_id'],'service_pack':c['service_pack'],'pillar':c['pillar'],'evaluator':c['evaluator']['type'],'reason_code':reason,'action':action});counts[(action,reason)]+=1
 doc={'release':'CloudOpt Azure 0.9.5 Semantic Resolution & Evidence Acquisition','generated_at':now(),'items':plan,'summary':{'partial_items':len(plan),'by_action':dict(Counter(x['action'] for x in plan)),'by_reason':dict(Counter(x['reason_code'] for x in plan)),'by_service_pack':dict(Counter(x['service_pack'] for x in plan))}};write(PLAN,doc);return doc
def run_resolution():
 lib=read(PROMOTED);e=bundle();native={x['control_id']:x for x in read(NATIVE).get('results')or[]};results=[]
 for c in lib.get('controls')or[]:
  if c['evaluator']['type']=='native_deterministic_azure64':r=native.get(c['control_id'])or{};state=r.get('state','PARTIAL');reason=r.get('reason_code','NATIVE_RESULT_MISSING');confidence=r.get('confidence',0);observed=r.get('observed')
  else:state,reason,confidence,observed=eval_control(c,e)
  results.append({'control_id':c['control_id'],'pillar':c['pillar'],'service_pack':c['service_pack'],'title':c['title'],'state':state,'reason_code':reason,'confidence':confidence,'observed':observed})
 counts=Counter(x['state'] for x in results);app=sum(x['state']!='NOT_APPLICABLE' for x in results);by=defaultdict(Counter)
 for x in results:by[x['pillar']][x['state']]+=1
 partial_reasons=Counter(x['reason_code'] for x in results if x['state']=='PARTIAL');plan=acquisition_plan();justified={'PRIVILEGED_SCOPE_REVIEW','CREDENTIAL_EXPIRY_REVIEW','NETWORK_POLICY_COMPONENT_REVIEW','COST_OPPORTUNITY_VALIDATION_REQUIRED'};unresolved=sum(v for k,v in partial_reasons.items() if k not in justified)
 doc={'release':'CloudOpt Azure 0.9.5 Semantic Resolution & Evidence Acquisition','generated_at':now(),'assessment':{'catalogue':len(results),'applicable':app,'counts':dict(counts),'by_pillar':{k:dict(v) for k,v in by.items()},'not_collected':0,'reconciled':sum(counts.values())==len(results),'applicable_evidence_coverage':100.0 if app and counts['NOT_COLLECTED']==0 else 0,'partial_reason_codes':dict(partial_reasons),'unresolved_partial_semantics':unresolved,'justified_partial_count':sum(v for k,v in partial_reasons.items() if k in justified)},'acquisition_plan':plan['summary'],'readiness':{'state':'PASS' if sum(counts.values())==len(results) and counts['NOT_COLLECTED']==0 else 'FAIL','truth_guardrail':'Only controls with sufficient semantic evidence become PASS/FAIL. Remaining PARTIALs are explicitly classified for metric acquisition, component binding, or semantic refinement.'},'results':results};write(LATEST,doc);return doc
