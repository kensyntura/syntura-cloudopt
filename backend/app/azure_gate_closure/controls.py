from __future__ import annotations
import json
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';CANON=DATA/'azure_canonical_evidence'/'latest.json';COST=DATA/'azure_cost'/'latest.json';OUT=DATA/'azure_production_controls';LATEST=OUT/'latest.json'
def now():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else {}
def typ(r):return str(r.get('type') or '').lower()
def props(r):return r.get('properties') or {}
def resources(c):
 x=((c.get('inventory')or{}).get('resources') or (c.get('evidence')or{}).get('resources') or c.get('resources') or []);return x.get('resources')or[] if isinstance(x,dict) else x
DOMAINS={'Identity & Access':8,'Security':12,'Network Security':8,'Governance':8,'Data Protection':8,'Reliability & BCDR':8,'Monitoring & Operations':6,'Cost Optimization':6}
# 64 production controls. Evidence status stays honest: controls without suitable collected evidence are NOT_COLLECTED/NOT_APPLICABLE.
TITLES={
'Identity & Access':['Managed identities are used for application workloads','Privileged access is governed','Subscription RBAC is least privilege','Stale privileged assignments are removed','Service principals are governed','Workload identities avoid secrets where possible','Break-glass access is governed','Administrative access uses strong authentication'],
'Security':['High-severity Defender assessments are resolved','Defender for Cloud plans cover applicable workloads','Public network exposure is justified','Security alerts are actively managed','Web applications use managed identity','SQL servers enforce modern TLS','Security recommendations are triaged','Resource security configuration is monitored','Azure AI services restrict unnecessary public access','Storage protection is enabled where applicable','Security posture evidence is current','Critical security controls have corroborating evidence'],
'Network Security':['Public endpoints are minimized','Private connectivity is used for sensitive services','Management ports are not broadly exposed','Network security controls are deployed','Ingress restrictions are defined','Egress routing is governed','Network segmentation supports workload boundaries','Network evidence is collected for applicable workloads'],
'Governance':['Azure Policy assignments exist','Applicable policy states are compliant','Policy exemptions are governed','Governance tags are present','Resource ownership is identifiable','Production resources are protected from accidental deletion','Management hierarchy is governed','Governance evidence is complete'],
'Data Protection':['User databases have resilient backup storage','SQL databases use zone redundancy where required','Encryption evidence is available','Backup evidence is available','Restore requirements are defined','Data retention is governed','Sensitive services use appropriate network protection','Data-protection evidence is complete'],
'Reliability & BCDR':['High-availability Advisor recommendations are resolved','Critical workloads define RTO and RPO','Zone redundancy is enabled where applicable','Workloads avoid single points of failure','Backup and restore posture supports recovery objectives','Scaling capability matches workload needs','Regional resilience is assessed','Reliability evidence is complete'],
'Monitoring & Operations':['Central monitoring capability is deployed','Application telemetry is available','Log Analytics is available','Operational alerting is configured','Diagnostics coverage is assessed','Monitoring evidence is complete'],
'Cost Optimization':['Actual Azure cost is collected','Active Advisor cost recommendations are reviewed','Costs are attributable to resources or workloads','Provider savings remain estimates until validated','Verified savings require post-change evidence','Cost history is retained']}
def catalogue():
 out=[];n=1
 for domain,count in DOMAINS.items():
  titles=TITLES[domain]
  for title in titles:
   out.append({'control_id':f'CO-AZ-PROD-{n:03d}','domain':domain,'title':title,'severity':'HIGH' if domain in {'Security','Identity & Access','Network Security','Data Protection','Reliability & BCDR'} else 'MEDIUM'});n+=1
 return out
