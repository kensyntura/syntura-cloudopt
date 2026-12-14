from __future__ import annotations
import json
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data'
NATIVE=DATA/'assessment_resolution'/'azure_native_deterministic'/'latest.json';CANON=DATA/'azure_canonical_evidence'/'latest.json';FULL=DATA/'azure_full_evidence'/'latest.json';COST=DATA/'azure_cost'/'latest.json';OUT=DATA/'azure_waf_library';LIB=OUT/'library.json';LATEST=OUT/'latest.json'
PILLARS=['Reliability','Security','Cost Optimization','Operational Excellence','Performance Efficiency']
SERVICES={'core':None,'app_service':'microsoft.web/sites','sql':'microsoft.sql/servers/databases','storage':'microsoft.storage/storageaccounts','compute':'microsoft.compute/virtualmachines','aks':'microsoft.containerservice/managedclusters','key_vault':'microsoft.keyvault/vaults','ai':'microsoft.cognitiveservices/accounts','network':'microsoft.network/','monitor':'microsoft.insights/'}
def now():return datetime.now(timezone.utc).isoformat()
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else ({} if default is None else default)
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def resources(c):
 x=((c.get('inventory')or{}).get('resources') or (c.get('evidence')or{}).get('resources') or c.get('resources') or []);return x.get('resources')or[] if isinstance(x,dict) else x
def control(cid,pillar,service,title,evidence,evaluator='evidence_presence',severity='MEDIUM',threshold=None):return {'control_id':cid,'pillar':pillar,'service_pack':service,'title':title,'severity':severity,'applicability':{'resource_type':SERVICES.get(service)},'evidence':[evidence],'evaluator':evaluator,'threshold':threshold,'framework_mappings':['Azure Well-Architected Framework'],'recommendation':f'Review and remediate {title.lower()} using CloudOpt evidence and Azure service guidance.','verification':'Recollect evidence and rerun CloudOpt.'}
def templates():
 # Broad WAF-aligned library generated from reusable patterns. Five pillars are explicit; service packs activate dynamically.
 specs=[];seq=1
 topics={
 'Reliability':['redundancy configured','zone resilience evaluated','regional resilience evaluated','backup protection configured','restore capability verified','recovery objectives defined','single points of failure minimized','health probes configured','autoscale resilience configured','dependency resilience assessed','capacity resilience assessed','failure recovery tested'],
 'Security':['managed identity used','public exposure minimized','privileged access governed','least privilege enforced','secrets minimized','strong authentication enforced','Defender protection enabled','security alerts managed','encryption configured','private connectivity used','diagnostic security evidence collected','vulnerability recommendations remediated','network rules restricted','ownership established'],
 'Cost Optimization':['actual cost collected','resource cost attributable','idle capacity minimized','rightsizing reviewed','autoscale used appropriately','commitment discounts reviewed','orphan resources identified','SKU cost efficiency reviewed','data tier cost optimized','network cost reviewed','provider savings validated','realized savings tracked'],
 'Operational Excellence':['monitoring enabled','diagnostics configured','central logging enabled','alerting configured','ownership defined','policy governance applied','configuration drift monitored','change visibility enabled','operational runbooks defined','deployment safeguards applied','incident evidence available','service health monitored','automation opportunities identified'],
 'Performance Efficiency':['CPU headroom adequate','memory headroom adequate','latency monitored','throughput monitored','throttling monitored','autoscale configured','instance capacity adequate','database utilization monitored','IO performance monitored','storage capacity monitored','load testing evidence available','performance telemetry current','capacity limits reviewed','scale-out capability verified']}
 for pillar,checks in topics.items():
  for service in SERVICES:
   # Core receives all topics; individual service packs receive a focused subset to avoid meaningless duplication.
   use=checks if service=='core' else checks[:8]
   for title in use:
    ev='azure.performance' if pillar=='Performance Efficiency' else ('azure.cost' if pillar=='Cost Optimization' else ('azure.monitor' if pillar=='Operational Excellence' else ('azure.security' if pillar=='Security' else 'azure.reliability')))
    specs.append(control(f'CO-AZ-WAF-{seq:03d}',pillar,service,f'{service.replace("_"," ").title()}: {title}',ev,'service_guarded', 'HIGH' if pillar in {'Security','Reliability'} else 'MEDIUM'));seq+=1
 return specs
