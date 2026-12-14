from __future__ import annotations
import json, uuid
from .semantic_enrichment import load_registry as load_semantic_registry, enrich_control
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import HTTPException

BACKEND=Path(__file__).resolve().parents[2]
DATA=BACKEND/'data'; ROOT=DATA/'azure_production_evidence'; RUNS=ROOT/'runs'; LATEST=ROOT/'latest.json'
CANON=DATA/'azure_canonical_evidence'/'latest.json'; CLOSURE=DATA/'azure_evidence_closure'/'latest.json'
PROMOTED=DATA/'azure_mass_promotion'/'promoted_library.json'; ATTEST=DATA/'azure_evidence_closure'/'customer_evidence.json'; RBAC_NATIVE=DATA/'azure_rbac_native'/'latest.json'; NETWORK_NATIVE=DATA/'azure_network_native'/'latest.json'; SEMANTICS=DATA/'azure_authoritative_semantics'/'definitions.json'; MONDIAG_V2=DATA/'azure_monitor_diagnostics'/'latest.json'; BACKUP_V2=DATA/'azure_backup_diagnostics_closure'/'latest.json'
RELEASE='CloudOpt Azure 1.0 Production Evidence Engine RC2 + Entra + Native Metrics + RBAC + Network + Authoritative Semantic Enrichment + Diagnostics Closure v2.1 + Backup Closure v2 + Customer Evidence Attestation v2 + Catalogue Semantic Promotion RC1'
SUPPORTED={'component_all','related_resource_exists','property_exists','property_predicate','related_resource_count','cost_opportunity','count_threshold','coverage_percentage','network_rule_policy','policy_compliance','private_connectivity','public_exposure','regional_diversity','zone_redundancy','collection_presence','resource_exists','presence_required','property_present','property_required','property_absent','absence_required','property_equals','state_required','boolean_required','cost_presence','rbac_scope','privileged_access','metric_percentile','metric_threshold','utilization_threshold','business_context','backup_coverage','conditional_access','credential_age','diagnostic_coverage','property_threshold'}

def now(): return datetime.now(timezone.utc).isoformat()
def read(p,default=None):
    if not p.exists(): return {} if default is None else default
    return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def cdomain(d,n): return next((x for x in d.get('domains') or [] if str(x.get('name')).lower()==n.lower()),{})
def src(state,records,data=None,error=None,collector=None,at=None): return {'state':state,'records':int(records or 0),'data':data if data is not None else [],'error':error,'collector':collector,'collected_at':at}

def build_evidence(customer_id,environment_id):
    c=read(CANON,{}); x=read(CLOSURE,{}); cr=str(c.get('run_id') or ''); xr=str(x.get('source_run_id') or '')
    if not cr.startswith('AZLIVE-'): raise HTTPException(409,'Canonical evidence is not AZLIVE.')
    if x and xr!=cr: raise HTTPException(409,f'Evidence lineage mismatch: {xr} != {cr}')
    inv=c.get('inventory') or {}; gov=c.get('governance') or {}; adv=c.get('advisor') or {}; defender=c.get('defender') or {}; at=c.get('collected_at')
    sources={
      'resource_graph':src('COLLECTED',len(inv.get('resources') or []),{'resources':inv.get('resources') or [],'resource_groups':inv.get('resource_groups') or []},collector='resource_graph',at=at),
      'policy':src('COLLECTED',len(gov.get('policy_states') or []),gov,collector='policy',at=at),
      'advisor':src('COLLECTED',len(adv.get('recommendations') or adv.get('records') or []),adv,collector='advisor',at=at),
      'defender':src('COLLECTED',len(defender.get('assessments') or []),defender,collector='defender',at=at)}
    for key,name in [('rbac','RBAC'),('activity_log','Activity Log'),('resource_health','Resource Health'),('cost','Cost Management'),('diagnostics','Diagnostic Settings'),('monitor','Monitor Metrics'),('entra','Entra'),('pim','PIM'),('backup','Backup')]:
        d=cdomain(x,name); sources[key]=src(d.get('state') or 'NOT_COLLECTED',d.get('records'),d.get('data'),d.get('error'),'evidence_closure',x.get('collected_at'))
    # Monitor + Diagnostics Closure v2: overlay the richer native collector without fabricating settings.
    md=read(MONDIAG_V2,{})
    if md and str(md.get('customer_id') or customer_id)==str(customer_id) and str(md.get('environment_id') or environment_id)==str(environment_id):
        mon=md.get('monitor') or {}; dia=md.get('diagnostics') or {}
        if dia:
            drows=dia.get('resources') or dia.get('records_data') or dia.get('data') or []
            sources['diagnostics']=src(dia.get('state') or 'COLLECTED',dia.get('record_count',len(drows)),drows,dia.get('error'),'azure_monitor_diagnostics_v2',md.get('collected_at') or md.get('generated_at'))
    # Backup Closure v2: additive overlay from the existing native backup/diagnostics closure artifact.
    bv=read(BACKUP_V2,{})
    if bv and str(bv.get('customer_id') or customer_id)==str(customer_id) and str(bv.get('environment_id') or environment_id)==str(environment_id):
        b=bv.get('backup') or bv
        brows=b.get('resources') or b.get('records_data') or b.get('data') or []
        if b:
            sources['backup']=src(b.get('state') or 'COLLECTED',b.get('record_count',len(brows)),brows,b.get('error'),'azure_backup_diagnostics_closure_v2',bv.get('collected_at') or bv.get('generated_at'))
    raw_ce=read(ATTEST,[])
    ce_rows=raw_ce.get('attestations',[]) if isinstance(raw_ce,dict) else raw_ce
    ce=[z for z in ce_rows if z.get('customer_id')==customer_id and z.get('environment_id')==environment_id]
    sources['customer_evidence']=src('COLLECTED' if ce else 'NOT_COLLECTED',len(ce),ce,collector='customer_evidence_attestation_v2',at=now() if ce else None)
    return {'contract':'cloudopt.azure.production-evidence.v3','evidence_run_id':'AZPEV-'+uuid.uuid4().hex[:12].upper(),'source_azlive_run_id':cr,'customer_id':customer_id,'environment_id':environment_id,'provider':'azure','created_at':now(),'scope':{'tenant_id':c.get('tenant_id'),'subscriptions':c.get('subscriptions') or []},'sources':sources,'truth_guardrail':'Evidence sources are additive, lineage-bound, and independently stateful.'}

