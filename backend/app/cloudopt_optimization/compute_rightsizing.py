"""CloudOpt FinOps Build 6.1: provider-neutral compute rightsizing readiness.
Read-only evaluation. Does not infer a target SKU, compatible size, or savings.
"""
import json,sys,statistics
from pathlib import Path
from datetime import datetime,timezone

def ts(v):
 try:return datetime.fromisoformat(str(v).replace('Z','+00:00'))
 except (ValueError,TypeError):return None

def quality(metric):
 if not isinstance(metric,dict) or metric.get('state')!='COLLECTED':return {'state':'NOT_COLLECTED','points':0}
 points={}
 for item in metric.get('points',[]):
  if not isinstance(item,dict):continue
  t=ts(item.get('timestamp'));v=item.get('average')
  if t and isinstance(v,(int,float)) and not isinstance(v,bool):points[t]=float(v)
 times=sorted(points)
 span=(times[-1]-times[0]).total_seconds()/86400 if len(times)>1 else 0
 vals=sorted(points.values())
 percentile=lambda q:vals[min(len(vals)-1,int((len(vals)-1)*q))] if vals else None
 return {'state':'OBSERVED' if vals else 'NO_VALID_POINTS','points':len(vals),
  'observed_span_days':round(span,2),'p95':round(percentile(.95),3) if vals else None,
  'maximum':max(vals) if vals else None,'first':times[0].isoformat() if times else None,
  'last':times[-1].isoformat() if times else None,
  'window_quality':'INSUFFICIENT' if span<29 else 'SPAN_PRESENT_NOT_CONTINUITY_VERIFIED'}

def run(root):
 root=Path(root);base=root/'backend/data'
 cp=base/'azure_cost_optimization_foundation/latest.json';lp=base/'azure_cost_optimization_live/latest.json'
 canonical=json.loads(cp.read_text(encoding='utf-8-sig'))
 if canonical.get('release')!='CloudOpt Azure Cost Optimization Foundation RC1.4':raise ValueError('RC1.4 canonical baseline required')
 live=json.loads(lp.read_text(encoding='utf-8-sig')) if lp.exists() else {'resources':[]}
 byid={str(x.get('resource_id','')).lower().rstrip('/'):x for x in live.get('resources',[])}
 output=[]
 for r in canonical.get('resources',[]):
  if str(r.get('resource_type','')).lower()!='microsoft.compute/virtualmachines':continue
  rid=r['resource_id'];e=byid.get(rid.lower().rstrip('/'),{});metrics=e.get('metrics',{})
  cpu=quality(metrics.get('Percentage CPU'));disk=quality(metrics.get('Disk Read Bytes'));network=quality(metrics.get('Network In Total'))
  missing=[]
  if not (e.get('current_sku') or r.get('current_sku')):missing.append('CURRENT_SKU')
  if cpu.get('window_quality')!='SPAN_PRESENT_NOT_CONTINUITY_VERIFIED':missing.append('OBSERVATION_WINDOW')
  if metrics.get('Guest memory',{}).get('state')!='COLLECTED':missing.append('MEMORY_UTILIZATION')
  missing.extend(['PERFORMANCE_REQUIREMENTS','SKU_COMPATIBILITY','TARGET_PRICE','EFFECTIVE_CURRENT_COST','WORKLOAD_APPROVAL'])
  output.append({'provider':'azure','resource_id':rid,'current_sku':e.get('current_sku') or r.get('current_sku'),
   'region':e.get('region') or r.get('location'),'cpu':cpu,'disk':disk,'network':network,
   'missing_requirements':missing,'readiness':'BLOCKED_INSUFFICIENT_EVIDENCE',
   'recommended_sku':None,'projected_monthly_cost':None,'potential_monthly_savings':None,
   'recommendation':None,'change_authorized':False})
 result={'release':'CloudOpt FinOps Compute Rightsizing Intelligence RC1','generated_utc':datetime.now(timezone.utc).isoformat(),
  'canonical_resources':len(canonical.get('resources',[])),'vm_candidates':len(output),'resources':output,
  'confirmed_rightsizing_recommendations':[],'savings_total':None,'state':'RIGHTSIZING_EVIDENCE_REVIEW',
  'guardrails':['No CPU-only downsizing','No 30-day coverage inferred from query window','No target SKU without compatibility and memory requirements','No savings without comparable effective prices','No changes to Azure Assessment']}
 dest=base/'cloudopt_finops_rightsizing';dest.mkdir(parents=True,exist_ok=True)
 p=dest/'latest.json';p.write_text(json.dumps(result,indent=2),encoding='utf-8');return p,result
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 6.1 GENERATED');print('CANONICAL RESOURCES:',r['canonical_resources']);print('VM CANDIDATES:',r['vm_candidates']);print('CONFIRMED RIGHTSIZING RECOMMENDATIONS: 0');print('SAVINGS: NOT CALCULATED');print('OUTPUT:',p)
