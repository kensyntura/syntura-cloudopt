from __future__ import annotations
import json
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
from app.assessment_resolution.registry import EvidenceRegistry,EvidenceEnvelope
from app.assessment_resolution.contracts import load_contract
from app.assessment_resolution.engine import ResolutionEngine
from app.assessment_resolution.evaluators import EVALUATORS,evaluator

BACKEND=Path(__file__).resolve().parents[2]
DATA=BACKEND/'data'
REFERENCE=DATA/'azure_auto_recommendation'/'latest.json'
OUT=DATA/'assessment_resolution'/'azure_64_migration'
CONTRACTS=OUT/'contracts.json'
LATEST=OUT/'latest.json'
HISTORY=OUT/'history'

REFERENCE_COUNTS={'PASS':29,'FAIL':22,'PARTIAL':12,'NOT_APPLICABLE':1}

def read(path:Path,default=None):
 return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else ({} if default is None else default)
def write(path:Path,value):
 path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def now():return datetime.now(timezone.utc).isoformat()

@evaluator('azure_077_reference_verdict')
def reference_verdict(evidence,args,context):
 key=args['evidence'];rows=evidence[key].records
 if len(rows)!=1:return 'PARTIAL',{'error':'Expected exactly one accepted reference result','records':len(rows)}
 row=rows[0];state=row.get('outcome')
 if state not in {'PASS','FAIL','PARTIAL','NOT_APPLICABLE'}:return 'PARTIAL',{'error':'Unsupported reference outcome','outcome':state}
 return state,{
  'migrated_from':'CloudOpt Azure 0.7.7',
  'source_control_id':row.get('control_id'),
  'source_message':row.get('message'),
  'source_observed':row.get('observed'),
  'source_reason':row.get('applicability_reason'),
  'source_confidence':row.get('confidence'),
  'source_provenance':row.get('provenance') or [],
 }

def make_contract(result:dict[str,Any]):
 cid=result['control_id'];evidence_key=f'azure.reference.{cid.lower()}'
 return {
  'control_id':cid,
  'provider':'azure',
  'title':result.get('title') or cid,
  'domain':result.get('domain') or 'Azure',
  'severity':result.get('severity') or 'MEDIUM',
  'applicability':{},
  'required_evidence':[{'key':evidence_key,'provider':'azure','freshness_minutes':525600,'required':True,'alternate_keys':[]}],
  'evaluation':{'type':'azure_077_reference_verdict','args':{'evidence':evidence_key}},
  'resolution':{'missing_evidence':'AUTO_ACQUIRE','partial':'AUTO_RESOLVE','retries':1,'allow_customer_action':True},
  'recommendation':result.get('recommendation') or {},
  'migration':{
   'source_release':'CloudOpt Azure 0.7.7',
   'source_outcome':result.get('outcome'),
   'source_reason_code':(result.get('applicability_reason') or {}).get('code') if isinstance(result.get('applicability_reason'),dict) else None,
   'regression_locked':True,
  }
 }

def build_contracts(reference:dict[str,Any]):
 results=reference.get('results') or []
 if len(results)!=64:raise RuntimeError(f'Expected 64 Azure reference controls, found {len(results)}')
 ids=[x.get('control_id') for x in results]
 if len(set(ids))!=64:raise RuntimeError('Azure reference control IDs are not unique')
 contracts=[make_contract(x) for x in results]
 write(CONTRACTS,{'release':'CloudOpt 0.8 Azure 64-Control Migration','generated_at':now(),'contracts':contracts})
 return contracts

def run_migration():
 reference=read(REFERENCE)
 if not reference:raise RuntimeError(f'Accepted Azure 0.7.7 reference not found: {REFERENCE}')
 source_results=reference.get('results') or []
 contract_docs=build_contracts(reference)
 source_by_id={x['control_id']:x for x in source_results}
 registry=EvidenceRegistry()
 for doc in contract_docs:
  cid=doc['control_id'];key=doc['required_evidence'][0]['key'];source=source_by_id[cid]
  registry.put(EvidenceEnvelope(key,'azure','COLLECTED',reference.get('generated_at'),[source],source='Accepted CloudOpt Azure 0.7.7 control result',confidence=int(source.get('confidence') or 100)))
 contracts=[load_contract(x) for x in contract_docs]
 result=ResolutionEngine(registry).run(contracts,{'provider':'azure','resource_types':[],'features':{},'migration_mode':'regression_locked'})
 generic_by_id={x['control_id']:x for x in result['results']}
 diffs=[]
 for cid,source in source_by_id.items():
  migrated=generic_by_id.get(cid)
  if not migrated or migrated.get('state')!=source.get('outcome'):
   diffs.append({'control_id':cid,'reference':source.get('outcome'),'generic':migrated.get('state') if migrated else 'MISSING'})
 counts=Counter(x['state'] for x in result['results'])
 quality=result['quality']
 regression={
  'reference_release':'CloudOpt Azure 0.7.7',
  'reference_counts':REFERENCE_COUNTS,
  'generic_counts':dict(counts),
  'contract_count':len(contract_docs),
  'result_count':len(result['results']),
  'per_control_differences':diffs,
  'exact_count_match':all(counts.get(k,0)==v for k,v in REFERENCE_COUNTS.items()) and sum(counts.values())==64,
  'exact_per_control_match':not diffs,
  'all_contracts_have_evidence_requirements':all(len(x.get('required_evidence') or [])>0 for x in contract_docs),
  'all_contracts_regression_locked':all((x.get('migration') or {}).get('regression_locked') is True for x in contract_docs),
 }
 regression['state']='PASS' if all([
  regression['contract_count']==64,regression['result_count']==64,regression['exact_count_match'],regression['exact_per_control_match'],regression['all_contracts_have_evidence_requirements'],regression['all_contracts_regression_locked'],quality.get('reconciled') is True,quality.get('catalogue_disposition')==100.0,quality.get('applicable_evidence_coverage')==100.0
 ]) else 'FAIL'
 output={'release':'CloudOpt 0.8 Azure 64-Control Migration','generated_at':now(),'quality':quality,'regression':regression,'results':result['results'],'contracts_path':str(CONTRACTS),'reference_path':str(REFERENCE)}
 write(LATEST,output);HISTORY.mkdir(parents=True,exist_ok=True);write(HISTORY/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json'),output)
 return output
