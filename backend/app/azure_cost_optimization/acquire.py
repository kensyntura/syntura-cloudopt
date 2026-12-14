"""CloudOpt Build 4.1: acquisition planning and evidence verification, no fabricated telemetry."""
import json,sys,re,subprocess,shutil
from pathlib import Path
from datetime import datetime,timezone

VM='microsoft.compute/virtualmachines'
def run(root):
 root=Path(root);data=root/'backend'/'data';src=data/'azure_cost_optimization_foundation'/'latest.json'
 if not src.exists():raise FileNotFoundError('Run accepted RC1.4 canonical inventory first')
 base=json.loads(src.read_text(encoding='utf-8-sig'))
 if base.get('release')!='CloudOpt Azure Cost Optimization Foundation RC1.4':raise ValueError('Expected RC1.4 canonical inventory')
 resources=base.get('resources',[]);vms=[r for r in resources if str(r.get('resource_type') or '').lower()==VM]
 plan=[]
 for r in vms:
  plan.append({'resource_id':r['resource_id'],'name':r.get('name'),'current_sku':r.get('current_sku'),
   'region':r.get('location'),'required_metrics':['Percentage CPU','Available Memory Bytes (guest agent if enabled)','Disk Read Bytes','Disk Write Bytes','Network In Total','Network Out Total'],
   'required_window_days':30,'metric_coverage':'NOT_VERIFIED','cost_amount':None,'currency':None,'billing_period':None,
   'cost_state':'NOT_VERIFIED','pricing_state':'NOT_VERIFIED','recommendation_readiness':'ADDITIONAL_EVIDENCE_REQUIRED'})
 result={'release':'CloudOpt Azure Cost Optimization Utilization and Cost Acquisition RC1','generated_utc':datetime.now(timezone.utc).isoformat(),
 'canonical_resources':len(resources),'vm_candidates':len(vms),'vm_acquisition_plan':plan,
 'cost_source':'NOT_VERIFIED','metrics_source':'NOT_VERIFIED','recommendations':[],'savings_total':None,
 'state':'ACQUISITION_PLAN_READY','guardrails':['No cloud API calls made by this plan generator','No missing telemetry converted to zero utilization','No cost inferred from record counts','No target SKU or savings until measurements and pricing are validated']}
 out=data/'azure_cost_optimization_acquisition';out.mkdir(parents=True,exist_ok=True)
 p=out/'latest.json';p.write_text(json.dumps(result,indent=2),encoding='utf-8')
 return p,result
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT AZURE UTILIZATION & COST ACQUISITION RC1 GENERATED');print('CANONICAL RESOURCES:',r['canonical_resources']);print('VM CANDIDATES:',r['vm_candidates']);print('METRICS AND COST: NOT VERIFIED');print('NO SKU RECOMMENDATIONS OR SAVINGS');print('OUTPUT:',p)