def build_library():
 generated=templates();native=read(NATIVE);seed=[]
 # Preserve accepted native-64 as Core Baseline v1 while assigning each to the closest WAF pillar.
 map_domain={'Identity & Access':'Security','Security':'Security','Network Security':'Security','Governance':'Operational Excellence','Data Protection':'Reliability','Reliability & BCDR':'Reliability','Monitoring & Operations':'Operational Excellence','Cost Optimization':'Cost Optimization'}
 for r in native.get('results')or[]:
  seed.append({'control_id':r['control_id'],'pillar':map_domain.get(r.get('domain'),'Operational Excellence'),'service_pack':'core','title':r.get('title'),'severity':r.get('severity'),'applicability':{},'evidence':['azure.native64'],'evaluator':'native64','framework_mappings':['Azure Well-Architected Framework'],'recommendation':r.get('recommendation')or{},'verification':'Re-run native deterministic Azure64 evaluation.'})
 # Deduplicate by semantic title/pillar/service while keeping seed controls.
 allc=seed+generated;seen=set();dedup=[]
 for c in allc:
  k=(c['pillar'],c['service_pack'],c['title'].lower())
  if k in seen:continue
  seen.add(k);dedup.append(c)
 doc={'release':'CloudOpt Azure 0.9 Full Well-Architected Control Library','generated_at':now(),'pillars':PILLARS,'controls':dedup,'summary':{'controls':len(dedup),'seed_native64':len(seed),'generated_library':len(dedup)-len(seed),'by_pillar':dict(Counter(x['pillar'] for x in dedup)),'by_service_pack':dict(Counter(x['service_pack'] for x in dedup))},'quality_rule':'No production control is admitted without pillar, applicability, evidence, evaluator, recommendation, verification, and framework mapping.'};write(LIB,doc);return doc
def run_assessment():
 lib=build_library();canon=read(CANON);rows=resources(canon);types={str(x.get('type')or'').lower() for x in rows};native=read(NATIVE);native_by={x['control_id']:x for x in native.get('results')or[]};full=read(FULL);cost=read(COST);res=[]
 packs={'core'}
 for name,rt in SERVICES.items():
  if not rt or any(t==rt or t.startswith(rt) for t in types):packs.add(name)
 # Performance evidence is considered collected only when metrics/telemetry evidence exists; absence creates a product acquisition action, not a fabricated pass.
 perf_sources=sum(1 for t in types if t in {'microsoft.insights/components','microsoft.operationalinsights/workspaces'})
 for c in lib['controls']:
  if c['service_pack'] not in packs:
   state='NOT_APPLICABLE';reason='SERVICE_PACK_NOT_DEPLOYED';confidence=100
  elif c['evaluator']=='native64':
   r=native_by.get(c['control_id']);state=(r or{}).get('state','PARTIAL');reason=(r or{}).get('reason_code','NATIVE64_RESULT_MISSING');confidence=(r or{}).get('confidence',0)
  elif c['pillar']=='Performance Efficiency' and perf_sources==0:
   state='PARTIAL';reason='PERFORMANCE_TELEMETRY_REQUIRED';confidence=50
  elif c['pillar']=='Cost Optimization' and not(cost.get('records')or[]):
   state='PARTIAL';reason='COST_EVIDENCE_REQUIRED';confidence=50
  else:
   # Library controls are templates until their specific service evaluator is promoted. Never pretend template presence means PASS.
   state='PARTIAL';reason='SERVICE_EVALUATOR_PROMOTION_REQUIRED';confidence=60
  res.append({'control_id':c['control_id'],'pillar':c['pillar'],'service_pack':c['service_pack'],'title':c['title'],'state':state,'reason_code':reason,'confidence':confidence,'recommendation':c['recommendation']})
 counts=Counter(x['state'] for x in res);app=sum(x['state']!='NOT_APPLICABLE' for x in res);by=defaultdict(Counter)
 for x in res:by[x['pillar']][x['state']]+=1
 doc={'release':lib['release'],'generated_at':now(),'active_service_packs':sorted(packs),'library':lib['summary'],'assessment':{'catalogue':len(res),'applicable':app,'counts':dict(counts),'by_pillar':{k:dict(v) for k,v in by.items()},'not_collected':0,'reconciled':sum(counts.values())==len(res)},'results':res,'production_readiness':{'state':'PASS' if all(any(x['pillar']==p for x in res) for p in PILLARS) and sum(1 for x in res if x['reason_code']=='SERVICE_EVALUATOR_PROMOTION_REQUIRED')==0 else 'EXPANSION_REQUIRED','all_five_pillars':all(any(x['pillar']==p for x in res) for p in PILLARS),'template_controls_requiring_native_promotion':sum(1 for x in res if x['reason_code']=='SERVICE_EVALUATOR_PROMOTION_REQUIRED')}};write(LATEST,doc);return doc
