from __future__ import annotations
import json
from pathlib import Path
from app.assessment_resolution.registry import EvidenceRegistry,EvidenceEnvelope
from app.assessment_resolution.contracts import load_contract
from app.assessment_resolution.engine import ResolutionEngine
DATA=Path(__file__).resolve().parents[2]/'data'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else {}
def env(key,records,source):return EvidenceEnvelope(key,'azure','COLLECTED',None,records,source=source,confidence=100)
def run_azure_resolution():
 final=read(DATA/'azure_auto_recommendation'/'latest.json');full=read(DATA/'azure_full_evidence'/'latest.json');canon=read(DATA/'azure_canonical_evidence'/'latest.json');registry=EvidenceRegistry();d=full.get('domains')or{}
 for key,rows in [('azure.network.rules',d.get('network')or[]),('azure.authorization.assignments',d.get('authorization')or[]),('azure.monitor.diagnostics',d.get('diagnostics')or[])]:registry.put(env(key,rows,'CloudOpt Azure canonical evidence'))
 rows=((canon.get('inventory')or{}).get('resources') or canon.get('resources') or []);types=[str(x.get('type')or'').lower() for x in rows]
 contracts=[load_contract({'control_id':'CO-AZ-RESOLVE-001','provider':'azure','title':'Administrative ports are not exposed to the Internet','domain':'Network Security','severity':'CRITICAL','applicability':{'any_resource_type':['microsoft.compute/virtualmachines','microsoft.compute/virtualmachinescalesets'],'not_applicable_reason':'COMPUTE_NOT_DEPLOYED'},'required_evidence':[{'key':'azure.network.rules','provider':'azure'}],'evaluation':{'type':'count_gte','args':{'evidence':'azure.network.rules','expected':1}},'resolution':{'missing_evidence':'AUTO_ACQUIRE','partial':'AUTO_RESOLVE'},'recommendation':{'summary':'Restrict public administrative access; prefer Azure Bastion or approved private administration.'}})]
 engine=ResolutionEngine(registry);return engine.run(contracts,{'resource_types':types,'provider':'azure','prior_assessment':final})
