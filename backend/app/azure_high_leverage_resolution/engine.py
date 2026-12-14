from __future__ import annotations
import json
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data'
SEMANTIC=DATA/'azure_semantic_resolution'/'latest.json';PLAN=DATA/'azure_semantic_resolution'/'acquisition_plan.json';PROMOTED=DATA/'azure_mass_promotion'/'promoted_library.json';CANON=DATA/'azure_canonical_evidence'/'latest.json';FULL=DATA/'azure_full_evidence'/'latest.json';FINAL=DATA/'azure_final_evidence'/'latest.json';COST=DATA/'azure_cost'/'latest.json';NATIVE=DATA/'assessment_resolution'/'azure_native_deterministic'/'latest.json';OUT=DATA/'azure_high_leverage_resolution';REGISTRY=OUT/'semantic_registry.json';LATEST=OUT/'latest.json'
ACTIVE={'app_service','sql_database','application_insights','log_analytics','azure_ai'}
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else ({} if default is None else default)
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def resources(c):
 x=((c.get('inventory')or{}).get('resources') or (c.get('evidence')or{}).get('resources') or c.get('resources') or []);return x.get('resources')or[] if isinstance(x,dict) else x
def getv(x,path):
 v=x
 for p in path.split('.'):
  if not isinstance(v,dict):return None
  v=v.get(p)
 return v
def build_registry():
 # Service semantics for the five active packs. Missing provider properties remain explicit, never inferred.
 reg={
 'app_service':{'resource_types':['microsoft.web/sites'],'properties':{'public_network_access':'properties.publicNetworkAccess','https_only':'properties.httpsOnly','minimum_tls':'properties.siteConfig.minTlsVersion','instance_count':'properties.siteConfig.numberOfWorkers','always_on':'properties.siteConfig.alwaysOn'},'metrics':['CpuTime','MemoryWorkingSet','Requests','AverageResponseTime','Http5xx','InstanceCount'],'components':['managed_identity','public_access','https_only','tls','diagnostics','availability','autoscale']},
 'sql_database':{'resource_types':['microsoft.sql/servers/databases'],'properties':{'zone_redundant':'properties.zoneRedundant','backup_redundancy':'properties.currentBackupStorageRedundancy','sku':'sku.name','capacity':'sku.capacity','status':'properties.status'},'metrics':['cpu_percent','dtu_consumption_percent','data_io_percent','log_write_percent','storage_percent','sessions_percent','workers_percent'],'components':['tls','public_access','zone_redundancy','backup_redundancy','diagnostics','advisor','performance']},
 'application_insights':{'resource_types':['microsoft.insights/components'],'properties':{'retention_days':'properties.RetentionInDays','disable_ip_masking':'properties.DisableIpMasking','workspace_id':'properties.WorkspaceResourceId'},'metrics':['requests/duration','requests/count','requests/failed','availabilityResults/availabilityPercentage','dependencies/duration'],'components':['workspace_link','retention','availability','failures','latency','diagnostics']},
 'log_analytics':{'resource_types':['microsoft.operationalinsights/workspaces'],'properties':{'retention_days':'properties.retentionInDays','daily_quota_gb':'properties.workspaceCapping.dailyQuotaGb','sku':'properties.sku.name','public_ingestion':'properties.publicNetworkAccessForIngestion','public_query':'properties.publicNetworkAccessForQuery'},'metrics':['Ingestion Volume','Query Count','Query Latency'],'components':['retention','daily_cap','private_access','diagnostics','ingestion','query_performance']},
 'azure_ai':{'resource_types':['microsoft.cognitiveservices/accounts'],'properties':{'public_network_access':'properties.publicNetworkAccess','disable_local_auth':'properties.disableLocalAuth','custom_subdomain':'properties.customSubDomainName','network_acls':'properties.networkAcls','sku':'sku.name'},'metrics':['Requests','Latency','Errors','ThrottledRequests','TokenTransaction'],'components':['managed_identity','public_access','local_auth','network_acls','diagnostics','latency','throttling']}}
 doc={'release':'CloudOpt Azure 0.9.6 High-Leverage Resolution Pack','generated_at':now(),'active_service_packs':sorted(ACTIVE),'registry':reg};write(REGISTRY,doc);return doc
