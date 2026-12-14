"""CloudOpt FinOps Build 4.4: provider-neutral, evidence-gated rule evaluation.
Read-only. Candidates are NOT confirmed recommendations or financial savings.
"""
import json,sys,collections
from pathlib import Path
from datetime import datetime,timezone

RULES={
 'RIGHTSIZE':('compute',['utilization_window','current_sku','sku_compatibility','current_cost','target_price']),
 'IDLE_OR_SCHEDULE':('compute',['utilization_window','schedule','owner_approval','current_cost']),
 'RESERVATION_ELIGIBILITY':('compute',['commitment_inventory','usage_baseline','effective_price']),
 'UNATTACHED_DISK':('storage',['attachment_state','dependency_review','owner_approval','current_cost']),
 'ACCESS_TIER':('storage',['access_pattern','retention_policy','tier_compatibility','current_cost','target_price']),
 'LIFECYCLE':('storage',['access_pattern','retention_policy','owner_approval']),
 'CAPACITY':('storage',['capacity_metrics','performance_constraints','target_price']),
 'SERVICE_TIER':('database',['utilization_window','availability_requirements','tier_compatibility','current_cost','target_price']),
 'COMPUTE_CAPACITY':('database',['utilization_window','performance_constraints','target_price']),
 'STORAGE_CAPACITY':('database',['storage_growth','retention_policy','target_price']),
 'PLAN_SIZE':('application',['utilization_window','plan_compatibility','current_cost','target_price']),
 'WORKER_COUNT':('application',['utilization_window','scaling_constraints','current_cost']),
 'AUTOSCALE':('application',['demand_profile','scaling_constraints','cost_model']),
 'UNUSED_RESOURCE':('network',['association_state','dependency_review','owner_approval','current_cost']),
 'SERVICE_SPECIFIC_REVIEW':('other',['provider_specific_rule','validated_evidence']),
}

def run(root):
 root=Path(root);base=root/'backend'/'data';source=base/'cloudopt_optimization_discovery'/'latest.json'
 if not source.exists():raise FileNotFoundError('Run Build 4.3 opportunity discovery first')
 doc=json.loads(source.read_text(encoding='utf-8-sig'))
 if doc.get('release')!='CloudOpt Optimization Opportunity Discovery RC1':raise ValueError('Wrong discovery baseline')
 candidates=doc.get('opportunity_candidates',[])
 if not isinstance(candidates,list):raise ValueError('Candidates must be an array')
 evaluated=[];unknown=[]
 for c in candidates:
  kind=c.get('opportunity_class');domain=c.get('domain');rule=RULES.get(kind)
  if not rule or (rule[0]!=domain and not (kind=='CAPACITY' and domain=='network')):
   unknown.append(kind);required=['RECOGNIZED_DOMAIN_RULE']
  else:required=(['network_capacity_metrics','dependency_review','current_cost','target_price'] if kind=='CAPACITY' and domain=='network' else rule[1])
  # RC1 is a contract framework. No evidence is inferred from an opportunity label.
  evaluated.append({'provider':c.get('provider'),'resource_id':c.get('resource_id'),
   'domain':domain,'opportunity_class':kind,'required_evidence':required,
   'verified_evidence':[],'missing_evidence':required,'eligibility':'NOT_VERIFIED',
   'readiness':'ADDITIONAL_EVIDENCE_REQUIRED','implementation_risk':'NOT_EVALUATED',
   'validation_steps':['Confirm evidence provenance','Verify workload and dependencies','Obtain owner approval'],
   'recommended_action':None,'target_configuration':None,'potential_monthly_saving':None})
 result={'release':'CloudOpt FinOps Shared Optimization Rules RC1','generated_utc':datetime.now(timezone.utc).isoformat(),
  'source_candidate_count':len(candidates),'evaluated_count':len(evaluated),
  'rules_defined':len(RULES),'unknown_rules':sorted(set(str(x) for x in unknown)),
  'domain_counts':dict(collections.Counter(x['domain'] for x in evaluated)),
  'evaluations':evaluated,'confirmed_recommendations':[], 'potential_savings_total':None,
  'state':'EVIDENCE_GATED','shared_contract_version':'1.0',
  'provider_adapters':['azure-current','aws-future','gcp-possible','m365-applicable'],
  'guardrails':['Candidates never become findings without qualifying evidence',
  'Missing evidence is not failure or zero utilization','No SKU or saving without compatibility and comparable prices',
  'No financial double counting','Assessment recommendation intelligence unchanged']}
 dest=base/'cloudopt_optimization_rules';dest.mkdir(parents=True,exist_ok=True)
 path=dest/'latest.json';path.write_text(json.dumps(result,indent=2),encoding='utf-8')
 return path,result
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 4.4 GENERATED');print('CANDIDATES EVALUATED:',r['evaluated_count']);print('RULES:',r['rules_defined']);print('UNKNOWN RULES:',r['unknown_rules']);print('CONFIRMED RECOMMENDATIONS: 0');print('SAVINGS: NOT CALCULATED');print('OUTPUT:',p)