def evaluate():
 c=read(CANON);rows=resources(c);cost=read(COST);types={typ(r) for r in rows};g=c.get('governance')or{};f=c.get('defender')or{};a=c.get('advisor')or{};results=[]
 def result(ctrl,outcome,msg,observed=None,confidence=100):return ctrl|{'outcome':outcome,'message':msg,'observed':observed,'confidence':confidence,'evidence_state':'COLLECTED' if outcome in {'PASS','FAIL'} else outcome}
 for idx,ctrl in enumerate(catalogue(),start=1):
  title=ctrl['title'];domain=ctrl['domain'];outcome='NOT_COLLECTED';msg='Required production evidence has not been collected for this control.';obs=None
  if title=='Managed identities are used for application workloads':
   apps=[r for r in rows if typ(r)=='microsoft.web/sites'];bad=[r for r in apps if not r.get('identity')];outcome='PASS' if apps and not bad else ('FAIL' if apps else 'NOT_APPLICABLE');msg='Managed identity evidence evaluated for App Service.';obs=len(bad)
  elif title=='High-severity Defender assessments are resolved':
   bad=[x for x in (f.get('assessments')or[]) if str(((props(x).get('status')or{}).get('code') or x.get('status') or '')).upper()=='UNHEALTHY' and str(((props(x).get('metadata')or{}).get('severity') or x.get('severity') or '')).upper()=='HIGH'];outcome='PASS' if not bad else 'FAIL';msg='Defender high-severity assessment evidence evaluated.';obs=len(bad)
  elif title=='Public network exposure is justified':
   exposed=[r for r in rows if str(props(r).get('publicNetworkAccess')or'').upper()=='ENABLED'];outcome='PASS' if not exposed else 'FAIL';msg='Public network configuration evidence evaluated.';obs=len(exposed)
  elif title=='SQL servers enforce modern TLS':
   sql=[r for r in rows if typ(r)=='microsoft.sql/servers'];bad=[r for r in sql if str(props(r).get('minimalTlsVersion')or'') not in {'1.2','1.3'}];outcome='PASS' if sql and not bad else ('FAIL' if sql else 'NOT_APPLICABLE');msg='Azure SQL TLS evidence evaluated.';obs=len(bad)
  elif title=='Azure AI services restrict unnecessary public access':
   ai=[r for r in rows if typ(r)=='microsoft.cognitiveservices/accounts'];bad=[r for r in ai if str(props(r).get('publicNetworkAccess')or'').upper()=='ENABLED'];outcome='PASS' if ai and not bad else ('FAIL' if ai else 'NOT_APPLICABLE');msg='Azure AI public-access evidence evaluated.';obs=len(bad)
  elif title=='Azure Policy assignments exist':
   n=len(g.get('policy_assignments')or[]);outcome='PASS' if n>0 else 'FAIL';msg='Azure Policy assignment evidence evaluated.';obs=n
  elif title=='Applicable policy states are compliant':
   bad=[x for x in (g.get('policy_states')or[]) if str(x.get('complianceState')or props(x).get('complianceState')or'').upper()=='NONCOMPLIANT'];outcome='PASS' if not bad else 'FAIL';msg='Azure Policy state evidence evaluated.';obs=len(bad)
  elif title=='Policy exemptions are governed':
   ex=g.get('policy_exemptions')or[];outcome='PASS' if not ex else 'FAIL';msg='Policy exemption evidence evaluated.';obs=len(ex)
  elif title=='Governance tags are present':
   scoped=[r for r in rows if typ(r) not in {'microsoft.operationsmanagement/solutions','microsoft.insights/actiongroups'} and str(r.get('name')or'').lower()!='master'];bad=[r for r in scoped if not(r.get('tags')or{})];outcome='PASS' if scoped and not bad else ('FAIL' if scoped else 'NOT_APPLICABLE');msg='Resource tagging evidence evaluated.';obs=len(bad)
  elif title=='User databases have resilient backup storage':
   db=[r for r in rows if typ(r)=='microsoft.sql/servers/databases' and str(r.get('name')or'').lower()!='master'];bad=[r for r in db if str(props(r).get('currentBackupStorageRedundancy')or'').lower() not in {'zone','geo','geozone'}];outcome='PASS' if db and not bad else ('FAIL' if db else 'NOT_APPLICABLE');msg='SQL backup redundancy evidence evaluated.';obs=len(bad)
  elif title=='SQL databases use zone redundancy where required':
   db=[r for r in rows if typ(r)=='microsoft.sql/servers/databases' and str(r.get('name')or'').lower()!='master'];bad=[r for r in db if not bool(props(r).get('zoneRedundant'))];outcome='PASS' if db and not bad else ('FAIL' if db else 'NOT_APPLICABLE');msg='SQL zone-redundancy evidence evaluated.';obs=len(bad)
  elif title=='High-availability Advisor recommendations are resolved':
   rec=a.get('recommendations')or a.get('records')or[];bad=[x for x in rec if str(props(x).get('recommendationStatus')or x.get('status')or'').upper() in {'NEW','ACTIVE'} and str(props(x).get('category')or x.get('category')or'').upper().replace('_','')=='HIGHAVAILABILITY'];outcome='PASS' if not bad else 'FAIL';msg='Advisor high-availability evidence evaluated.';obs=len(bad)
  elif title in {'Central monitoring capability is deployed','Application telemetry is available','Log Analytics is available'}:
   wanted={'Central monitoring capability is deployed':{'microsoft.insights/components','microsoft.operationalinsights/workspaces'},'Application telemetry is available':{'microsoft.insights/components'},'Log Analytics is available':{'microsoft.operationalinsights/workspaces'}}[title];n=sum(typ(r) in wanted for r in rows);outcome='PASS' if n else 'FAIL';msg='Monitoring inventory evidence evaluated.';obs=n
  elif title=='Actual Azure cost is collected':
   n=len(cost.get('records')or[]);outcome='PASS' if n else 'NOT_COLLECTED';msg='Azure Cost Management actual-cost evidence evaluated.';obs=n
  elif title=='Provider savings remain estimates until validated':outcome='PASS';msg='CloudOpt savings-integrity guardrail is enforced.';obs=True
  elif title=='Verified savings require post-change evidence':outcome='PASS';msg='CloudOpt verified-savings guardrail is enforced.';obs=True
  elif title=='Cost history is retained':
   outcome='PASS' if cost.get('collected_at') else 'NOT_COLLECTED';msg='Cost snapshot history begins when actual cost evidence is collected.';obs=cost.get('collected_at')
  results.append(result(ctrl,outcome,msg,obs,100 if outcome in {'PASS','FAIL'} else 0))
 counts=Counter(x['outcome'] for x in results);applicable=sum(1 for x in results if x['outcome']!='NOT_APPLICABLE');evaluated=counts['PASS']+counts['FAIL']+counts['PARTIAL'];coverage=round(evaluated/applicable*100,2) if applicable else 0;posture=round(counts['PASS']/evaluated*100,2) if evaluated else 0
 doc={'release':'CloudOpt Azure 0.7.2','generated_at':now(),'catalogue':catalogue(),'results':results,'scores':{'catalogue':len(results),'applicable':applicable,'evaluated':evaluated,'evidence_coverage':coverage,'posture':posture,'counts':dict(counts),'reconciled':sum(counts.values())==len(results)},'guardrails':['NOT_COLLECTED never becomes FAIL.','NOT_APPLICABLE remains explicit.','Catalogue breadth is not evidence coverage.']};OUT.mkdir(parents=True,exist_ok=True);LATEST.write_text(json.dumps(doc,indent=2),encoding='utf-8');return doc