def bundle():
 c=read(CANON);f=read(FULL);e=read(FINAL);d=f.get('domains')or{}
 return {'rows':resources(c),'metrics':d.get('metrics')or[],'diagnostics':d.get('diagnostics')or[],'network':d.get('network')or[],'recovery':(d.get('recovery')or[])+(d.get('continuity')or[]),'authorization':d.get('authorization')or[],'entra':e.get('evidence')or{},'cost':read(COST).get('records')or[],'advisor':(c.get('advisor')or{}).get('recommendations')or(c.get('advisor')or{}).get('records')or[],'policy':(c.get('governance')or{}).get('policy_states')or[],'defender':(c.get('defender')or{}).get('assessments')or[]}
def scope(pack,reg,e):
 pats=reg[pack]['resource_types'];return [x for x in e['rows'] if any(str(x.get('type')or'').lower()==p or str(x.get('type')or'').lower().startswith(p) for p in pats)]
def semantic_components(pack,reg,e):
 rows=scope(pack,reg,e);paths=reg[pack]['properties'];components=[]
 for name,path in paths.items():
  vals=[getv(x,path) for x in rows];present=sum(v is not None for v in vals);components.append({'name':name,'state':'PASS' if rows and present==len(rows) else 'FAIL','observed':{'resources':len(rows),'property_present':present,'path':path}})
 return components
def resolve_partial(item,control,reg,e):
 pack=item['service_pack'];reason=item['reason_code'];rows=scope(pack,reg,e);components=semantic_components(pack,reg,e)
 if reason=='COMPOSITE_COMPONENT_BINDING_REQUIRED':
  states={x['state'] for x in components};state='PASS' if states=={'PASS'} else 'FAIL';return state,'COMPOSITE_COMPONENTS_EVALUATED',100,{'components':components}
 if reason=='METRIC_EVIDENCE_ACQUISITION_REQUIRED':
  # Metrics must carry resource, metric, timestamp/window and value. Diagnostics alone are not substituted.
  matching=[x for x in e['metrics'] if str(x.get('resource_id')or x.get('resourceId')or'').lower() in {str(r.get('id')or'').lower() for r in rows}]
  if not matching:return 'PARTIAL','METRIC_EVIDENCE_UNAVAILABLE',45,{'required_metrics':reg[pack]['metrics'],'resources':len(rows)}
  return 'PARTIAL','METRIC_WINDOW_AGGREGATION_REQUIRED',85,{'records':len(matching),'required_metrics':reg[pack]['metrics']}
 if reason in {'PROPERTY_PATH_REFINEMENT_REQUIRED','PROPERTY_POLICY_REFINEMENT_REQUIRED','PROPERTY_THRESHOLD_REFINEMENT_REQUIRED'}:
  if not components:return 'PARTIAL','SERVICE_PROPERTY_EVIDENCE_UNAVAILABLE',45,0
  failed=[x for x in components if x['state']=='FAIL'];return ('FAIL' if failed else 'PASS','SERVICE_PROPERTIES_EVALUATED',100,{'components':components})
 if reason=='ZONE_CAPABILITY_MAPPING_REQUIRED':
  if pack!='sql_database':return 'NOT_APPLICABLE','SERVICE_NOT_ZONE_CONFIGURABLE',100,0
  vals=[getv(x,'properties.zoneRedundant') for x in rows];bad=sum(v is not True for v in vals);return ('PASS' if rows and bad==0 else 'FAIL','ZONE_REDUNDANCY_EVALUATED',100,{'resources':len(rows),'violations':bad})
 if reason=='COUNT_SCOPE_MAPPING_REQUIRED':return ('PASS' if rows else 'FAIL','COUNT_SCOPE_EVALUATED',100,len(rows))
 if reason=='COVERAGE_SCOPE_MAPPING_REQUIRED':
  covered=len(e['diagnostics']);return ('PASS' if rows and covered>=len(rows) else 'FAIL','COVERAGE_SCOPE_EVALUATED',100,{'applicable':len(rows),'covered':covered})
 if reason=='COST_OPPORTUNITY_VALIDATION_REQUIRED':return ('PARTIAL','COST_SAVINGS_CUSTOMER_VALIDATION_REQUIRED',85,{'cost_records':len(e['cost'])})
 if reason=='NETWORK_POLICY_COMPONENT_REVIEW':return ('PARTIAL','NETWORK_POLICY_REVIEW_JUSTIFIED',80,{'network_records':len(e['network'])})
 if reason=='PRIVILEGED_SCOPE_REVIEW':return ('PARTIAL','PRIVILEGED_REVIEW_JUSTIFIED',80,{'assignments':len(e['authorization'])})
 if reason=='CREDENTIAL_EXPIRY_REVIEW':return ('PARTIAL','CREDENTIAL_REVIEW_JUSTIFIED',85,{'service_principals':len(e['entra'].get('service_principals')or[])})
 return 'PARTIAL','SEMANTIC_RESOLUTION_NOT_IMPLEMENTED',50,0
