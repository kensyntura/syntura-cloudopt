"""CloudOpt FinOps Build 6.4 RC1: evidence-gated application and Kubernetes optimization.
Read-only Azure adapter over shared CloudOpt opportunity contracts.
"""
import json,sys
from pathlib import Path
from datetime import datetime,timezone

SERVICES={
 'microsoft.web/serverfarms':'APP_SERVICE_PLAN',
 'microsoft.web/sites':'WEB_APP_OR_FUNCTION',
 'microsoft.app/containerapps':'CONTAINER_APP',
 'microsoft.containerservice/managedclusters':'AKS_CLUSTER',
 'microsoft.containerservice/managedclusters/agentpools':'AKS_NODE_POOL',
}
RULES={
 'APP_SERVICE_PLAN':{
  'PLAN_RIGHTSIZE':['current_plan_sku','cpu_memory_utilization','worker_count','feature_compatibility','availability_requirements','current_cost','target_price'],
  'WORKER_COUNT':['current_workers','autoscale_policy','load_profile','availability_requirements','current_cost'],
  'AUTOSCALE':['load_profile','scaling_limits','scale_history','application_slo','cost_model']},
 'WEB_APP_OR_FUNCTION':{
  'APP_HOSTING_EFFICIENCY':['hosting_plan_identity','request_load','execution_profile','app_dependencies','current_cost'],
  'FUNCTION_CONSUMPTION_REVIEW':['function_plan_type','execution_count','execution_duration','memory_usage','cold_start_constraints','comparable_prices']},
 'CONTAINER_APP':{
  'REPLICA_RIGHTSIZE':['cpu_memory_requests','observed_utilization','replica_history','min_max_replicas','application_slo','current_cost','target_price'],
  'SCALE_POLICY':['scale_rules','traffic_profile','queue_depth','cold_start_constraints','current_cost']},
 'AKS_CLUSTER':{
  'NODE_POOL_RIGHTSIZE':['node_pool_inventory','node_sku','node_utilization','pod_scheduling','availability_zones','current_cost','target_price'],
  'CLUSTER_AUTOSCALER':['node_pool_scaling_limits','node_utilization','pod_scheduling','pdb_constraints','current_cost'],
  'K8S_REQUEST_LIMITS':['container_requests','container_limits','observed_cpu_memory','hpa_vpa_configuration','workload_slo']},
 'AKS_NODE_POOL':{
  'NODE_POOL_RIGHTSIZE':['node_sku','node_utilization','pod_scheduling','availability_zones','current_cost','target_price'],
  'CLUSTER_AUTOSCALER':['node_count','scaling_limits','pod_scheduling','pdb_constraints','current_cost']},
}
def classify(r):
 t=str(r.get('type') or '').lower()
 return SERVICES.get(t)
def run(root):
 root=Path(root);base=root/'backend/data';src=base/'azure_canonical_evidence/latest.json'
 if not src.exists():raise FileNotFoundError('Canonical Azure inventory missing')
 doc=json.loads(src.read_text(encoding='utf-8-sig'))
 resources=(doc.get('inventory') or {}).get('resources',[])
 if not isinstance(resources,list):raise ValueError('inventory.resources must be an array')
 selected=[];candidates=[]
 for r in resources:
  if not isinstance(r,dict):continue
  service=classify(r);rid=r.get('id')
  if not service or not isinstance(rid,str) or not rid.lower().startswith('/subscriptions/'):continue
  selected.append(rid)
  sku=r.get('sku');current_sku=sku.get('name') if isinstance(sku,dict) else sku if isinstance(sku,str) else None
  for rule,required in RULES[service].items():
   candidates.append({'provider':'azure','resource_id':rid,'resource_type':str(r.get('type') or '').lower(),
    'service':service,'region':r.get('location'),'current_sku':current_sku,
    'opportunity_class':rule,'required_evidence':required,'verified_evidence':[],
    'missing_evidence':required,'eligibility':'NOT_VERIFIED','readiness':'ADDITIONAL_EVIDENCE_REQUIRED',
    'implementation_risk':'NOT_EVALUATED','target_plan':None,'target_node_sku':None,
    'target_replicas':None,'current_cost':None,'projected_cost':None,
    'potential_savings':None,'recommended_action':None})
 result={'release':'CloudOpt FinOps Application and Kubernetes Optimization RC1',
  'generated_utc':datetime.now(timezone.utc).isoformat(),'canonical_resources':len(resources),
  'application_resources':len(selected),'candidate_count':len(candidates),'candidates':candidates,
  'confirmed_recommendations':[],'savings_total':None,'state':'EVIDENCE_GATED_APPLICATION_DISCOVERY',
  'service_counts':{s:sum(c['service']==s for c in candidates) for s in SERVICES.values()},
  'guardrails':['No plan or replica change without measured load and compatibility',
   'No AKS node reduction without pod scheduling and disruption constraints',
   'Function hosting eligibility must be service-specific',
   'No financial claims without resource-level cost and comparable prices',
   'Frozen Azure Assessment remains unchanged']}
 dest=base/'cloudopt_finops_application';dest.mkdir(parents=True,exist_ok=True)
 out=dest/'latest.json';out.write_text(json.dumps(result,indent=2),encoding='utf-8')
 return out,result
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 6.4 GENERATED');print('CANONICAL RESOURCES:',r['canonical_resources']);print('APPLICATION RESOURCES:',r['application_resources']);print('APPLICATION CANDIDATES:',r['candidate_count']);print('CONFIRMED RECOMMENDATIONS: 0');print('SAVINGS: NOT CALCULATED');print('OUTPUT:',p)