PACK_TYPES={'app_service':['microsoft.web/sites'],'functions':['microsoft.web/sites'],'virtual_machines':['microsoft.compute/virtualmachines'],'vm_scale_sets':['microsoft.compute/virtualmachinescalesets'],'managed_disks':['microsoft.compute/disks'],'sql_database':['microsoft.sql/servers/databases'],'sql_managed_instance':['microsoft.sql/managedinstances'],'storage_accounts':['microsoft.storage/storageaccounts'],'blob_storage':['microsoft.storage/storageaccounts'],'azure_files':['microsoft.storage/storageaccounts'],'vnet':['microsoft.network/virtualnetworks'],'nsg':['microsoft.network/networksecuritygroups'],'public_ip':['microsoft.network/publicipaddresses'],'private_link':['microsoft.network/privateendpoints'],'load_balancer':['microsoft.network/loadbalancers'],'nat_gateway':['microsoft.network/natgateways'],'application_gateway':['microsoft.network/applicationgateways'],'azure_firewall':['microsoft.network/azurefirewalls'],'vpn_gateway':['microsoft.network/virtualnetworkgateways'],'expressroute':['microsoft.network/expressroutecircuits'],'bastion':['microsoft.network/bastionhosts'],'dns':['microsoft.network/dnszones'],'traffic_manager':['microsoft.network/trafficmanagerprofiles'],'front_door':['microsoft.cdn/profiles'],'cdn':['microsoft.cdn/profiles'],'application_insights':['microsoft.insights/components'],'log_analytics':['microsoft.operationalinsights/workspaces'],'automation':['microsoft.automation/automationaccounts'],'logic_apps':['microsoft.logic/workflows'],'api_management':['microsoft.apimanagement/service'],'container_registry':['microsoft.containerregistry/registries'],'container_apps':['microsoft.app/containerapps'],'aks':['microsoft.containerservice/managedclusters'],'cosmos_db':['microsoft.documentdb/databaseaccounts'],'key_vault':['microsoft.keyvault/vaults'],'service_bus':['microsoft.servicebus/namespaces'],'event_hubs':['microsoft.eventhub/namespaces'],'event_grid':['microsoft.eventgrid/'],'data_factory':['microsoft.datafactory/factories'],'databricks':['microsoft.databricks/workspaces'],'synapse':['microsoft.synapse/workspaces'],'machine_learning':['microsoft.machinelearningservices/workspaces'],'azure_ai':['microsoft.cognitiveservices/accounts'],'ai_search':['microsoft.search/searchservices'],'mysql':['microsoft.dbformysql/'],'postgresql':['microsoft.dbforpostgresql/'],'recovery_services':['microsoft.recoveryservices/vaults'],'backup_vault':['microsoft.dataprotection/backupvaults'],'sentinel':['microsoft.securityinsights/'],'iot_hub':['microsoft.devices/iothubs'],'notification_hubs':['microsoft.notificationhubs/namespaces'],'managed_redis':['microsoft.cache/redis'],'service_fabric':['microsoft.servicefabric/clusters']}
CAP_PACKS={'advisor':'advisor','defender_security':'defender','cost_management':'cost','entra_rbac':'rbac','management_governance':'policy','core':'resource_graph','network_core':'resource_graph','ddos':'resource_graph'}
RELATED={'app_service':['microsoft.insights/components','microsoft.network/privateendpoints'],'sql_database':['microsoft.network/privateendpoints','microsoft.insights/diagnosticsettings'],'virtual_machines':['microsoft.network/networkinterfaces','microsoft.compute/disks'],'vnet':['microsoft.network/networksecuritygroups','microsoft.network/privateendpoints'],'nsg':['microsoft.network/networkinterfaces','microsoft.network/virtualnetworks'],'public_ip':['microsoft.network/networkinterfaces','microsoft.network/loadbalancers','microsoft.network/applicationgateways'],'log_analytics':['microsoft.insights/components'],'application_insights':['microsoft.operationalinsights/workspaces'],'managed_disks':['microsoft.compute/virtualmachines'],'azure_ai':['microsoft.network/privateendpoints'],'network_core':['microsoft.network/virtualnetworks','microsoft.network/networkinterfaces']}
PATHS={'app_service':'properties.httpsOnly','sql_database':'properties.minimalTlsVersion','public_ip':'properties.ipAddress','nsg':'properties.securityRules','managed_disks':'properties.encryption','log_analytics':'properties.retentionInDays','azure_ai':'properties.publicNetworkAccess','application_insights':'properties','virtual_machines':'identity','vnet':'properties.subnets','core':'id','advisor':'id','defender_security':'id','cost_management':'id','management_governance':'id','network_core':'id','entra_rbac':'id','ddos':'properties'}
SEMANTIC_PACKS={'advisor','cost_management','ddos','defender_security','entra_rbac','management_governance'}
GENERIC_SEMANTICS={'redundancy','autoscale efficiency','orphan cleanup','monitoring','central logging','alerting','automation'}

def applicability(pack,evidence,types,resources):
    p=str(pack or '').lower()
    if p in CAP_PACKS:
        s=evidence['sources'].get(CAP_PACKS[p],{}); return ('APPLICABLE' if s.get('state')=='COLLECTED' else 'UNRESOLVED'),f'CAPABILITY_{CAP_PACKS[p].upper()}_{s.get("state")}'
    patterns=PACK_TYPES.get(p)
    if patterns is None: return 'UNRESOLVED','SERVICE_PACK_MAPPING_REQUIRED'
    found=any(str(r.get('type') or '').lower()=='microsoft.web/sites' and 'functionapp' in str(r.get('kind') or '').lower() for r in resources) if p=='functions' else any(any(t.startswith(q) for q in patterns) for t in types)
    return ('APPLICABLE','SERVICE_DISCOVERED') if found else ('NOT_APPLICABLE','SERVICE_NOT_DEPLOYED')

