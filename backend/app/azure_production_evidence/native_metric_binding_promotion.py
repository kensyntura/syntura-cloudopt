from __future__ import annotations
import json,hashlib
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path

RELEASE='CloudOpt Azure 1.0 Native Metric Binding Promotion Engine'
SCHEMA='cloudopt.azure.native-metric-binding-promotion.v1'
MIN_PROMOTE_CONFIDENCE=0.5

def read(p,default):
 try:return json.loads(Path(p).read_text(encoding='utf-8-sig'))
 except Exception:return default

def sha(p):
 p=Path(p); return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None

def promote(classification_path,mapping_path,expansion_path,output_path):
 classification=read(classification_path,{})
 mapping=read(mapping_path,{})
 expansion=read(expansion_path,{})
 maps=defaultdict(list)
 for m in mapping.get('mappings') or []:
  maps[(str(m.get('semantic_metric','')).lower(),str(m.get('resource_type','')).lower())].append(m)
 observations=defaultdict(list)
 for x in expansion.get('metrics') or []:
  for cid in x.get('control_ids') or []: observations[str(cid)].append(x)
 rows=[]
 for item in classification.get('items') or []:
  cid=str(item.get('control_id')); cls=item.get('classification'); rt=str(item.get('resource_type') or '').lower(); sm=str(item.get('template_metric') or '').lower()
  matched=maps.get((sm,rt),[]); obs=observations.get(cid,[]); states=Counter(str(o.get('state') or 'UNKNOWN') for o in obs)
  base={'control_id':cid,'service_pack':item.get('service_pack'),'title':item.get('title'),'semantic_metric':sm,'resource_type':rt or None,
        'compiler_classification':cls,'mapping_candidates':len(matched),'observation_states':dict(states),'review_state':'REVIEW_REQUIRED'}
  if cls=='ADVISOR_SEMANTIC':
   base.update(promotion_state='REDIRECTED',binding_type='advisor',reason='Optimization semantic belongs to Advisor/Cost evidence, not Azure Monitor native metrics.')
  elif cls=='NOT_APPLICABLE_METRIC':
   base.update(promotion_state='NOT_SUPPORTED',binding_type=None,reason='Metric template is not valid for this service pack. Applicability change requires separate catalogue review.')
  elif cls!='NATIVE_METRIC_CANDIDATE':
   base.update(promotion_state='REVIEW_REQUIRED',binding_type=None,reason='Compiler did not establish a native metric candidate.')
  else:
   eligible=[m for m in matched if str(m.get('state')).upper()=='MAPPED' and float(m.get('confidence') or 0)>=MIN_PROMOTE_CONFIDENCE and (m.get('azure_metric') or {}).get('name')]
   if len(eligible)==1:
    m=eligible[0]; am=m['azure_metric']; base.update(promotion_state='APPROVED_BINDING',binding_type='azure_monitor_native',azure_metric=am,
      mapping_confidence=m.get('confidence'),reason='Exact resource type plus discovered metric mapping passed the binding quality gate. No compliance threshold is approved.')
   elif len(eligible)>1:
    base.update(promotion_state='CONFLICT',binding_type=None,reason='Multiple eligible native metric bindings require review.')
   elif matched:
    base.update(promotion_state='REVIEW_REQUIRED',binding_type=None,reason='Mapping exists but state/confidence did not pass promotion gate.',mapping_evidence=matched)
   elif states and set(states)=={'NOT_SUPPORTED'}:
    base.update(promotion_state='NOT_SUPPORTED',binding_type=None,reason='All available expansion observations report metric not present in discovered definitions.')
   else:
    base.update(promotion_state='REVIEW_REQUIRED',binding_type=None,reason='No eligible discovered semantic mapping exists for this resource type.')
  rows.append(base)
 counts=Counter(r['promotion_state'] for r in rows)
 doc={'schema':SCHEMA,'release':RELEASE,'generated_at':datetime.now(timezone.utc).isoformat(),'records':len(rows),'promotion_counts':dict(sorted(counts.items())),
 'quality':{'duplicates':sorted(k for k,v in Counter(r['control_id'] for r in rows).items() if v>1),'approved_bindings':counts.get('APPROVED_BINDING',0),'thresholds_approved':0,'assessment_outcomes_changed':0,'reconciled':len(rows)==len(classification.get('items') or [])},
 'sources':{'classification':{'path':str(classification_path),'sha256':sha(classification_path)},'semantic_mapping':{'path':str(mapping_path),'sha256':sha(mapping_path)},'monitor_expansion':{'path':str(expansion_path),'sha256':sha(expansion_path)}},
 'guardrail':'APPROVED_BINDING approves metric identity only. It never approves a compliance threshold and cannot directly produce PASS, FAIL, or NOT_APPLICABLE.', 'bindings':rows}
 out=Path(output_path); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(doc,indent=2),encoding='utf-8'); return doc

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser(); p.add_argument('classification'); p.add_argument('mapping'); p.add_argument('expansion'); p.add_argument('output'); a=p.parse_args()
 d=promote(a.classification,a.mapping,a.expansion,a.output); print(json.dumps({'records':d['records'],'promotion_counts':d['promotion_counts'],'quality':d['quality']},indent=2))
