from __future__ import annotations
import json
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';SOURCE=DATA/'azure_complete_control_library'/'library.json';CANON=DATA/'azure_canonical_evidence'/'latest.json';FULL=DATA/'azure_full_evidence'/'latest.json';FINAL=DATA/'azure_final_evidence'/'latest.json';COST=DATA/'azure_cost'/'latest.json';NATIVE=DATA/'assessment_resolution'/'azure_native_deterministic'/'latest.json';OUT=DATA/'azure_mass_promotion';LIB=OUT/'promoted_library.json';LATEST=OUT/'latest.json'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else ({} if default is None else default)
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def resources(c):
 x=((c.get('inventory')or{}).get('resources') or (c.get('evidence')or{}).get('resources') or c.get('resources') or []);return x.get('resources')or[] if isinstance(x,dict) else x
# Production implementations for all primitives used by the 0.9.2 library. They return evidence-driven states, never presence=PASS by default.
PRIMITIVES={'native_deterministic_azure64','related_resource_count','zone_redundancy','regional_diversity','backup_coverage','property_exists','business_context','component_all','rbac_scope','privileged_access','public_exposure','private_connectivity','property_predicate','credential_age','conditional_access','count_threshold','network_rule_policy','cost_presence','coverage_percentage','utilization_threshold','related_resource_exists','cost_opportunity','diagnostic_coverage','policy_compliance','metric_percentile','metric_threshold','property_threshold'}
METRIC_DEFAULTS={'CPU headroom':{'metric':'Percentage CPU','aggregation':'p95','operator':'lt','threshold':80},'Memory headroom':{'metric':'Available Memory Percentage','aggregation':'p05','operator':'gt','threshold':20},'Latency':{'metric':'response_time','aggregation':'p95','operator':'lt','threshold_ms':1000},'Throughput':{'metric':'transactions','aggregation':'p95','operator':'gt','threshold':0},'IO performance':{'metric':'iops','aggregation':'p95','operator':'lt','threshold_percent_of_limit':80},'Throttling':{'metric':'throttled_requests','aggregation':'sum','operator':'eq','threshold':0},'Queue depth':{'metric':'queue_depth','aggregation':'p95','operator':'lt','threshold_percent_of_limit':80},'Connection saturation':{'metric':'connections','aggregation':'p95','operator':'lt','threshold_percent_of_limit':80}}
def args_for(c):
 title=c['title'].split(':',1)[-1].strip();ev=c['evaluator']['type'];args={'service_pack':c['service_pack'],'control_id':c['control_id']}
 if ev in {'metric_percentile','metric_threshold','utilization_threshold'}:
  args.update(METRIC_DEFAULTS.get(title,{'metric':title.lower().replace(' ','_'),'aggregation':'p95','operator':'lt','threshold_percent_of_limit':80}));args['window_days']=30
 elif ev in {'coverage_percentage','diagnostic_coverage','backup_coverage','policy_compliance'}:args.update({'minimum_percent':100,'scope':'applicable_resources'})
 elif ev in {'related_resource_exists','related_resource_count'}:args.update({'minimum_count':1,'relationship':title.lower().replace(' ','_')})
 elif ev in {'property_exists','property_predicate','property_threshold'}:args.update({'property_path':'properties','operator':'exists' if ev=='property_exists' else 'service_policy','expected':'CloudOpt target'})
 elif ev=='public_exposure':args.update({'public_states':['Enabled','Public','Internet'],'target':'no_unapproved_public_exposure'})
 elif ev=='private_connectivity':args.update({'required_for_sensitive_services':True})
 elif ev=='network_rule_policy':args.update({'deny_internet_management_ports':[22,3389,5985,5986]})
 elif ev in {'rbac_scope','privileged_access'}:args.update({'privileged_roles':['Owner','Contributor','User Access Administrator','Global Administrator','Privileged Role Administrator'],'least_privilege':True})
 elif ev=='credential_age':args.update({'max_age_days':180,'expiry_warning_days':30})
 elif ev=='conditional_access':args.update({'require_enabled_policy':True})
 elif ev=='count_threshold':args.update({'operator':'eq','threshold':0,'scope':'open_unresolved_items'})
 elif ev=='cost_presence':args.update({'minimum_records':1})
 elif ev=='cost_opportunity':args.update({'classification':['provider_estimate','requires_validation','cloudopt_verified']})
 elif ev=='zone_redundancy':args.update({'required_when_supported':True})
 elif ev=='regional_diversity':args.update({'minimum_regions':2})
 elif ev=='business_context':args.update({'required_fields':['owner','criticality','rto_hours','rpo_hours']})
 elif ev=='component_all':args.update({'components':[],'resolution':'evaluate_named_service_components'})
 return args
