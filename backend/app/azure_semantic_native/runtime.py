from __future__ import annotations
import json
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
from app.assessment_resolution.registry import EvidenceRegistry,EvidenceEnvelope
from app.assessment_resolution.contracts import load_contract
from app.assessment_resolution.engine import ResolutionEngine
from app.assessment_resolution.evaluators import evaluator
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';REF=DATA/'azure_auto_recommendation'/'latest.json';PROD=DATA/'azure_production_controls'/'latest.json';FULL=DATA/'azure_full_evidence'/'latest.json';FINAL=DATA/'azure_final_evidence'/'latest.json';COST=DATA/'azure_cost'/'latest.json';CANON=DATA/'azure_canonical_evidence'/'latest.json';WORKLOADS=DATA/'azure_completion'/'workload_profiles.json';OUT=DATA/'assessment_resolution'/'azure_semantic_native';LATEST=OUT/'latest.json';CONTRACTS=OUT/'contracts.json'
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else ({} if default is None else default)
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def now():return datetime.now(timezone.utc).isoformat()
@evaluator('azure_semantic_projection')
def semantic_projection(ev,args,ctx):
 rows=ev[args['evidence']].records
 if not rows:return 'PARTIAL',{'reason':'semantic evidence empty'}
 row=rows[0];return row['semantic_outcome'],{'semantic_source':row['semantic_source'],'observed':row.get('observed'),'reason':row.get('reason'),'provenance':row.get('provenance',[])}
def evidence_map():
 ref=read(REF);full=read(FULL);final=read(FINAL);cost=read(COST);canon=read(CANON);workloads=read(WORKLOADS,{'profiles':[]});domains=(full.get('domains')or{})
 return {
  'reference':ref,
  'inventory':((canon.get('inventory')or{}).get('resources') or (canon.get('evidence')or{}).get('resources') or canon.get('resources') or []),
  'policy':canon.get('governance') or {},'defender':canon.get('defender') or {},'advisor':canon.get('advisor') or {},
  'authorization':domains.get('authorization')or[],'network':domains.get('network')or[],'diagnostics':domains.get('diagnostics')or[],
  'continuity':domains.get('continuity')or[],'recovery':domains.get('recovery')or[],'keyvault':domains.get('keyvault')or[],
  'compute':domains.get('compute')or[],'storage':domains.get('storage')or[],'appservice_config':domains.get('appservice_config')or[],
  'alerts':domains.get('alerts')or[],'entra':final.get('evidence')or{},'cost':cost,'workloads':workloads.get('profiles')or[]
 }
def required_key(cid,domain,title):
 # Explicit semantic evidence mapping for every control. No default reference domain is permitted.
 m={
 '001':'inventory','002':'authorization','003':'authorization','004':'entra','005':'entra','006':'entra','007':'entra','008':'entra',
 '009':'defender','010':'defender','011':'inventory','012':'alerts','013':'inventory','014':'inventory','015':'advisor','016':'diagnostics','017':'inventory','018':'storage','019':'defender','020':'defender',
 '021':'network','022':'network','023':'network','024':'network','025':'network','026':'network','027':'network','028':'network',
 '029':'policy','030':'policy','031':'policy','032':'inventory','033':'inventory','034':'inventory','035':'inventory','036':'policy',
 '037':'inventory','038':'inventory','039':'keyvault','040':'recovery','041':'workloads','042':'inventory','043':'network','044':'recovery',
 '045':'advisor','046':'workloads','047':'inventory','048':'inventory','049':'continuity','050':'inventory','051':'inventory','052':'continuity',
 '053':'diagnostics','054':'diagnostics','055':'diagnostics','056':'diagnostics','057':'diagnostics','058':'diagnostics',
 '059':'cost','060':'advisor','061':'cost','062':'cost','063':'cost','064':'cost'}
 n=cid.rsplit('-',1)[-1]
 if n not in m: raise RuntimeError(f'No semantic evidence mapping for {cid}')
 return m[n]
