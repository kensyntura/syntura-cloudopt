"""CloudOpt FinOps 5.2: evidence-gated idle-resource detection, read-only.
Never interprets missing telemetry as zero usage or creates financial claims.
"""
from __future__ import annotations
import json,sys,statistics
from pathlib import Path
from datetime import datetime,timezone

REQUIRED_WINDOW_DAYS=30

def timestamp(s):
 if not isinstance(s,str):return None
 try:return datetime.fromisoformat(s.replace('Z','+00:00'))
 except ValueError:return None

def metric_quality(metric):
 if not isinstance(metric,dict) or metric.get('state')!='COLLECTED':return {'state':'NOT_COLLECTED','valid_points':0}
 points=[]
 for p in metric.get('points',[]):
  if not isinstance(p,dict):continue
  t=timestamp(p.get('timestamp'))
  v=p.get('average')
  if t and isinstance(v,(int,float)) and not isinstance(v,bool):points.append((t,float(v)))
 points.sort(key=lambda x:x[0]);unique={t:v for t,v in points}
 times=sorted(unique)
 span=(times[-1]-times[0]).total_seconds()/86400 if len(times)>1 else 0
 return {'state':'OBSERVED' if times else 'NO_VALID_POINTS','valid_points':len(times),
  'first_observation':times[0].isoformat() if times else None,
  'last_observation':times[-1].isoformat() if times else None,
  'observed_span_days':round(span,2),
  'mean':round(statistics.mean(unique.values()),4) if times else None,
  'maximum':max(unique.values()) if times else None,
  'coverage_state':'WINDOW_NOT_ESTABLISHED' if span<REQUIRED_WINDOW_DAYS else 'WINDOW_SPAN_PRESENT'}

def run(root):
 root=Path(root);base=root/'backend/data'
 canonical=json.loads((base/'azure_cost_optimization_foundation/latest.json').read_text(encoding='utf-8-sig'))
 if canonical.get('release')!='CloudOpt Azure Cost Optimization Foundation RC1.4':raise ValueError('RC1.4 canonical inventory required')
 live_path=base/'azure_cost_optimization_live/latest.json'
 live=json.loads(live_path.read_text(encoding='utf-8-sig')) if live_path.exists() else {'resources':[]}
 live_by_id={str(x.get('resource_id','')).lower().rstrip('/'):x for x in live.get('resources',[])}
 output=[]
 for resource in canonical.get('resources',[]):
  typ=str(resource.get('resource_type') or '').lower()
  if typ not in ('microsoft.compute/virtualmachines','microsoft.web/serverfarms','microsoft.sql/servers/databases','microsoft.dbforpostgresql/flexibleservers','microsoft.dbformysql/flexibleservers','microsoft.storage/storageaccounts'):
   continue
  rid=resource['resource_id'];observed=live_by_id.get(rid.lower().rstrip('/'))
  metrics=observed.get('metrics',{}) if observed else {}
  cpu=metric_quality(metrics.get('Percentage CPU'))
  disk=metric_quality(metrics.get('Disk Read Bytes'))
  network=metric_quality(metrics.get('Network In Total'))
  # No threshold-based classification without a service-specific validated policy and sufficient window.
  gaps=[]
  if not observed:gaps.append('RESOURCE_TELEMETRY')
  if cpu.get('coverage_state')!='WINDOW_SPAN_PRESENT':gaps.append('OBSERVATION_WINDOW')
  if typ=='microsoft.compute/virtualmachines' and metrics.get('Guest memory',{}).get('state')!='COLLECTED':gaps.append('GUEST_MEMORY')
  gaps.extend(['SERVICE_SPECIFIC_IDLE_POLICY','WORKLOAD_SCHEDULE','OWNER_CONFIRMATION'])
  output.append({'provider':'azure','resource_id':rid,'resource_type':typ,'current_sku':resource.get('current_sku'),
   'cpu':cpu,'disk':disk,'network':network,'classification':'INSUFFICIENT_EVIDENCE',
   'missing_requirements':gaps,'shutdown_recommended':False,'recommended_action':None,
   'potential_savings':None,'review_state':'ADDITIONAL_EVIDENCE_REQUIRED'})
 result={'release':'CloudOpt FinOps Idle Resource Detection RC1','generated_utc':datetime.now(timezone.utc).isoformat(),
  'canonical_resource_count':len(canonical.get('resources',[])),
  'in_scope_resources':len(output),'resources':output,
  'confirmed_idle':0,'confirmed_underutilized':0,'recommendations':[],'savings_total':None,
  'state':'EVIDENCE_QUALITY_CLASSIFIED',
  'guardrails':['No missing metrics interpreted as zero','30-day request is not 30-day observed coverage',
   'No universal CPU-only idle threshold','No shutdown without workload and owner validation',
   'No savings without verified cost and comparable scenario']}
 dest=base/'cloudopt_finops_idle';dest.mkdir(parents=True,exist_ok=True)
 path=dest/'latest.json';path.write_text(json.dumps(result,indent=2),encoding='utf-8');return path,result
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 5.2 GENERATED');print('CANONICAL RESOURCES:',r['canonical_resource_count']);print('IN-SCOPE RESOURCES:',r['in_scope_resources']);print('CONFIRMED IDLE: 0');print('SAVINGS: NOT CALCULATED');print('OUTPUT:',p)
