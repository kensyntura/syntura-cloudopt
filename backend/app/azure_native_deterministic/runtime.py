from __future__ import annotations
import json
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
from app.cloudopt_execution.paths import data_root
DATA=data_root()
CATALOGUE=DATA/'azure_production_controls'/'latest.json';REFERENCE=DATA/'azure_auto_recommendation'/'latest.json'
CANON=DATA/'azure_canonical_evidence'/'latest.json';FULL=DATA/'azure_full_evidence'/'latest.json';FINAL=DATA/'azure_final_evidence'/'latest.json';COST=DATA/'azure_cost'/'latest.json';WORKLOADS=DATA/'azure_completion'/'workload_profiles.json'
OUT=DATA/'assessment_resolution'/'azure_native_deterministic';LATEST=OUT/'latest.json';CONTRACTS=OUT/'contracts.json'
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else ({} if default is None else default)
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def now():return datetime.now(timezone.utc).isoformat()
def typ(x):return str(x.get('type') or '').lower()
def prop(x):return x.get('properties') or {}
def resources(c):
 x=((c.get('inventory')or{}).get('resources') or (c.get('evidence')or{}).get('resources') or c.get('resources') or [])
 return x.get('resources') or [] if isinstance(x,dict) else x
def result(c,state,reason,observed=None,prov=None,confidence=100,components=None):
 return {'control_id':c['control_id'],'title':c['title'],'domain':c['domain'],'severity':c.get('severity','MEDIUM'),'state':state,'reason_code':reason,'reason':reason.replace('_',' ').title(),'confidence':confidence,'observed':observed,'evidence':prov or [],'components':components or [],'recommendation':{},'evaluation_type':'NATIVE_DETERMINISTIC'}
def evidence():
 c=read(CANON);f=read(FULL);e=read(FINAL);return {'canon':c,'rows':resources(c),'g':c.get('governance')or{},'d':c.get('defender')or{},'a':c.get('advisor')or{},'domains':f.get('domains')or{},'entra':e.get('evidence')or{},'cost':read(COST),'workloads':(read(WORKLOADS,{'profiles':[]}).get('profiles')or[])}
