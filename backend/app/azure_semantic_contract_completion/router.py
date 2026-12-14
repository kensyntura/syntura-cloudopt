from __future__ import annotations
import json,re
from datetime import datetime,timezone
from pathlib import Path
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel
router=APIRouter(prefix='/api/azure/semantic-contract-completion',tags=['azure-semantic-contract-completion'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';ASSESS=DATA/'azure_production_evidence'/'latest.json';LIB=DATA/'azure_mass_promotion'/'promoted_library.json';ROOT=DATA/'azure_semantic_contract_completion';LATEST=ROOT/'latest.json';OVERRIDES=ROOT/'semantic_overrides.json';RELEASE='CloudOpt Azure 1.0 Control Semantic Contract Completion'
REL={'app_service':['microsoft.insights/components','microsoft.network/privateendpoints'],'sql_database':['microsoft.network/privateendpoints','microsoft.insights/diagnosticsettings'],'virtual_machines':['microsoft.network/networkinterfaces','microsoft.compute/disks'],'vnet':['microsoft.network/networksecuritygroups','microsoft.network/privateendpoints'],'nsg':['microsoft.network/networkinterfaces','microsoft.network/virtualnetworks'],'public_ip':['microsoft.network/networkinterfaces','microsoft.network/loadbalancers','microsoft.network/applicationgateways'],'log_analytics':['microsoft.insights/components'],'application_insights':['microsoft.operationalinsights/workspaces'],'managed_disks':['microsoft.compute/virtualmachines'],'azure_ai':['microsoft.network/privateendpoints'],'network_core':['microsoft.network/virtualnetworks','microsoft.network/networkinterfaces']}
class Req(BaseModel):customer_id:str='syntura';environment_id:str='production'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,d=None):
 if not p.exists():return {} if d is None else d
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def explicit_threshold(text):
 text=' '.join(str(text or '').split());patterns=[(r'(?:<=|≤|at most|no more than|below|under|less than)\s*([0-9]+(?:\.[0-9]+)?)\s*(%|percent|ms|milliseconds|seconds|s|gb|mb|tb)?','lte'),(r'(?:>=|≥|at least|no less than|above|over|greater than)\s*([0-9]+(?:\.[0-9]+)?)\s*(%|percent|ms|milliseconds|seconds|s|gb|mb|tb)?','gte')]
 for pat,op in patterns:
  m=re.search(pat,text,re.I)
  if m:return {'operator':op,'threshold':float(m.group(1)),'unit':(m.group(2) or '').lower() or None,'source_excerpt':m.group(0)}
 # Symbolic value first: 80%, 200ms followed by comparator is intentionally not assumed.
 return None
def compile_one(c,row):
 ev=dict(c.get('evaluator') or row.get('evaluator') or {});args=dict(ev.get('args') or {});typ=str(ev.get('type') or '');cid=str(c.get('control_id') or row.get('control_id'));pack=str(c.get('service_pack') or row.get('service_pack') or '').lower();text=' | '.join(str(x or '') for x in [c.get('title'),c.get('description'),c.get('recommendation'),c.get('rationale'),c.get('source_text'),row.get('title')]);out={'control_id':cid,'evaluator_type':typ,'state':'SEMANTIC_DEFINITION_REQUIRED','provenance':[],'override':None}
 if typ in {'metric_percentile','metric_threshold','utilization_threshold','property_threshold'}:
  has_op=args.get('operator') or args.get('comparison');has_val=args.get('threshold') is not None or args.get('value') is not None
  if has_op and has_val:out.update(state='SEMANTIC_CONTRACT_COMPLETED',override={'args':args},provenance=['existing_evaluator_args']);return out
  found=explicit_threshold(text)
  if found:
   args.setdefault('operator',found['operator']);args.setdefault('threshold',found['threshold']);
   if found.get('unit'):args.setdefault('unit',found['unit'])
   out.update(state='SEMANTIC_CONTRACT_COMPLETED',override={'args':args},provenance=[{'source':'explicit_control_text','excerpt':found['source_excerpt']}]);return out
  out['reason']='No explicit numeric comparator and threshold in authoritative control metadata.';return out
 if typ in {'related_resource_exists','related_resource_count'}:
  existing=args.get('related_types') or args.get('resource_types') or args.get('related_type')
  if existing:out.update(state='SEMANTIC_CONTRACT_COMPLETED',override={'args':args},provenance=['existing_relationship_args']);return out
  if pack in REL:
   args.pop('relationship_mapping_required',None);args['related_types']=REL[pack];out.update(state='SEMANTIC_CONTRACT_COMPLETED',override={'args':args},provenance=[{'source':'validated_service_pack_relationship_map','service_pack':pack}]);return out
  out['reason']='No explicit or validated service-pack relationship mapping.';return out
 out['reason']='Evaluator family is outside semantic completion scope.';return out
def build(req):
 assessment=read(ASSESS,{});lib=read(LIB,{});controls={str(x.get('control_id')):x for x in lib.get('controls') or []};targets=[x for x in assessment.get('results') or [] if x.get('state')=='PARTIAL' and str(x.get('reason_code') or '') in {'METRIC_THRESHOLD_METADATA_REQUIRED','PROPERTY_THRESHOLD_METADATA_REQUIRED','RELATIONSHIP_MAPPING_REQUIRED'}];items=[compile_one(controls.get(str(r.get('control_id')),{}),r) for r in targets];over={x['control_id']:x['override'] for x in items if x['state']=='SEMANTIC_CONTRACT_COMPLETED' and x.get('override')};doc={'release':RELEASE,'generated_at':now(),'customer_id':req.customer_id,'environment_id':req.environment_id,'targets':len(targets),'completed':len(over),'definition_required':sum(x['state']=='SEMANTIC_DEFINITION_REQUIRED' for x in items),'overrides':over,'items':items,'truth_guardrail':'Only existing evaluator args, explicit numeric comparator text, or validated service-pack relationship maps are compiled. No thresholds are invented.'};write(OVERRIDES,{'release':RELEASE,'generated_at':doc['generated_at'],'overrides':over});write(LATEST,doc);return doc
@router.post('/build')
def api_build(req:Req):return build(req)
@router.get('/latest')
def latest():
 if not LATEST.exists():raise HTTPException(404,'No semantic contract completion run.')
 return read(LATEST)