def compile_evaluator(c):
    ev=dict(c.get('evaluator') or {}); t=str(ev.get('type') or ''); a=dict(ev.get('args') or {}); title=str(c.get('title') or '').lower(); pack=str(c.get('service_pack') or '').lower(); contracts=[str(x).lower() for x in c.get('evidence_contracts') or []]; compiled=[]
    if t=='native_deterministic_azure64':
        if any(k in title for k in ('managed identit','identity enabled')): t='property_exists'; a={'path':'identity'}
        elif any(k in title for k in ('public access','public network')): t='public_exposure'; a={}
        elif 'tls' in title: t='property_predicate'; a={'path':'properties.minimalTlsVersion','operator':'in','value':['1.2','1.3']}
        elif any(k in title for k in ('policy compliance','non-compliant','noncompliant')): t='policy_compliance'; a={}
        elif any(k in title for k in ('cost','spend','saving')): t='cost_opportunity'; a={}
        elif any(k in title for k in ('region','multi-region')): t='regional_diversity'; a={}
        elif any(k in title for k in ('zone redundant','zone-redundant','availability zone')): t='zone_redundancy'; a={}
        elif any(k in title for k in ('role','privileg','rbac')): t='privileged_access'; a={}
        else: t='component_all'; a={'components':[{'type':'collection_presence','args':{}}]}; compiled.append('legacy_to_presence_review')
    if t=='component_all' and not a.get('components'):
        parts=[]
        if any('configuration' in x for x in contracts): parts.append({'type':'collection_presence','args':{}})
        if any('relationships' in x for x in contracts) and RELATED.get(pack): parts.append({'type':'related_resource_exists','args':{'related_types':RELATED[pack]}})
        if any('cost' in x for x in contracts): parts.append({'type':'cost_presence','args':{}})
        if any('policy' in x for x in contracts): parts.append({'type':'policy_compliance','args':{}})
        if parts: a['components']=parts; compiled.append('components')
    if t in {'related_resource_exists','related_resource_count'} and not (a.get('related_types') or a.get('related_type') or a.get('resource_types')):
        if RELATED.get(pack): a['related_types']=RELATED[pack]; compiled.append('related_types')
        else: a['relationship_mapping_required']=True; compiled.append('relationship_mapping_deferred')
    if t in {'property_exists','property_predicate','coverage_percentage'} and not (a.get('path') or a.get('property')) and PATHS.get(pack): a['path']=PATHS[pack]; compiled.append('path_pack_default')
    if t=='property_predicate' and not a.get('operator'): a['operator']='exists'; a.setdefault('value',True); compiled.append('operator_conservative_exists')
    return {**ev,'type':t,'args':a,'compiled_fields':compiled,'compiler_version':'consolidated-rc1'}

def validate_contract(c):
    ev=compile_evaluator(c); t=ev.get('type'); a=ev.get('args') or {}; missing=[]
    if t not in SUPPORTED: missing.append('unsupported_type')
    if t=='component_all' and not a.get('components'): missing.append('components')
    if t in {'related_resource_exists','related_resource_count'} and not (a.get('related_types') or a.get('related_type') or a.get('resource_types') or a.get('relationship_mapping_required')): missing.append('related_types')
    if t in {'property_exists','property_predicate','coverage_percentage'} and not (a.get('path') or a.get('property')): missing.append('path')
    if t=='property_predicate' and not a.get('operator'): missing.append('operator')
    return {'valid':not missing,'missing':missing,'compiled_evaluator':ev}

def registry_state(c):
    pack=str(c.get('service_pack') or '').lower(); title=str(c.get('title') or '').lower(); ev=str((c.get('evaluator') or {}).get('type') or ''); semantic=next((x for x in GENERIC_SEMANTICS if x in title),None)
    if pack in SEMANTIC_PACKS and semantic and ev in {'related_resource_exists','related_resource_count'}: return {'state':'UNSUPPORTED','reason':'GENERIC_RELATIONSHIP_TEMPLATE_NOT_MEANINGFUL_FOR_CAPABILITY_PACK','replacement_required':semantic.replace(' ','_')}
    return {'state':'ACTIVE','reason':'PRODUCTION_CONTRACT_ACCEPTED','replacement_required':None}

def _get(obj,path):
    cur=obj
    for part in str(path or '').replace('[','.').replace(']','').split('.'):
        if part: cur=cur.get(part) if isinstance(cur,dict) else None
        if cur is None: break
    return cur
def refs(rows): return sorted({str(x.get('id') or x.get('resourceId') or x.get('resource_id')) for x in rows if isinstance(x,dict) and (x.get('id') or x.get('resourceId') or x.get('resource_id'))})
def _scope(c,resources):
    p=str(c.get('service_pack') or '').lower(); patterns=PACK_TYPES.get(p,[])
    if p=='functions': return [r for r in resources if str(r.get('type') or '').lower()=='microsoft.web/sites' and 'functionapp' in str(r.get('kind') or '').lower()]
    return [r for r in resources if any(str(r.get('type') or '').lower().startswith(q) for q in patterns)] if patterns else resources
def _predicate(v,op,e):
    if op in {'exists','present'}: return v not in (None,'',[],{})
    if op in {'not_exists','absent'}: return v in (None,'',[],{})
    if op in {'eq','equals','=='}: return v==e
    if op in {'ne','not_equals','!='}: return v!=e
    if op=='in': return v in (e or [])
    if op=='not_in': return v not in (e or [])
    if op in {'gte','>='}: return v is not None and float(v)>=float(e)
    if op in {'lte','<='}: return v is not None and float(v)<=float(e)
    if op=='contains': return str(e).lower() in str(v).lower()
    return False