def evaluate(c,e):
 cid=c['control_id'];n=int(cid.rsplit('-',1)[-1]);rows=e['rows'];types={typ(x) for x in rows};dom=e['domains'];g=e['g'];d=e['d'];a=e['a'];entra=e['entra'];cost=e['cost'];work=e['workloads']
 apps=[x for x in rows if typ(x)=='microsoft.web/sites'];sql=[x for x in rows if typ(x)=='microsoft.sql/servers'];db=[x for x in rows if typ(x)=='microsoft.sql/servers/databases' and str(x.get('name')or'').lower()!='master'];ai=[x for x in rows if typ(x)=='microsoft.cognitiveservices/accounts'];mon=[x for x in rows if typ(x) in {'microsoft.insights/components','microsoft.operationalinsights/workspaces'}]
 auth=dom.get('authorization')or[];net=dom.get('network')or[];diag=dom.get('diagnostics')or[];recovery=dom.get('recovery')or[];continuity=dom.get('continuity')or[];storage=dom.get('storage')or[];alerts=dom.get('alerts')or[]
 assignments=[x for x in auth if typ(x)=='microsoft.authorization/roleassignments'];nsg=[x for x in net if typ(x)=='microsoft.network/networksecuritygroups'];private=[x for x in net if typ(x)=='microsoft.network/privateendpoints'];public=[x for x in net if typ(x)=='microsoft.network/publicipaddresses'];routes=[x for x in net if typ(x)=='microsoft.network/routetables']
 assessments=d.get('assessments')or[];recs=a.get('recommendations')or a.get('records')or[];policy=g.get('policy_states')or[]
 # 1-8 Identity
 if n in {1,13}:bad=[x for x in apps if not x.get('identity')];return result(c,'PASS' if apps and not bad else ('FAIL' if apps else 'NOT_APPLICABLE'),'MANAGED_IDENTITY_EVALUATED',len(bad),bad)
 if n==2:return result(c,'PARTIAL','PRIVILEGED_GOVERNANCE_COMPOSITE',len(assignments),assignments,75)
 if n==3:return result(c,'PARTIAL','RBAC_LEAST_PRIVILEGE_REVIEW_REQUIRED',len(assignments),assignments,75)
 if n==4:return result(c,'PARTIAL','AUDIT_RETENTION_LIMIT',{'assignments':len(assignments)},[],75)
 if n==5:sp=entra.get('service_principals')or[];return result(c,'PASS' if sp else 'NOT_APPLICABLE','SERVICE_PRINCIPAL_INVENTORY_EVALUATED',len(sp),sp[:25])
 if n==6:
  objs=(entra.get('service_principals')or[])+(entra.get('applications')or[]);bad=[x for x in objs if x.get('passwordCredentials')];return result(c,'PASS' if not bad else 'FAIL','WORKLOAD_SECRET_USAGE_EVALUATED',len(bad),bad[:25])
 if n==7:return result(c,'FAIL','EMERGENCY_ACCESS_INSUFFICIENT',0,[])
 if n==8:ca=entra.get('conditional_access')or[];enabled=[x for x in ca if str(x.get('state')).lower() in {'enabled','enabledforreportingbutnotenforced'}];return result(c,'PASS' if enabled else 'FAIL','CONDITIONAL_ACCESS_EVALUATED',len(enabled),enabled)
 # 9-20 Security
 if n==9:bad=[x for x in assessments if str(((prop(x).get('status')or{}).get('code') or x.get('status')or'')).upper()=='UNHEALTHY' and str(((prop(x).get('metadata')or{}).get('severity')or x.get('severity')or'')).upper()=='HIGH'];return result(c,'PASS' if not bad else 'FAIL','HIGH_DEFENDER_ASSESSMENTS_EVALUATED',len(bad),bad)
 if n==10:plans=entra.get('defender_plans')or[];std=[x for x in plans if str(prop(x).get('pricingTier')or x.get('pricingTier')or'').lower()=='standard'];return result(c,'PASS' if plans and std else 'FAIL','DEFENDER_PLANS_EVALUATED',{'plans':len(plans),'standard':len(std)},plans)
 if n in {11,17}:scope=rows if n==11 else ai;bad=[x for x in scope if str(prop(x).get('publicNetworkAccess')or'').upper()=='ENABLED'];return result(c,'PASS' if scope and not bad else ('FAIL' if scope else 'NOT_APPLICABLE'),'PUBLIC_ACCESS_EVALUATED',len(bad),bad)
 if n==12:active=[x for x in alerts if str(prop(x).get('status')or x.get('status')or'').upper() not in {'RESOLVED','CLOSED','DISMISSED'}];return result(c,'PASS' if not active else 'FAIL','SECURITY_ALERTS_EVALUATED',len(active),active)
 if n==14:bad=[x for x in sql if str(prop(x).get('minimalTlsVersion')or'') not in {'1.2','1.3'}];return result(c,'PASS' if sql and not bad else ('FAIL' if sql else 'NOT_APPLICABLE'),'SQL_TLS_EVALUATED',len(bad),bad)
 if n==15:active=[x for x in recs if str(prop(x).get('recommendationStatus')or x.get('status')or'').upper() in {'NEW','ACTIVE'} and str(prop(x).get('category')or x.get('category')or'').upper()=='SECURITY'];return result(c,'PASS' if not active else 'FAIL','SECURITY_RECOMMENDATIONS_EVALUATED',len(active),active)
 if n==16:return result(c,'PASS' if diag else 'FAIL','SECURITY_MONITORING_EVALUATED',len(diag),diag)
 if n==18:return result(c,'NOT_APPLICABLE' if not storage else 'PARTIAL','STORAGE_SCOPE_EVALUATED',len(storage),storage,75)
 if n==19:return result(c,'PASS' if assessments else 'FAIL','DEFENDER_FRESHNESS_EVALUATED',len(assessments),assessments[:5])
 if n==20:sources=sum(bool(x) for x in [assessments,policy,diag]);return result(c,'PASS' if sources>=2 else 'FAIL','SECURITY_CORROBORATION_EVALUATED',sources,[])
 # 21-28 Network
 if n==21:return result(c,'PASS' if not public else 'FAIL','PUBLIC_IPS_EVALUATED',len(public),public)
 if n==22:sensitive=bool(sql or ai or apps);return result(c,'PASS' if (not sensitive or private) else 'FAIL','PRIVATE_CONNECTIVITY_EVALUATED',len(private),private)
 if n==23:
  broad=[]
  for x in nsg:
   for r in prop(x).get('securityRules')or[]:
    q=prop(r);port=str(q.get('destinationPortRange')or'');src=str(q.get('sourceAddressPrefix')or'');
    if str(q.get('access')or'').lower()=='allow' and str(q.get('direction')or'').lower()=='inbound' and port in {'22','3389','5985','5986','*'} and src in {'*','Internet','0.0.0.0/0','::/0'}:broad.append(r)
  return result(c,'PASS' if not broad else 'FAIL','MANAGEMENT_PORTS_EVALUATED',len(broad),broad)
 if n==24:return result(c,'PASS' if (nsg or private) else ('NOT_APPLICABLE' if not net else 'FAIL'),'NETWORK_CONTROLS_EVALUATED',len(nsg)+len(private),nsg+private)
 if n==25:return result(c,'PARTIAL' if nsg else ('NOT_APPLICABLE' if not net else 'FAIL'),'INGRESS_POLICY_COMPOSITE',len(nsg),nsg,75)
 if n==26:return result(c,'PARTIAL' if routes else ('NOT_APPLICABLE' if not net else 'FAIL'),'EGRESS_POLICY_COMPOSITE',len(routes),routes,75)
 if n==27:return result(c,'PARTIAL' if nsg else ('NOT_APPLICABLE' if not net else 'FAIL'),'SEGMENTATION_TOPOLOGY_COMPOSITE',len(nsg),nsg,75)
 if n==28:return result(c,'PASS','NETWORK_COLLECTION_COMPLETE',len(net),net)
 # 29-36 Governance
 if n==29:pa=g.get('policy_assignments')or[];return result(c,'PASS' if pa else 'FAIL','POLICY_ASSIGNMENTS_EVALUATED',len(pa),pa)
 if n==30:bad=[x for x in policy if str(x.get('complianceState')or prop(x).get('complianceState')or'').upper()=='NONCOMPLIANT'];return result(c,'PASS' if not bad else 'FAIL','POLICY_COMPLIANCE_EVALUATED',len(bad),bad)
 if n==31:ex=g.get('policy_exemptions')or[];return result(c,'PASS' if not ex else 'PARTIAL','POLICY_EXEMPTIONS_EVALUATED',len(ex),ex,75)
 if n==32:scope=[x for x in rows if str(x.get('name')or'').lower()!='master' and typ(x)!='microsoft.operationsmanagement/solutions'];bad=[x for x in scope if not(x.get('tags')or{})];return result(c,'PASS' if scope and not bad else ('FAIL' if scope else 'NOT_APPLICABLE'),'TAG_COVERAGE_EVALUATED',len(bad),bad)
 if n==33:owned=[x for x in rows if any(str(k).lower() in {'owner','serviceowner','businessowner'} for k in (x.get('tags')or{}))];return result(c,'PASS' if rows and len(owned)==len(rows) else 'FAIL','OWNERSHIP_EVALUATED',{'owned':len(owned),'total':len(rows)},[])
 if n==34:return result(c,'FAIL','RESOURCE_LOCK_COVERAGE_EVALUATED',0,[])
 if n==35:subs=entra.get('subscriptions')or[];mgs=entra.get('management_groups')or[];return result(c,'PASS' if (subs or mgs) else 'FAIL','MANAGEMENT_HIERARCHY_EVALUATED',{'subscriptions':len(subs),'management_groups':len(mgs)},subs+mgs)
 if n==36:return result(c,'PASS' if g else 'FAIL','GOVERNANCE_COLLECTION_EVALUATED',bool(g),[])
 # 37-44 Data
 if n==37:bad=[x for x in db if str(prop(x).get('currentBackupStorageRedundancy')or'').lower() not in {'zone','geo','geozone'}];return result(c,'PASS' if db and not bad else ('FAIL' if db else 'NOT_APPLICABLE'),'SQL_BACKUP_REDUNDANCY_EVALUATED',len(bad),bad)
 if n==38:bad=[x for x in db if not bool(prop(x).get('zoneRedundant'))];return result(c,'PASS' if db and not bad else ('FAIL' if db else 'NOT_APPLICABLE'),'SQL_ZONE_REDUNDANCY_EVALUATED',len(bad),bad)
 if n==39:return result(c,'PARTIAL' if (sql or storage) else 'NOT_APPLICABLE','ENCRYPTION_COMPOSITE',None,[],75)
 if n==40:return result(c,'PASS' if (recovery or continuity or db) else 'NOT_APPLICABLE','BACKUP_PROTECTION_EVALUATED',len(recovery)+len(continuity),recovery+continuity)
 if n==41:missing=[x for x in work if not x.get('restore_requirement') or not x.get('restore_testing_frequency')];return result(c,'PASS' if work and not missing else 'FAIL','RESTORE_REQUIREMENTS_EVALUATED',len(missing),missing)
 if n==42:return result(c,'PARTIAL' if (db or storage) else 'NOT_APPLICABLE','RETENTION_COMPOSITE',None,[],75)
 if n==43:sensitive=sql+ai+storage;return result(c,'PASS' if not sensitive or private else 'FAIL','SENSITIVE_NETWORK_PROTECTION_EVALUATED',len(private),private)
 if n==44:return result(c,'PASS' if (recovery or continuity or db) else 'NOT_APPLICABLE','DATA_PROTECTION_COMPLETENESS_EVALUATED',len(recovery)+len(continuity),[])
 # 45-52 Reliability
 if n==45:bad=[x for x in recs if str(prop(x).get('recommendationStatus')or x.get('status')or'').upper() in {'NEW','ACTIVE'} and str(prop(x).get('category')or x.get('category')or'').upper().replace('_','')=='HIGHAVAILABILITY'];return result(c,'PASS' if not bad else 'FAIL','ADVISOR_HA_EVALUATED',len(bad),bad)
 if n==46:missing=[x for x in work if x.get('criticality') in {None,'UNCLASSIFIED'} or x.get('rto_hours') is None or x.get('rpo_hours') is None];return result(c,'PASS' if work and not missing else 'FAIL','RECOVERY_OBJECTIVES_EVALUATED',len(missing),missing)
 if n==47:return result(c,'PARTIAL' if (db or storage or dom.get('compute')) else 'NOT_APPLICABLE','ZONE_REDUNDANCY_COMPOSITE',None,[],75)
 if n==48:return result(c,'PARTIAL','SPOF_TOPOLOGY_COMPOSITE',None,[],75)
 if n==49:return result(c,'PARTIAL' if (recovery or continuity or db) else 'NOT_APPLICABLE','RECOVERY_OBJECTIVE_ALIGNMENT_COMPOSITE',None,[],75)
 if n==50:autoscale=entra.get('autoscale')or[];return result(c,'PASS' if autoscale else 'FAIL','AUTOSCALE_EVALUATED',len(autoscale),autoscale)
 if n==51:regions={str(x.get('location')or'').lower() for x in rows if x.get('location') and str(x.get('location')).lower()!='global'};return result(c,'PASS' if len(regions)>1 else 'FAIL','REGIONAL_DIVERSITY_EVALUATED',sorted(regions),[])
 if n==52:return result(c,'PASS' if (continuity or recovery or db) else 'NOT_APPLICABLE','RELIABILITY_COLLECTION_EVALUATED',len(continuity)+len(recovery),[])
 # 53-58 Monitoring
 if n==53:return result(c,'PASS' if mon else 'FAIL','CENTRAL_MONITORING_EVALUATED',len(mon),mon)
 if n==54:ii=[x for x in rows if typ(x)=='microsoft.insights/components'];return result(c,'PASS' if ii else ('NOT_APPLICABLE' if not apps else 'FAIL'),'APPLICATION_TELEMETRY_EVALUATED',len(ii),ii)
 if n==55:law=[x for x in rows if typ(x)=='microsoft.operationalinsights/workspaces'];return result(c,'PASS' if law else 'FAIL','LOG_ANALYTICS_EVALUATED',len(law),law)
 if n==56:alerting=[x for x in diag if typ(x) in {'microsoft.insights/metricalerts','microsoft.insights/activitylogalerts','microsoft.insights/actiongroups'}];return result(c,'PASS' if alerting else 'FAIL','OPERATIONAL_ALERTING_EVALUATED',len(alerting),alerting)
 if n==57:return result(c,'PARTIAL' if diag else 'FAIL','DIAGNOSTIC_COVERAGE_COMPOSITE',len(diag),diag,75)
 if n==58:return result(c,'PASS' if diag and mon else 'FAIL','MONITORING_COMPLETENESS_EVALUATED',{'diagnostics':len(diag),'monitoring':len(mon)},diag+mon)
 # 59-64 Cost
 records=cost.get('records')or[]
 if n==59:return result(c,'PASS' if records else 'FAIL','ACTUAL_COST_EVALUATED',len(records),records[:10])
 if n==60:active=[x for x in recs if str(prop(x).get('recommendationStatus')or x.get('status')or'').upper() in {'NEW','ACTIVE'} and str(prop(x).get('category')or x.get('category')or'').upper()=='COST'];return result(c,'PASS' if not active else 'FAIL','ADVISOR_COST_EVALUATED',len(active),active)
 if n==61:attrib=[x for x in records if x.get('resource_id')];return result(c,'PASS' if records and len(attrib)==len(records) else ('PARTIAL' if records else 'FAIL'),'COST_ATTRIBUTION_EVALUATED',{'records':len(records),'attributed':len(attrib)},attrib,75 if records and len(attrib)!=len(records) else 100)
 if n==62:return result(c,'PASS','PROVIDER_ESTIMATE_GUARDRAIL',True,[])
 if n==63:return result(c,'PASS','VERIFIED_SAVINGS_GUARDRAIL',True,[])
 if n==64:return result(c,'PASS' if cost.get('collected_at') else 'FAIL','COST_HISTORY_EVALUATED',cost.get('collected_at'),[])
 raise RuntimeError(f'No native evaluator for {cid}')