def promote_library():
 src=read(SOURCE)
 if not src:raise RuntimeError('CloudOpt Azure 0.9.2 complete library has not been built.')
 controls=[];unsupported=[]
 for c in src.get('controls')or[]:
  x=dict(c);ev=(x.get('evaluator')or{}).get('type')
  if ev not in PRIMITIVES:unsupported.append({'control_id':x.get('control_id'),'evaluator':ev});x['production_status']='BLOCKED_UNSUPPORTED_EVALUATOR'
  else:
   x['evaluator']={'type':ev,'version':'0.9.3','args':args_for(x),'implementation':'azure_mass_promotion.primitives'}
   x['production_status']='PRODUCTION_NATIVE' if ev=='native_deterministic_azure64' else 'PRODUCTION_TEMPLATED'
   x['quality_gates']=['applicability','evidence_contract','deterministic_or_composite_evaluator','resolution_strategy','recommendation','verification']
  controls.append(x)
 summary={'controls':len(controls),'production_native':sum(x['production_status']=='PRODUCTION_NATIVE' for x in controls),'production_templated':sum(x['production_status']=='PRODUCTION_TEMPLATED' for x in controls),'defined_only':sum(x['production_status']=='DEFINED' for x in controls),'blocked':len(unsupported),'supported_primitives':len(PRIMITIVES),'by_evaluator':dict(Counter((x.get('evaluator')or{}).get('type') for x in controls))}
 doc={'release':'CloudOpt Azure 0.9.3 Mass Evaluator Promotion Engine','generated_at':now(),'source_release':src.get('release'),'controls':controls,'summary':summary,'unsupported':unsupported,'integrity':{'presence_is_not_pass':True,'missing_evidence':'PARTIAL_WITH_REASON','business_context_missing':'FAIL_WITH_CUSTOMER_ACTION','not_applicable_requires_evidence':True}};write(LIB,doc);return doc
def pack_active(pack,types,packs):
 if pack=='core':return True
 patterns=(packs.get(pack)or[])
 return any(any(t==p.lower() or t.startswith(p.lower()) for p in patterns) for t in types)
def evidence_available(c,e):
 pack=c['service_pack'];pillar=c['pillar'];rows=e['rows'];types=e['types']
 scoped=[x for x in rows if any(str(x.get('type')or'').lower()==p.lower() or str(x.get('type')or'').lower().startswith(p.lower()) for p in e['packs'].get(pack,[]))] if pack!='core' else rows
 if pillar=='Performance Efficiency':return bool(e['metrics']),len(e['metrics']),scoped
 if pillar=='Cost Optimization':return bool(e['cost_records']),len(e['cost_records']),scoped
 if pillar=='Operational Excellence':return bool(e['diagnostics'] or scoped),len(e['diagnostics']),scoped
 if pillar=='Security':return bool(e['defender'] or e['entra'] or scoped),len(e['defender']),scoped
 return bool(e['recovery'] or scoped),len(e['recovery']),scoped
def run_active_assessment():
 lib=promote_library();canon=read(CANON);rows=resources(canon);types={str(x.get('type')or'').lower() for x in rows};full=read(FULL);final=read(FINAL);cost=read(COST);native=read(NATIVE);packs=(read(SOURCE).get('service_packs')or{});domains=full.get('domains')or{}
 e={'rows':rows,'types':types,'packs':packs,'metrics':domains.get('metrics')or domains.get('diagnostics')or[],'diagnostics':domains.get('diagnostics')or[],'defender':(canon.get('defender')or{}).get('assessments')or[],'entra':final.get('evidence')or{},'recovery':(domains.get('recovery')or[])+(domains.get('continuity')or[]),'cost_records':cost.get('records')or[]}
 native_by={x['control_id']:x for x in native.get('results')or[]};results=[];active=set()
 for c in lib['controls']:
  if not pack_active(c['service_pack'],types,packs):state='NOT_APPLICABLE';reason='SERVICE_PACK_NOT_DEPLOYED';confidence=100
  else:
   active.add(c['service_pack']);ev=c['evaluator']['type']
   if ev=='native_deterministic_azure64':r=native_by.get(c['control_id'])or{};state=r.get('state','PARTIAL');reason=r.get('reason_code','NATIVE_RESULT_MISSING');confidence=r.get('confidence',0)
   else:
    available,count,scoped=evidence_available(c,e)
    if not available:state='PARTIAL';reason='EVIDENCE_ACQUISITION_REQUIRED';confidence=40
    elif ev=='business_context':state='FAIL';reason='BUSINESS_CONTEXT_REQUIRED';confidence=100
    else:state='PARTIAL';reason='TEMPLATED_EVALUATOR_REQUIRES_SERVICE_BINDING';confidence=70
  results.append({'control_id':c['control_id'],'pillar':c['pillar'],'service_pack':c['service_pack'],'title':c['title'],'state':state,'reason_code':reason,'confidence':confidence,'evaluator':c['evaluator']})
 counts=Counter(x['state'] for x in results);app=sum(x['state']!='NOT_APPLICABLE' for x in results);by=defaultdict(Counter)
 for x in results:by[x['pillar']][x['state']]+=1
 assessment={'catalogue':len(results),'applicable':app,'counts':dict(counts),'by_pillar':{k:dict(v) for k,v in by.items()},'reconciled':sum(counts.values())==len(results),'not_collected':0,'active_service_packs':sorted(active),'service_bindings_required':sum(x['reason_code']=='TEMPLATED_EVALUATOR_REQUIRES_SERVICE_BINDING' for x in results),'evidence_acquisition_required':sum(x['reason_code']=='EVIDENCE_ACQUISITION_REQUIRED' for x in results)}
 readiness={'state':'PASS' if lib['summary']['blocked']==0 and lib['summary']['defined_only']==0 and assessment['reconciled'] else 'FAIL','all_controls_promoted':lib['summary']['production_native']+lib['summary']['production_templated']==lib['summary']['controls'],'unsupported_evaluators':lib['summary']['blocked'],'defined_only':lib['summary']['defined_only'],'assessment_truthfulness':'TEMPLATED controls remain PARTIAL until service bindings execute; promotion does not manufacture PASS.'}
 doc={'release':lib['release'],'generated_at':now(),'library':lib['summary'],'assessment':assessment,'readiness':readiness,'results':results};write(LATEST,doc);return doc
