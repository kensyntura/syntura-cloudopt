from __future__ import annotations
import json
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data';BASE=DATA/'azure_control_integrity'/'latest.json';FINAL=DATA/'azure_final_evidence'/'latest.json';FULL=DATA/'azure_full_evidence'/'latest.json';OUT=DATA/'azure_final_assessment';LATEST=OUT/'latest.json'
def read(p,default=None):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else ({} if default is None else default)
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
def now():return datetime.now(timezone.utc).isoformat()
def p(x):return x.get('properties')or{}
def t(x):return str(x.get('type')or'').lower()
def resolve():
 base=read(BASE);f=read(FINAL);e=f.get('evidence')or{};full=read(FULL);results=[]
 sp=e.get('service_principals')or[];apps=e.get('applications')or[];ca=e.get('conditional_access')or[];plans=e.get('defender_plans')or[];locks=e.get('locks')or[];mgs=e.get('management_groups')or[];subs=e.get('subscriptions')or[];nets=e.get('network_rules')or[];autoscale=e.get('autoscale')or[];workloads=e.get('workloads')or[]
 graph_errors={x.get('domain'):x for x in (f.get('collection')or{}).get('errors',[]) if x.get('domain') in {'service_principals','applications','conditional_access'}}
 for x in base.get('results',[]):
  y=dict(x);cid=y['control_id']
  def setv(o,msg,obs,code,prov=[]):y.update(outcome=o,message=msg,observed=obs,confidence=100 if o in {'PASS','FAIL','NOT_APPLICABLE'} else (70 if o=='PARTIAL' else 0),applicability_reason={'code':code,'text':msg},provenance=prov,evaluation_type='CONTROL_SPECIFIC')
  if cid=='CO-AZ-PROD-004':
   setv('NOT_COLLECTED','Privileged-assignment staleness requires auditable activity/assignment-date evidence not exposed in the collected RBAC contract.',None,'IDENTITY_ACTIVITY_REQUIRED')
  elif cid=='CO-AZ-PROD-005':
   if graph_errors.get('service_principals'):setv('NOT_COLLECTED','Microsoft Graph service-principal evidence could not be collected.',None,'ENTRA_PERMISSION_REQUIRED',[graph_errors['service_principals']])
   else:setv('PASS' if sp else 'NOT_APPLICABLE','Microsoft Entra service principals were collected and are available for governance assessment.',len(sp),'SERVICE_PRINCIPAL_EVIDENCE_COLLECTED' if sp else 'NO_SERVICE_PRINCIPALS',sp[:25])
  elif cid=='CO-AZ-PROD-006':
   if graph_errors.get('service_principals') or graph_errors.get('applications'):setv('NOT_COLLECTED','Credential evidence requires Microsoft Graph Application.Read.All or equivalent readable application evidence.',None,'ENTRA_PERMISSION_REQUIRED')
   else:
    objects=sp+apps;secreted=[z for z in objects if z.get('passwordCredentials')];setv('PASS' if not secreted else 'FAIL','Password credential usage evaluated across collected applications and service principals.',len(secreted),'ENTRA_CREDENTIAL_EVIDENCE_COLLECTED',secreted[:25])
  elif cid=='CO-AZ-PROD-007':
   emergency=[w for w in workloads if isinstance(w.get('break_glass'),dict) and w.get('break_glass',{}).get('defined')]
   setv('PASS' if emergency else 'NOT_COLLECTED','Emergency-access governance requires explicit customer/tenant evidence.',len(emergency),'BREAK_GLASS_EVIDENCE_COLLECTED' if emergency else 'BREAK_GLASS_EVIDENCE_REQUIRED',emergency)
  elif cid=='CO-AZ-PROD-008':
   if graph_errors.get('conditional_access'):setv('NOT_COLLECTED','Conditional Access evidence could not be collected from Microsoft Graph.',None,'ENTRA_PERMISSION_REQUIRED',[graph_errors['conditional_access']])
   else:
    enabled=[z for z in ca if str(z.get('state')).lower() in {'enabled','enabledforreportingbutnotenforced'}];setv('PASS' if enabled else 'FAIL','Conditional Access authentication controls were collected and evaluated.',len(enabled),'CONDITIONAL_ACCESS_EVIDENCE_COLLECTED',enabled[:25])
  elif cid=='CO-AZ-PROD-010':
   enabled=[z for z in plans if str(p(z).get('pricingTier')or z.get('pricingTier')or'').lower()=='standard'];setv('PASS' if plans and enabled else 'FAIL','Microsoft Defender for Cloud pricing plans were collected and evaluated.',{'plans':len(plans),'standard':len(enabled)},'DEFENDER_PLAN_EVIDENCE_COLLECTED',plans)
  elif cid=='CO-AZ-PROD-034':
   if not locks:setv('FAIL','No Azure resource locks were discovered for production-protection evaluation.',0,'RESOURCE_LOCK_EVIDENCE_COLLECTED',[])
   else:setv('PASS','Azure resource locks were collected; lock coverage is present.',len(locks),'RESOURCE_LOCK_EVIDENCE_COLLECTED',locks)
  elif cid=='CO-AZ-PROD-035':
   setv('PASS' if (mgs or subs) else 'FAIL','Management-group/subscription hierarchy evidence was collected and evaluated.',{'management_groups':len(mgs),'subscriptions':len(subs)},'MANAGEMENT_HIERARCHY_EVIDENCE_COLLECTED',mgs+subs)
  elif cid=='CO-AZ-PROD-041':
   configured=[w for w in workloads if w.get('restore_requirement') or w.get('restore_testing_frequency')];setv('PASS' if workloads and len(configured)==len(workloads) else 'NOT_COLLECTED','Restore requirements are evaluated from CloudOpt workload owner evidence.',{'configured':len(configured),'workloads':len(workloads)},'RESTORE_CONTEXT_COMPLETE' if workloads and len(configured)==len(workloads) else 'RESTORE_CONTEXT_REQUIRED',configured)
  elif cid=='CO-AZ-PROD-046':
   configured=[w for w in workloads if w.get('criticality') not in {None,'UNCLASSIFIED'} and w.get('rto_hours') is not None and w.get('rpo_hours') is not None];setv('PASS' if workloads and len(configured)==len(workloads) else 'NOT_COLLECTED','Criticality, RTO and RPO are evaluated from workload owner evidence.',{'configured':len(configured),'workloads':len(workloads)},'WORKLOAD_CONTEXT_COMPLETE' if workloads and len(configured)==len(workloads) else 'CUSTOMER_CONTEXT_REQUIRED',configured)
  elif cid=='CO-AZ-PROD-023' and y.get('outcome')=='PARTIAL':
   # VM management-port evaluation from NSG security rules.
   broad=[]
   for n in nets:
    if t(n)=='microsoft.network/networksecuritygroups':
     for rule in (p(n).get('securityRules')or[]):
      rp=p(rule);port=str(rp.get('destinationPortRange')or'');src=str(rp.get('sourceAddressPrefix')or'');access=str(rp.get('access')or'').lower();direction=str(rp.get('direction')or'').lower()
      if access=='allow' and direction=='inbound' and port in {'22','3389','*'} and src in {'*','Internet','0.0.0.0/0'}:broad.append({'nsg':n.get('id'),'rule':rule})
   setv('PASS' if not broad else 'FAIL','Inbound management-port NSG rules were explicitly evaluated.',len(broad),'NSG_RULES_EVALUATED',broad)
  elif cid in {'CO-AZ-PROD-025','CO-AZ-PROD-026','CO-AZ-PROD-027'} and y.get('outcome')=='PARTIAL':
   setv('PARTIAL','Network relationship evidence was collected, but this composite control still requires topology-policy interpretation.',len(nets),'NETWORK_TOPOLOGY_REVIEW_REQUIRED',nets[:25])
  elif cid=='CO-AZ-PROD-050' and y.get('outcome')=='PARTIAL':setv('PASS' if autoscale else 'FAIL','Azure autoscale settings were explicitly evaluated.',len(autoscale),'AUTOSCALE_EVIDENCE_COLLECTED',autoscale)
  results.append(y)
 counts=Counter(x.get('outcome') for x in results);app=sum(x.get('outcome')!='NOT_APPLICABLE' for x in results);covered=counts['PASS']+counts['FAIL']+counts['PARTIAL'];unresolved=counts['NOT_COLLECTED'];doc={'release':'CloudOpt Azure 0.7.5','generated_at':now(),'results':results,'scores':{'catalogue':len(results),'applicable':app,'covered':covered,'not_applicable':counts['NOT_APPLICABLE'],'not_collected':unresolved,'catalogue_disposition':round((len(results)-unresolved)/len(results)*100,2),'evidence_coverage':round(covered/app*100,2) if app else 100,'counts':dict(counts),'reconciled':sum(counts.values())==len(results)},'collection':f.get('collection'),'unresolved':[{'control_id':x['control_id'],'title':x['title'],'reason':x.get('applicability_reason')} for x in results if x.get('outcome')=='NOT_COLLECTED']};save(LATEST,doc);return doc
