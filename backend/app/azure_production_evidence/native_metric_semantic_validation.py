from __future__ import annotations
import json,hashlib,re
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
RELEASE='CloudOpt Azure 1.0 Native Metric Semantic Validation Gate'
SCHEMA='cloudopt.azure.native-metric-semantic-validation.v1'
# Explicit validation policy for promoted bindings. No compliance thresholds are defined here.
POLICY={
('app_service','response_time','httpresponsetime'):'DIRECT',
('virtual_machines','cpu_headroom','percentage cpu'):'DERIVED',
('virtual_machines','memory_headroom','available memory bytes'):'DERIVED',
('virtual_machines','queue_depth','data disk queue depth'):'DIRECT',
('sql_database','cpu_headroom','cpu_percent'):'DERIVED',
('sql_database','database_utilization','cpu_percent'):'DIRECT',
('sql_database','storage_capacity','storage'):'DIRECT',
('application_insights','response_time','requests/duration'):'DIRECT',
('azure_ai','response_time','latency'):'DIRECT',
('app_service','memory_headroom','memoryworkingset'):'DERIVED',
('app_service','instance_capacity','instancecount'):'DERIVED',
('sql_database','instance_capacity','workers_percent'):'DERIVED',
('managed_disks','io_performance','composite disk read bytes/sec'):'DERIVED',
('application_insights','memory_headroom','performancecounters/memoryavailablebytes'):'DERIVED',
('log_analytics','memory_headroom','average_% available memory'):'DERIVED',
('log_analytics','io_performance','average_disk read bytes/sec'):'DERIVED',
('virtual_machines','io_performance','disk read bytes'):'DERIVED',
('virtual_machines','database_utilization','percentage cpu'):'REJECTED',
('sql_database','connection_saturation','connection_successful'):'REJECTED',
('log_analytics','queue_depth','average_processor queue length'):'REJECTED',
}

def norm(s):return re.sub(r'\s+',' ',str(s or '').strip().lower())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def validate(binding_path,out_path):
 d=load(binding_path); rows=[]
 for b in d.get('bindings') or []:
  state=b.get('promotion_state'); am=b.get('azure_metric') or {}; key=(norm(b.get('service_pack')),norm(b.get('semantic_metric')),norm(am.get('name')))
  if state!='APPROVED_BINDING':
   decision='OUTSIDE_GATE'; reason='Binding was not promoted; semantic gate does not override promotion state.'
  else:
   decision=POLICY.get(key,'REVIEW_REQUIRED')
   reason={'DIRECT':'Native metric directly measures the semantic concept; threshold remains separately unapproved.',
           'DERIVED':'Native metric is a valid input but requires an explicit formula/context before control evaluation.',
           'REJECTED':'Native metric does not establish the stated semantic concept and must not drive control evaluation.',
           'REVIEW_REQUIRED':'No explicit semantic compatibility rule is approved for this binding.'}[decision]
  rows.append({'control_id':b.get('control_id'),'service_pack':b.get('service_pack'),'semantic_metric':b.get('semantic_metric'),'resource_type':b.get('resource_type'),'azure_metric':am.get('name'),'display_name':am.get('display_name'),'aggregation':am.get('primary_aggregation'),'mapping_confidence':b.get('mapping_confidence'),'binding_state':state,'semantic_decision':decision,'reason':reason,'threshold_state':'NOT_APPROVED','assessment_effect':'NONE'})
 c=Counter(r['semantic_decision'] for r in rows)
 approved=[r for r in rows if r['binding_state']=='APPROVED_BINDING']; gated=[r for r in approved if r['semantic_decision'] in {'DIRECT','DERIVED','REJECTED','REVIEW_REQUIRED'}]
 doc={'schema':SCHEMA,'release':RELEASE,'generated_at':datetime.now(timezone.utc).isoformat(),'records':len(rows),'approved_binding_inputs':len(approved),'decision_counts':dict(sorted(c.items())),'quality':{'approved_bindings_accounted_for':len(gated),'approved_bindings_reconciled':len(gated)==len(approved),'thresholds_approved':0,'assessment_outcomes_changed':0},'source':{'path':str(binding_path),'sha256':sha(binding_path)},'guardrail':'Semantic validation classifies metric meaning only. DIRECT and DERIVED do not authorize a compliance threshold. No decision in this artifact can directly produce PASS, FAIL, or NOT_APPLICABLE.','validations':rows}
 out=Path(out_path);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(doc,indent=2),encoding='utf-8');return doc
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('bindings');p.add_argument('output');a=p.parse_args();d=validate(a.bindings,a.output);print(json.dumps({'records':d['records'],'approved_binding_inputs':d['approved_binding_inputs'],'decision_counts':d['decision_counts'],'quality':d['quality']},indent=2))