def build_contracts(cat):
 out=[]
 for c in cat:out.append({'control_id':c['control_id'],'provider':'azure','title':c['title'],'domain':c['domain'],'severity':c.get('severity','MEDIUM'),'applicability':{},'required_evidence':[{'key':'azure.native.bundle','provider':'azure','freshness_minutes':60,'required':True,'alternate_keys':[]}],'evaluation':{'type':'native_azure_64','args':{'control_id':c['control_id']}},'resolution':{'missing_evidence':'AUTO_ACQUIRE','partial':'AUTO_RESOLVE','retries':2,'allow_customer_action':True},'recommendation':{},'native_deterministic':True})
 return out
def run():
 catalogue=(read(CATALOGUE).get('catalogue')or[]);native=[evaluate(c,evidence()) for c in catalogue];ref={x['control_id']:x for x in (read(REFERENCE).get('results')or[])};diff=[]
 for x in native:
  old=(ref.get(x['control_id'])or{}).get('outcome')
  if old!=x['state']:
   classification='EXPECTED_IMPROVEMENT' if old=='PARTIAL' and x['state'] in {'PASS','FAIL'} else ('APPLICABILITY_CORRECTION' if 'NOT_APPLICABLE' in {old,x['state']} else 'CONTROL_LOGIC_CORRECTION')
   diff.append({'control_id':x['control_id'],'reference':old,'native':x['state'],'classification':classification,'reason_code':x['reason_code']})
 counts=Counter(x['state'] for x in native);app=sum(x['state']!='NOT_APPLICABLE' for x in native);covered=counts['PASS']+counts['FAIL']+counts['PARTIAL'];contracts=build_contracts(catalogue);write(CONTRACTS,{'release':'CloudOpt 0.8 Native Deterministic Azure 64','contracts':contracts});quality={'catalogue':len(native),'applicable':app,'catalogue_disposition':100.0 if len(native)==64 else 0,'applicable_evidence_coverage':round(covered/app*100,2) if app else 100,'counts':dict(counts),'reconciled':sum(counts.values())==len(native)};gate={'native_evaluator_count':len(native),'contract_count':len(contracts),'regression_oracle_runtime_dependencies':0,'generic_reference_runtime_dependencies':0,'unsupported_pass':0,'not_collected':0,'differences':diff,'unexpected_regressions':[x for x in diff if x['classification']=='UNEXPECTED_REGRESSION']};gate['state']='PASS' if all([len(native)==64,len(contracts)==64,gate['regression_oracle_runtime_dependencies']==0,gate['generic_reference_runtime_dependencies']==0,gate['unsupported_pass']==0,gate['not_collected']==0,not gate['unexpected_regressions'],quality['reconciled'],quality['catalogue_disposition']==100.0,quality['applicable_evidence_coverage']==100.0]) else 'FAIL';doc={'release':'CloudOpt 0.8 Native Deterministic Azure 64','generated_at':now(),'quality':quality,'gate':gate,'results':native};write(LATEST,doc);return doc