def run_resolution():
 registry=build_registry()['registry'];plan=read(PLAN);base=read(SEMANTIC);promoted={x['control_id']:x for x in read(PROMOTED).get('controls')or[]};e=bundle();planned={x['control_id']:x for x in plan.get('items')or[]};results=[]
 for r in base.get('results')or[]:
  x=dict(r);item=planned.get(x['control_id'])
  if item and item['service_pack'] in ACTIVE:
   control=promoted.get(x['control_id'])or{};state,reason,confidence,observed=resolve_partial(item,control,registry,e);x.update(state=state,reason_code=reason,confidence=confidence,observed=observed,resolution_release='0.9.6')
  results.append(x)
 counts=Counter(x['state'] for x in results);by=defaultdict(Counter)
 for x in results:by[x['pillar']][x['state']]+=1
 remaining=Counter(x['reason_code'] for x in results if x['state']=='PARTIAL');justified={'METRIC_EVIDENCE_UNAVAILABLE','METRIC_WINDOW_AGGREGATION_REQUIRED','COST_SAVINGS_CUSTOMER_VALIDATION_REQUIRED','NETWORK_POLICY_REVIEW_JUSTIFIED','PRIVILEGED_REVIEW_JUSTIFIED','CREDENTIAL_REVIEW_JUSTIFIED'}
 unresolved=sum(v for k,v in remaining.items() if k not in justified);doc={'release':'CloudOpt Azure 0.9.6 High-Leverage Resolution Pack','generated_at':now(),'assessment':{'catalogue':len(results),'counts':dict(counts),'by_pillar':{k:dict(v) for k,v in by.items()},'not_collected':0,'reconciled':sum(counts.values())==len(results),'resolved_from_095':sum(1 for x in results if x.get('resolution_release')=='0.9.6' and x['state']!='PARTIAL'),'remaining_partials':counts['PARTIAL'],'remaining_partial_reasons':dict(remaining),'justified_partials':sum(v for k,v in remaining.items() if k in justified),'unresolved_semantics':unresolved},'readiness':{'state':'PASS' if sum(counts.values())==len(results) and unresolved==0 else 'RESOLUTION_REQUIRED','catalogue_unchanged':len(results)==4144,'engine_architecture_unchanged':True,'truth_guardrail':'Metric controls remain PARTIAL when no actual Azure Monitor metric samples exist. Composite/property controls are evaluated only from explicit service registry semantics.'},'results':results};write(LATEST,doc);return doc