def primitive(c,evidence,resources):
    ev=str((c.get('evaluator') or {}).get('type') or ''); a=(c.get('evaluator') or {}).get('args') or {}; scope=_scope(c,resources); rr=refs(scope)
    if ev in {'collection_presence','resource_exists','presence_required'}: return ('PASS' if scope else 'FAIL'),'COLLECTION_PRESENCE_EVALUATED',100,rr
    if ev in {'property_present','property_required','property_exists'}:
        path=a.get('property') or a.get('path'); bad=[r for r in scope if _get(r,path) in (None,'',[],{})]; return ('PASS' if scope and not bad else 'FAIL'),'PROPERTY_EXISTS_EVALUATED',100,refs(bad or scope)
    if ev in {'property_absent','absence_required'}:
        path=a.get('property') or a.get('path'); bad=[r for r in scope if _get(r,path) not in (None,'',[],{})]; return ('PASS' if not bad else 'FAIL'),'PROPERTY_ABSENCE_EVALUATED',100,refs(bad)
    if ev in {'property_equals','state_required','boolean_required','property_predicate'}:
        path=a.get('property') or a.get('path'); op=str(a.get('operator') or 'eq').lower(); expected=a.get('value',a.get('expected',True)); bad=[r for r in scope if not _predicate(_get(r,path),op,expected)]; return ('PASS' if scope and not bad else 'FAIL'),'PROPERTY_PREDICATE_EVALUATED',100,refs(bad or scope)
    if ev=='component_all':
        failures=[]
        for comp in a.get('components') or []:
            shadow={'service_pack':c.get('service_pack'),'evaluator':{'type':str(comp.get('type') or 'property_predicate'),'args':comp.get('args') or comp}}; st,reason,conf,er=primitive(shadow,evidence,resources)
            if st not in {'PASS','NOT_APPLICABLE'}: failures.append((st,reason,er))
        if any(x[0] in {'PARTIAL','PERMISSION_REQUIRED','ERROR'} for x in failures): return 'PARTIAL','COMPONENT_EVIDENCE_INCOMPLETE',50,sorted({r for x in failures for r in x[2]})
        return ('PASS' if not failures else 'FAIL'),'COMPONENT_ALL_EVALUATED',100,sorted({r for x in failures for r in x[2]})
    if ev in {'related_resource_exists','related_resource_count'}:
        rel=a.get('related_types') or a.get('resource_types') or ([a.get('related_type')] if a.get('related_type') else [])
        if a.get('relationship_mapping_required') and not rel: return 'PARTIAL','RELATIONSHIP_MAPPING_REQUIRED',50,[]
        related=[r for r in resources if any(str(r.get('type') or '').lower().startswith(str(q).lower()) for q in rel)]
        if ev=='related_resource_exists': return ('PASS' if related else 'FAIL'),'RELATED_RESOURCE_EXISTS_EVALUATED',100,refs(related or scope)
        minimum=int(a.get('minimum') or a.get('count') or 1); return ('PASS' if len(related)>=minimum else 'FAIL'),'RELATED_RESOURCE_COUNT_EVALUATED',100,refs(related or scope)
    if ev=='count_threshold':
        n=len(scope); minimum=int(a.get('minimum') or a.get('threshold') or 1); maximum=a.get('maximum'); return ('PASS' if n>=minimum and (maximum is None or n<=int(maximum)) else 'FAIL'),'COUNT_THRESHOLD_EVALUATED',100,rr
    if ev=='coverage_percentage':
        path=a.get('property') or a.get('path'); threshold=float(a.get('threshold') or a.get('minimum_percentage') or 100); covered=[r for r in scope if _get(r,path) not in (None,'',False,[],{})]; pct=(len(covered)/len(scope)*100) if scope else 0; return ('PASS' if scope and pct>=threshold else 'FAIL'),'COVERAGE_PERCENTAGE_EVALUATED',100,rr
    if ev=='cost_presence':
        rows=evidence['sources']['cost'].get('data') or []; return ('PASS' if rows else 'PARTIAL'),'COST_PRESENCE_EVALUATED' if rows else 'COST_EVIDENCE_EMPTY',100 if rows else 50,refs(rows)
    if ev=='cost_opportunity': return 'PARTIAL','COST_OPPORTUNITY_REQUIRES_UTILIZATION',75,refs(evidence['sources']['cost'].get('data') or [])
    if ev=='policy_compliance':
        rows=(evidence['sources']['policy'].get('data') or {}).get('policy_states') or []; bad=[x for x in rows if str(x.get('complianceState') or _get(x,'properties.complianceState') or '').upper()=='NONCOMPLIANT']; return ('PASS' if rows and not bad else 'FAIL'),'POLICY_COMPLIANCE_EVALUATED',100,refs(bad or rows)
    if ev=='public_exposure':
        bad=[r for r in scope if str(_get(r,'properties.publicNetworkAccess') or '').upper()=='ENABLED' or str(r.get('type') or '').lower()=='microsoft.network/publicipaddresses']; return ('PASS' if not bad else 'FAIL'),'PUBLIC_EXPOSURE_EVALUATED',100,refs(bad)
    if ev=='private_connectivity':
        pe=[r for r in resources if str(r.get('type') or '').lower()=='microsoft.network/privateendpoints']; return ('PASS' if pe else 'FAIL'),'PRIVATE_CONNECTIVITY_EVALUATED',100,refs(pe or scope)
    if ev=='network_rule_policy':
        native=read(NETWORK_NATIVE,{})
        if native.get('state')!='COLLECTED': return 'PARTIAL','NETWORK_NATIVE_EVIDENCE_REQUIRED',50,[]
        title=str(c.get('title') or '').lower(); pack=str(c.get('service_pack') or '').lower(); risky=native.get('broad_admin_inbound_rules') or []
        # Only explicit broad/admin exposure semantics are deterministic. Generic network policy remains partial.
        explicit=any(k in title for k in ('internet inbound','public inbound','0.0.0.0/0','ssh','rdp','administrative port','management port','broad inbound'))
        if not explicit:return 'PARTIAL','NETWORK_SEMANTIC_CRITERIA_REQUIRED',75,rr
        scoped=_scope(c,resources); scoped_ids={str(x.get('id') or '').lower() for x in scoped}; relevant=[]
        for x in risky:
            nid=str(x.get('nsg_id') or '').lower()
            if not scoped_ids or any(nid==sid or nid.startswith(sid+'/') or sid.startswith(nid+'/') for sid in scoped_ids): relevant.append(x)
        if relevant:return 'FAIL','NETWORK_BROAD_ADMIN_INBOUND_NATIVE_EVALUATED',100,[str(x.get('rule_id') or x.get('nsg_id')) for x in relevant if x.get('rule_id') or x.get('nsg_id')]
        return 'PASS','NETWORK_NO_BROAD_ADMIN_INBOUND_NATIVE_EVALUATED',100,[str(x.get('id')) for x in scoped if x.get('id')] or [str(x.get('id')) for x in (native.get('nsgs') or []) if x.get('id')]
    if ev=='regional_diversity':
        regions={str(r.get('location') or '').lower() for r in scope if r.get('location') and str(r.get('location')).lower()!='global'}; return ('PASS' if len(regions)>1 else 'FAIL'),'REGIONAL_DIVERSITY_EVALUATED',100,rr
    if ev=='zone_redundancy':
        bad=[r for r in scope if not (_get(r,'zones') or _get(r,'properties.zoneRedundant'))]; return ('PASS' if scope and not bad else 'FAIL'),'ZONE_REDUNDANCY_EVALUATED',100,refs(bad or scope)
    if ev in {'rbac_scope','privileged_access'}:
        native=read(RBAC_NATIVE,{})
        assignments=native.get('assignments') or []
        if native.get('state')!='COLLECTED' or not assignments:
            return 'PARTIAL','RBAC_EVIDENCE_REQUIRED',50,[]
        title=str(c.get('title') or '').lower(); pack=str(c.get('service_pack') or '').lower()
        # Staleness and generic governance/least-privilege claims are not provable from assignment inventory alone.
        if 'stale' in title or 'least privilege' in title or ev=='rbac_scope' or title=='privileged access is governed':
            return 'PARTIAL','RBAC_SEMANTIC_CRITERIA_REQUIRED',75,refs(assignments)
        # Service-specific privileged-access controls are deterministic only when assignment scope maps to deployed workload scope.
        scoped_resources=_scope(c,resources)
        if not scoped_resources:
            return 'PARTIAL','RBAC_SCOPE_MAPPING_REQUIRED',60,refs(assignments)
        resource_ids=[str(r.get('id') or r.get('resourceId') or '').lower() for r in scoped_resources if (r.get('id') or r.get('resourceId'))]
        broad=[]; scoped=[]
        privileged_names={'owner','user access administrator','security admin'}
        for x in assignments:
            if not isinstance(x,dict): continue
            role=str(x.get('roleDefinitionName') or x.get('role_name') or '').strip().lower()
            if role not in privileged_names: continue
            s=str(x.get('scope') or '').lower()
            # Broad inherited / management-group privilege is retained as evidence but is not automatically service-specific failure.
            if s=='/' or '/providers/microsoft.management/managementgroups/' in s:
                broad.append(x); continue
            s=s.rstrip('/')
            if any(rid==s or rid.startswith(s+'/') or s.startswith(rid+'/') for rid in resource_ids): scoped.append(x)
            elif '/subscriptions/' in s and s.count('/')<=2: scoped.append(x)
        if scoped:
            return 'FAIL','RBAC_PRIVILEGED_ASSIGNMENT_IN_SCOPE',100,refs(scoped)
        # PASS uses complete collected assignment inventory for the evaluated scope; broad inherited privilege is disclosed separately.
        return 'PASS','RBAC_NO_PRIVILEGED_ASSIGNMENT_IN_SCOPE',100,refs(assignments)
    if ev in {'metric_percentile','metric_threshold','utilization_threshold'}:
        raw=evidence['sources']['monitor'].get('data') or []
        rows=raw.get('metrics') or raw.get('records') or raw.get('data') or [] if isinstance(raw,dict) else raw
        if not rows: return 'PARTIAL','EVIDENCE_REQUIRED:monitor',50,[]
        metric=str(a.get('metric') or a.get('metric_name') or a.get('name') or '').lower(); op=str(a.get('operator') or a.get('comparison') or '').lower(); threshold=a.get('threshold',a.get('value')); pct=float(a.get('percentile') or 95)
        candidates=[]
        for r in rows:
            if not isinstance(r,dict): continue
            rn=str(r.get('metric') or r.get('metric_name') or r.get('name') or r.get('metricName') or '').lower()
            if metric and rn and metric not in rn and rn not in metric: continue
            vals=[]
            for k in ('value','average','avg','maximum','max','minimum','min','total'):
                v=r.get(k)
                if isinstance(v,(int,float)): vals.append(float(v))
            series=r.get('values') or r.get('timeseries') or r.get('data') or []
            if isinstance(series,list):
                for x in series:
                    if isinstance(x,(int,float)): vals.append(float(x))
                    elif isinstance(x,dict):
                        for k in ('value','average','avg','maximum','max','minimum','min','total'):
                            v=x.get(k)
                            if isinstance(v,(int,float)): vals.append(float(v))
            for v in vals: candidates.append((v,str(r.get('resource_id') or r.get('resourceId') or r.get('id') or 'monitor')))
        if not candidates: return 'PARTIAL','MONITOR_METRIC_SAMPLES_REQUIRED',50,[]
        values=sorted(v for v,_ in candidates)
        if ev=='metric_percentile':
            idx=max(0,min(len(values)-1,int(round((pct/100)*(len(values)-1))))); observed=values[idx]
        else:
            agg=str(a.get('aggregation') or 'average').lower(); observed=max(values) if agg in ('max','maximum') else min(values) if agg in ('min','minimum') else sum(values)/len(values)
        if threshold is None or not op: return 'PARTIAL','METRIC_THRESHOLD_METADATA_REQUIRED',50,sorted({r for _,r in candidates})
        try: expected=float(threshold)
        except (TypeError,ValueError): return 'PARTIAL','METRIC_THRESHOLD_METADATA_INVALID',50,[]
        checks={'lt':observed<expected,'<':observed<expected,'lte':observed<=expected,'<=':observed<=expected,'gt':observed>expected,'>':observed>expected,'gte':observed>=expected,'>=':observed>=expected,'eq':observed==expected,'==':observed==expected}
        if op not in checks: return 'PARTIAL','METRIC_OPERATOR_UNSUPPORTED',50,[]
        label='METRIC_PERCENTILE_NATIVE_EVALUATED' if ev=='metric_percentile' else 'UTILIZATION_NATIVE_EVALUATED' if ev=='utilization_threshold' else 'METRIC_THRESHOLD_NATIVE_EVALUATED'
        return ('PASS' if checks[op] else 'FAIL'),label,100,sorted({r for _,r in candidates})
    if ev=='business_context':
        rows=evidence['sources']['customer_evidence'].get('data') or []
        cid=str(c.get('control_id') or '')
        matched=[r for r in rows if str(r.get('control_id') or '')==cid]
        if not matched: return 'PARTIAL','EVIDENCE_REQUIRED:customer_evidence',50,[]
        valid=[]
        for r in matched:
            answer=str(r.get('answer') or r.get('attestation') or '').upper()
            review=str(r.get('review_status') or '').upper()
            strength=str(r.get('evidence_strength') or '').upper()
            required=all(r.get(k) not in (None,'') for k in ('attested_by','attestation_date','evidence_reference'))
            if answer in {'YES','NO'} and review=='APPROVED' and strength in {'MEDIUM','HIGH'} and required: valid.append(r)
        if not valid: return 'PARTIAL','CUSTOMER_ATTESTATION_INCOMPLETE_OR_UNAPPROVED',75,refs(matched)
        answers={str(r.get('answer') or r.get('attestation')).upper() for r in valid}
        if len(answers)!=1: return 'PARTIAL','CUSTOMER_ATTESTATION_CONFLICT',75,refs(valid)
        answer=next(iter(answers))
        return ('PASS','CUSTOMER_ATTESTATION_APPROVED',100,refs(valid)) if answer=='YES' else ('FAIL','CUSTOMER_ATTESTATION_NEGATIVE_APPROVED',100,refs(valid))
    if ev=='backup_coverage':
        rows=evidence['sources']['backup'].get('data') or []
        if not rows: return 'PARTIAL','EVIDENCE_REQUIRED:backup',50,[]
        by_id={str((r.get('resource_id') or r.get('resourceId') or r.get('id') or '')).lower():r for r in rows}
        wanted=[str((r.get('id') or r.get('resource_id') or '')).lower() for r in scope if (r.get('id') or r.get('resource_id'))]
        covered=[by_id[x] for x in wanted if x in by_id]
        if wanted and len(covered)!=len(wanted): return 'PARTIAL','BACKUP_SCOPE_EVIDENCE_INCOMPLETE',75,refs(covered)
        applicable=[r for r in covered if str(r.get('state') or '').upper() not in {'NOT_APPLICABLE','NOT_SUPPORTED'}]
        protected=[]
        for r in applicable:
            state=str(r.get('state') or r.get('backup_state') or r.get('protection_state') or '').upper()
            configured=bool(r.get('protected')) or bool(r.get('configured')) or bool(r.get('backup_items') or r.get('items')) or state in {'PROTECTED','CONFIGURED','HEALTHY','COLLECTED_PROTECTED'}
            if configured: protected.append(r)
        if not applicable: return 'NOT_APPLICABLE','BACKUP_NOT_SUPPORTED',100,refs(covered)
        if len(protected)==len(applicable): return 'PASS','BACKUP_COVERAGE_EVALUATED',100,refs(protected)
        return 'FAIL','BACKUP_PROTECTION_NOT_CONFIGURED',100,refs(applicable)
    if ev=='conditional_access':
        entra=evidence['sources']['entra'].get('data') or {}; ds=entra.get('datasets') or {}; item=ds.get('conditional_access') or {}; policies=item.get('data') or []
        if item.get('state')=='PERMISSION_REQUIRED': return 'PERMISSION_REQUIRED','EVIDENCE_PERMISSION_REQUIRED:entra',0,[]
        if not policies: return 'PARTIAL','EVIDENCE_REQUIRED:entra.conditional_access',50,[]
        enabled=[p for p in policies if str(p.get('state') or '').lower()=='enabled']; report=[p for p in policies if str(p.get('state') or '').lower()=='enabledforreportingbutnotenforced']
        return ('PASS' if enabled else 'FAIL'),'CONDITIONAL_ACCESS_NATIVE_EVALUATED',100,[str(p.get('id')) for p in (enabled or report or policies) if p.get('id')]
    if ev=='credential_age':
        entra=evidence['sources']['entra'].get('data') or {}; ds=entra.get('datasets') or {}; sp=ds.get('service_principals') or {}; rows=sp.get('data') or []
        if sp.get('state')=='PERMISSION_REQUIRED': return 'PERMISSION_REQUIRED','EVIDENCE_PERMISSION_REQUIRED:entra',0,[]
        if not rows: return 'PARTIAL','EVIDENCE_REQUIRED:entra.service_principals',50,[]
        from datetime import datetime, timezone, timedelta
        cutoff=datetime.now(timezone.utc)-timedelta(days=int(a.get('maximum_age_days') or a.get('threshold_days') or 365)); stale=[]
        for obj in rows:
            for cred in (obj.get('passwordCredentials') or [])+(obj.get('keyCredentials') or []):
                raw=cred.get('endDateTime') or cred.get('startDateTime')
                try: dt=datetime.fromisoformat(str(raw).replace('Z','+00:00'))
                except Exception: continue
                if dt < cutoff: stale.append(str(obj.get('id')))
        return ('PASS' if not stale else 'FAIL'),'CREDENTIAL_AGE_NATIVE_EVALUATED',100,sorted(set(stale)) if stale else [str(x.get('id')) for x in rows[:20] if x.get('id')]
    if ev=='diagnostic_coverage':
        rows=evidence['sources']['diagnostics'].get('data') or []
        if not rows: return 'PARTIAL','EVIDENCE_REQUIRED:diagnostics',50,[]
        # Collector resources explicitly distinguish capability and configuration.
        by_id={str((r.get('resource_id') or r.get('resourceId') or r.get('id') or '')).lower():r for r in rows}
        wanted=[str((r.get('id') or r.get('resource_id') or '')).lower() for r in scope if (r.get('id') or r.get('resource_id'))]
        covered=[by_id[x] for x in wanted if x in by_id]
        if wanted and len(covered)!=len(wanted): return 'PARTIAL','DIAGNOSTIC_SCOPE_EVIDENCE_INCOMPLETE',75,refs(covered)
        applicable=[r for r in covered if str(r.get('state') or '').upper() not in {'NOT_APPLICABLE','NOT_SUPPORTED'}]
        configured=[r for r in applicable if bool(r.get('configured')) or int(r.get('record_count') or r.get('records') or 0)>0 or bool(r.get('settings') or r.get('diagnostic_settings'))]
        if not applicable: return 'NOT_APPLICABLE','DIAGNOSTICS_NOT_SUPPORTED',100,refs(covered)
        if len(configured)==len(applicable): return 'PASS','DIAGNOSTIC_COVERAGE_EVALUATED',100,refs(configured)
        return 'FAIL','DIAGNOSTIC_SETTINGS_NOT_CONFIGURED',100,refs(applicable)
    if ev=='property_threshold':
        path=a.get('property') or a.get('path'); threshold=a.get('threshold',a.get('value'))
        if not path or threshold is None: return 'PARTIAL','PROPERTY_THRESHOLD_METADATA_REQUIRED',50,[]
        bad=[]
        for r in scope:
            try: ok=_get(r,path) is not None and float(_get(r,path))>=float(threshold)
            except (TypeError,ValueError): ok=False
            if not ok: bad.append(r)
        return ('PASS' if scope and not bad else 'FAIL'),'PROPERTY_THRESHOLD_EVALUATED',100,refs(bad or scope)
    return 'PARTIAL','EVALUATOR_CONTRACT_INVALID',0,[]