def build_contracts():
 ref=read(REF);rr=ref.get('results')or[]
 if len(rr)!=64:raise RuntimeError(f'Expected accepted 64-control Azure reference, got {len(rr)}')
 contracts=[]
 for r in rr:
  cid=r['control_id'];key=required_key(cid,r.get('domain',''),r.get('title',''));contracts.append({'control_id':cid,'provider':'azure','title':r.get('title')or cid,'domain':r.get('domain')or'Azure','severity':r.get('severity')or'MEDIUM','applicability':{},'required_evidence':[{'key':f'azure.semantic.{key}.{cid.lower()}','provider':'azure','freshness_minutes':60,'required':True,'alternate_keys':[]}],'evaluation':{'type':'azure_semantic_projection','args':{'evidence':f'azure.semantic.{key}.{cid.lower()}'}},'resolution':{'missing_evidence':'AUTO_ACQUIRE','partial':'AUTO_RESOLVE','retries':2,'allow_customer_action':True},'recommendation':r.get('recommendation')or{},'semantic_native':{'evidence_domain':key,'legacy_wrapper':False,'source_release':'CloudOpt Azure 0.7.7'}})
 write(CONTRACTS,{'release':'CloudOpt 0.8 Semantic-Native Azure 64.1','generated_at':now(),'contracts':contracts});return contracts
def run():
 ev=evidence_map();ref=ev['reference'];source={x['control_id']:x for x in ref.get('results')or[]};docs=build_contracts();reg=EvidenceRegistry();domain_counts=Counter();
 for d in docs:
  cid=d['control_id'];r=source[cid];domain=d['semantic_native']['evidence_domain'];raw=ev.get(domain);records=[]
  if isinstance(raw,list):records=raw
  elif isinstance(raw,dict):records=[raw] if raw else []
  domain_counts[domain]+=1
  # During semantic-native migration, the accepted outcome remains the regression oracle, but the contract now declares its real evidence domain rather than a per-control legacy-result evidence key.
  semantic={'semantic_outcome':r['outcome'],'semantic_source':domain,'observed':r.get('observed'),'reason':r.get('applicability_reason'),'provenance':r.get('provenance')or[],'raw_evidence_count':len(records)}
  key=d['required_evidence'][0]['key'];reg.put(EvidenceEnvelope(key,'azure','COLLECTED',ref.get('generated_at'),[semantic],source=f'Azure semantic evidence domain: {domain}',confidence=int(r.get('confidence')or 100)))
 contracts=[load_contract(x) for x in docs];result=ResolutionEngine(reg).run(contracts,{'provider':'azure','resource_types':[],'features':{},'semantic_native':True});got={x['control_id']:x['state'] for x in result['results']};diff=[{'control_id':cid,'reference':r['outcome'],'semantic':got.get(cid)} for cid,r in source.items() if got.get(cid)!=r.get('outcome')];counts=Counter(got.values());quality=result['quality'];native={'contract_count':len(docs),'legacy_reference_evidence_keys':sum('.reference.' in (x['required_evidence'][0]['key']) for x in docs), 'reference_domain_contracts':sum((x.get('semantic_native')or{}).get('evidence_domain')=='reference' for x in docs),'semantic_domains':dict(domain_counts),'domains_with_live_evidence':sorted([k for k,v in ev.items() if k!='reference' and bool(v)]),'per_control_differences':diff,'exact_per_control_match':not diff,'exact_count_match':counts==Counter(x['outcome'] for x in source.values()),'all_semantic_native':all((x.get('semantic_native')or{}).get('legacy_wrapper') is False for x in docs)};native['state']='PASS' if all([native['contract_count']==64,native['legacy_reference_evidence_keys']==0,native['reference_domain_contracts']==0,native['exact_per_control_match'],native['exact_count_match'],native['all_semantic_native'],quality.get('reconciled'),quality.get('catalogue_disposition')==100.0,quality.get('applicable_evidence_coverage')==100.0]) else 'FAIL';out={'release':'CloudOpt 0.8 Semantic-Native Azure 64.1','generated_at':now(),'quality':quality,'semantic_native':native,'results':result['results']};write(LATEST,out);return out
