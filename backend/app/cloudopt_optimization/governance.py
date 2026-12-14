"""CloudOpt 8.1 read-only governance evidence checks. No policy enforcement or invented compliance."""
import json,sys
from pathlib import Path
from datetime import datetime,timezone
CHECKS={'COST_ALLOCATION_TAGS':['cost_center','environment'],'RESOURCE_OWNER':['owner'],'BUDGET_GOVERNANCE':['budget_assignment','budget_period','actual_spend'],'POLICY_COMPLIANCE':['policy_assignment','compliance_evaluation'],'ANOMALY_READINESS':['cost_timeseries','baseline_window'],'APPROVAL_WORKFLOW':['approver','approval_state'],'AUDIT_TRAIL':['evidence_provenance','evaluation_timestamp']}
def run(root):
 base=Path(root)/'backend/data';doc=json.loads((base/'azure_canonical_evidence/latest.json').read_text(encoding='utf-8-sig'));resources=(doc.get('inventory') or {}).get('resources',[])
 if not isinstance(resources,list):raise ValueError('Invalid canonical inventory')
 rows=[]
 for r in resources:
  if not isinstance(r,dict) or not isinstance(r.get('id'),str):continue
  tags=r.get('tags') if isinstance(r.get('tags'),dict) else {}
  for check,required in CHECKS.items():
   present=[]
   if check=='COST_ALLOCATION_TAGS':present=[x for x in required if tags.get(x)]
   if check=='RESOURCE_OWNER' and tags.get('owner'):present=['owner']
   rows.append({'resource_id':r['id'],'check':check,'observed_fields':present,'missing_requirements':[x for x in required if x not in present],'state':'PARTIAL_EVIDENCE' if present else 'NOT_VERIFIED','compliant':None,'action_authorized':False})
 out={'release':'CloudOpt FinOps Governance and Policy Intelligence RC1','generated_utc':datetime.now(timezone.utc).isoformat(),'canonical_resources':len(resources),'checks':rows,'check_count':len(rows),'confirmed_violations':[],'policy_changes':[],'state':'GOVERNANCE_EVIDENCE_REVIEW','guardrails':['Missing tags are not automatic policy violations','No budget status without actual spend','No anomaly without cost history','No enforcement or approval mutation','Frozen Azure Assessment unchanged']}
 dest=base/'cloudopt_finops_governance';dest.mkdir(parents=True,exist_ok=True);p=dest/'latest.json';p.write_text(json.dumps(out,indent=2));return p,out
if __name__=='__main__':
 p,x=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 8.1 GENERATED');print('CANONICAL RESOURCES:',x['canonical_resources']);print('GOVERNANCE CHECKS:',x['check_count']);print('CONFIRMED VIOLATIONS: 0');print('OUTPUT:',p)