def evidence_contracts(c):
    keys=[str(x).rsplit('.',1)[-1].lower() for x in c.get('evidence_contracts') or []]; ev=str((c.get('evaluator') or {}).get('type') or '')
    keys += {'cost_presence':['cost'],'cost_opportunity':['cost'],'rbac_scope':['rbac'],'privileged_access':['rbac'],'credential_age':['entra'],'conditional_access':['entra'],'backup_coverage':['backup'],'diagnostic_coverage':['diagnostics'],'business_context':['customer_evidence'],'metric_percentile':['monitor'],'metric_threshold':['monitor'],'utilization_threshold':['monitor'],'property_threshold':['resource_graph']}.get(ev,[])
    mp={'metrics':'monitor','identity':'entra','authorization':'rbac','activity':'activity_log','health':'resource_health','configuration':'resource_graph','relationships':'resource_graph','native64':'resource_graph'}
    return sorted(set(mp.get(k,k) for k in keys))

def evaluate(c,evidence,types,resources):
    app,reason=applicability(c.get('service_pack'),evidence,types,resources)
    if app=='NOT_APPLICABLE': return 'NOT_APPLICABLE',reason,100,[]
    if app=='UNRESOLVED': return 'PARTIAL',reason,0,[]
    cv=validate_contract(c)
    if not cv['valid']: return 'PARTIAL','EVALUATOR_CONTRACT_INVALID:'+','.join(cv['missing']),0,[]
    compiled={**c,'evaluator':cv['compiled_evaluator']}; missing=[]; perm=[]; errors=[]
    for k in evidence_contracts(compiled):
        s=evidence['sources'].get(k)
        if not s or s.get('state') not in {'COLLECTED','PERMISSION_REQUIRED','ERROR'}: missing.append(k)
        elif s.get('state')=='PERMISSION_REQUIRED': perm.append(k)
        elif s.get('state')=='ERROR': errors.append(k)
    if errors: return 'ERROR','EVIDENCE_SOURCE_ERROR:'+','.join(errors),0,[]
    if perm: return 'PERMISSION_REQUIRED','EVIDENCE_PERMISSION_REQUIRED:'+','.join(perm),0,[]
    if missing: return 'PARTIAL','EVIDENCE_REQUIRED:'+','.join(missing),50,[]
    st,why,confidence,er=primitive(compiled,evidence,resources)
    if st=='FAIL' and not er: return 'PARTIAL','FAIL_WITHOUT_OBJECT_EVIDENCE_REQUIRES_VERIFICATION',50,[]
    return st,why,confidence,er

