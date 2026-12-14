from __future__ import annotations
import json
from datetime import datetime,timezone
from pathlib import Path
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel
router=APIRouter(prefix='/api/azure/network-native',tags=['azure-network-native'])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';CANON=DATA/'azure_canonical_evidence'/'latest.json';CLOSURE=DATA/'azure_evidence_closure'/'latest.json';LATEST=DATA/'azure_network_native'/'latest.json';RELEASE='CloudOpt Azure 1.0 Network Native Evidence + Deterministic Semantic Evaluation'
class Req(BaseModel):customer_id:str='syntura';environment_id:str='production'
def now():return datetime.now(timezone.utc).isoformat()
def read(p,d=None):
 if not p.exists():return {} if d is None else d
 return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def collect(req):
 c=read(CANON,{});resources=(c.get('inventory') or {}).get('resources') or []
 nets=[];nsg=[];pips=[];pes=[]
 for r in resources:
  t=str(r.get('type') or '').lower()
  if t=='microsoft.network/virtualnetworks':nets.append(r)
  elif t=='microsoft.network/networksecuritygroups':
   rules=((r.get('properties') or {}).get('securityRules') or [])+((r.get('properties') or {}).get('defaultSecurityRules') or [])
   nsg.append({'id':r.get('id'),'name':r.get('name'),'rules':rules})
  elif t=='microsoft.network/publicipaddresses':pips.append(r)
  elif t=='microsoft.network/privateendpoints':pes.append(r)
 risky=[]
 for g in nsg:
  for rule in g['rules']:
   p=rule.get('properties') or rule;access=str(p.get('access') or '').lower();direction=str(p.get('direction') or '').lower();src=str(p.get('sourceAddressPrefix') or '');ports=[str(p.get('destinationPortRange') or '')]+[str(x) for x in p.get('destinationPortRanges') or []]
   broad=src in {'*','0.0.0.0/0','Internet'} or src.lower()=='internet';admin=any(x in {'22','3389','*'} for x in ports)
   if access=='allow' and direction=='inbound' and broad and admin:risky.append({'nsg_id':g['id'],'rule_id':rule.get('id'),'rule_name':rule.get('name'),'source':src,'ports':ports,'access':p.get('access'),'direction':p.get('direction')})
 doc={'release':RELEASE,'customer_id':req.customer_id,'environment_id':req.environment_id,'collected_at':now(),'state':'COLLECTED','summary':{'vnets':len(nets),'nsgs':len(nsg),'public_ips':len(pips),'private_endpoints':len(pes),'broad_admin_inbound_rules':len(risky)},'vnets':nets,'nsgs':nsg,'public_ips':pips,'private_endpoints':pes,'broad_admin_inbound_rules':risky,'truth_guardrail':'Network findings use explicit inventory and NSG rules only. Generic secure-network claims remain PARTIAL unless a deterministic condition is present.'};write(LATEST,doc)
 closure=read(CLOSURE,{'domains':[]});domains=[x for x in closure.get('domains') or [] if str(x.get('name') or '').lower()!='network native'];domains.append({'name':'Network Native','state':'COLLECTED','records':len(nets)+len(nsg)+len(pips)+len(pes),'data':doc,'error':None,'collected_at':doc['collected_at']});closure['domains']=domains;closure['collected_at']=now();write(CLOSURE,closure);return doc
@router.post('/collect')
def api_collect(req:Req):return collect(req)
@router.get('/latest')
def latest():
 if not LATEST.exists():raise HTTPException(404,'No network-native collection exists.')
 return read(LATEST)