def evidence_basis(state,refs_,evidence):
    if refs_: return {'type':'OBJECT_EVIDENCE','references':refs_}
    if state=='PASS': return {'type':'SOURCE_COMPLETENESS','references':[evidence.get('source_azlive_run_id')],'note':'PASS is based on complete source inventory or absence evaluation.'}
    return {'type':'NONE','references':[]}
def classify_unresolved(r):
    reason=str(r.get('reason_code') or '')
    if r.get('state') in {'PASS','FAIL','NOT_APPLICABLE'}: return 'RESOLVED_OR_NOT_APPLICABLE'
    if 'monitor' in reason or 'COST_OPPORTUNITY' in reason: return 'EVIDENCE_MONITOR'
    if 'entra' in reason: return 'EVIDENCE_ENTRA'
    if 'backup' in reason: return 'EVIDENCE_BACKUP'
    if 'diagnostics' in reason: return 'EVIDENCE_DIAGNOSTICS'
    if 'customer_evidence' in reason: return 'CUSTOMER_EVIDENCE'
    if 'RBAC_REVIEW_REQUIRED' in reason: return 'SEMANTIC_RBAC_REVIEW'
    if 'NETWORK_RULE_SEMANTIC' in reason: return 'SEMANTIC_NETWORK_REVIEW'
    if 'EVALUATOR_CONTRACT' in reason: return 'EVALUATOR_CONTRACT'
    if r.get('state')=='PERMISSION_REQUIRED': return 'PERMISSION_REQUIRED'
    if r.get('state')=='ERROR': return 'COLLECTOR_ERROR'
    return 'OTHER_PARTIAL'

def run(customer_id,environment_id,persist=True):
    evidence=build_evidence(customer_id,environment_id); lib=read(PROMOTED,{}); controls=lib.get('controls') or []
    semantic_index,semantic_quality=load_semantic_registry(SEMANTICS)
    enriched_controls=[]
    for c in controls:
        et=str((c.get('evaluator') or {}).get('type') or '')
        if et in {'metric_percentile','metric_threshold','utilization_threshold','property_threshold','related_resource_exists','related_resource_count','rbac_scope','privileged_access','network_rule_policy'}:
            c,_=enrich_control(c,semantic_index.get(str(c.get('control_id') or '')))
        enriched_controls.append(c)
    controls=enriched_controls
    if not controls: raise HTTPException(409,'Active registry missing.')
    resources=(evidence['sources']['resource_graph'].get('data') or {}).get('resources') or []; types={str(x.get('type') or '').lower() for x in resources}; rows=[]; registry=[]
    for c in controls:
        rs=registry_state(c); cv=validate_contract(c); registry.append({'control_id':c.get('control_id'),'service_pack':c.get('service_pack'),'production_state':rs['state'],'reason':rs['reason'],'replacement_required':rs['replacement_required'],'contract_valid':cv['valid'],'contract_missing':cv['missing'],'compiled_evaluator':cv['compiled_evaluator'].get('type')})
        if rs['state']!='ACTIVE':
            rows.append({'control_id':c.get('control_id'),'pillar':c.get('pillar'),'service_pack':c.get('service_pack'),'title':c.get('title'),'state':'UNSUPPORTED','reason_code':rs['reason'],'confidence':0,'evidence_references':[],'evidence_basis':{'type':'NONE','references':[]},'unresolved_class':'CATALOGUE_QUALITY','catalogue_state':rs['state'],'evaluator':cv['compiled_evaluator']}); continue
        st,reason,conf,er=evaluate(c,evidence,types,resources); row={'control_id':c.get('control_id'),'pillar':c.get('pillar'),'service_pack':c.get('service_pack'),'title':c.get('title'),'state':st,'reason_code':reason,'confidence':conf,'evidence_references':er,'evidence_basis':evidence_basis(st,er,evidence),'catalogue_state':'ACTIVE','evaluator':cv['compiled_evaluator']}; row['unresolved_class']=classify_unresolved(row); rows.append(row)
    # CLOUDOPT_CATALOGUE_SEMANTIC_PROMOTION_RC1
    from app.services.cloudopt_catalogue_semantic_promotion_rc1 import load_manifest, apply_rc1
    _rc1_manifest=load_manifest(str(ROOT))
    rows,_rc1_applied=apply_rc1(rows,_rc1_manifest)
    active=[r for r in rows if r['catalogue_state']=='ACTIVE']; unsupported=[r for r in rows if r['catalogue_state']!='ACTIVE']; counts=Counter(r['state'] for r in active); applicable=[r for r in active if r['state']!='NOT_APPLICABLE']; resolved=[r for r in applicable if r['state'] in {'PASS','FAIL'}]; invalid=[r for r in applicable if r['unresolved_class']=='EVALUATOR_CONTRACT']; pass_no_basis=[r for r in active if r['state']=='PASS' and r['evidence_basis']['type']=='NONE']; fail_no_object=[r for r in active if r['state']=='FAIL' and not r['evidence_references']]; coverage=round(len(resolved)/len(applicable)*100,2) if applicable else 100.0
    rq=Counter(r['production_state'] for r in registry); registry_quality={'registry_records':len(registry),'production_active':rq['ACTIVE'],'unsupported':rq['UNSUPPORTED'],'counts':dict(rq),'records':registry,'reconciled':sum(rq.values())==len(registry)}
    contract={'applicable':len(applicable),'applicable_valid_contracts':len(applicable)-len(invalid),'applicable_invalid_contracts':len(invalid),'applicable_contract_quality_pct':round((len(applicable)-len(invalid))/len(applicable)*100,2) if applicable else 100.0,'unresolved_classes':dict(Counter(r['unresolved_class'] for r in applicable if r['state'] not in {'PASS','FAIL'})),'reconciled':len(applicable)==sum(1 for r in active if r['state']!='NOT_APPLICABLE')}
    reconciled=sum(counts.values())==len(active); g2pass=registry_quality['reconciled'] and contract['reconciled'] and not invalid and not pass_no_basis and not fail_no_object and reconciled
    doc={'release':RELEASE,'assessment_run_id':'AZPRA-'+uuid.uuid4().hex[:12].upper(),'generated_at':now(),'customer_id':customer_id,'environment_id':environment_id,'evidence':evidence,'registry':{'version':lib.get('release') or lib.get('version'),'records':len(registry),'production_active':len(active),'unsupported':len(unsupported)},'registry_quality':registry_quality,'assessment':{'catalogue':len(active),'registry_records':len(registry),'unsupported':len(unsupported),'applicable':len(applicable),'resolved':len(resolved),'partial':counts['PARTIAL'],'counts':dict(counts),'resolved_evidence_coverage_pct':coverage,'reconciled':reconciled},'applicable_contract_quality':contract,'semantic_enrichment':semantic_quality,'catalogue_semantic_promotion':{'release':'Catalogue Semantic Promotion RC1','applied':_rc1_applied,'approved_manifest_count':len(_rc1_manifest.get('approved',[]))},'truth_quality':{'pass_without_evidence_basis':len(pass_no_basis),'fail_without_object_evidence':len(fail_no_object)},'g2':{'state':'PASS' if g2pass else 'BLOCKED','active_contract_quality_pct':contract['applicable_contract_quality_pct']},'g3':{'threshold_pct':90.0,'state':'PASS' if coverage>=90 else 'BLOCKED'},'results':rows,'truth_guardrail':'Dynamic registry cardinality. Only ACTIVE controls enter assessment. Missing evidence never becomes FAIL. FAIL requires object evidence. PASS requires object or source-completeness basis. Unsupported controls remain explicit versioned registry records.'}
    # CLOUDOPT_CUSTOMER_READY_CLOSURE_RC1
    from app.services.cloudopt_customer_ready_closure_rc1 import build_readiness
    doc['customer_ready_closure']=build_readiness(doc)
    doc['g3']=dict(doc['customer_ready_closure']['gates'])
    doc['g3']['threshold_pct']=90.0
    doc['release']=doc['release']+' + Customer-Ready Closure RC1'
    if persist:
        d=RUNS/customer_id/environment_id/doc['assessment_run_id']; write(d/'assessment.json',doc); write(d/'registry-quality.json',registry_quality); write(LATEST,doc)
    return doc


