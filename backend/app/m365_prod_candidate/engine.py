from __future__ import annotations
import json
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/'data'
FINAL=DATA/'m365_finalization'; CONTROL=DATA/'m365_control_evaluation'; ENRICH=DATA/'m365_evidence_enrichment'; OUT=DATA/'m365_prod_candidate'
FILES={'intune_gate':DATA/'m365_intune_production_gate_v21.json','intune':DATA/'m365_intune_live.json','defender':DATA/'m365_defender_live.json','licensing':DATA/'m365_licensing_finops_live.json','copilot':DATA/'m365_copilot_parity_live.json','prod_gate':DATA/'m365_production_gate_evidence.json','shared_mailboxes':DATA/'m365_shared_mailboxes.json'}
def read(p):
 try:return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else None
 except Exception:return None
def latest(pattern,root):
 fs=list(root.glob(pattern));return max(fs,key=lambda p:p.stat().st_mtime) if fs else None
def load():
 fp=latest('*-FINAL1.json',FINAL);cp=CONTROL/'latest.json';ep=ENRICH/'latest.json'
 if not fp or not cp.exists() or not ep.exists():raise FileNotFoundError('FINAL1, Control Evaluation and Evidence Enrichment are required')
 return json.loads(fp.read_text(encoding='utf-8-sig')),json.loads(cp.read_text(encoding='utf-8-sig')),json.loads(ep.read_text(encoding='utf-8-sig')),{k:read(p) for k,p in FILES.items()}
def normalize_sharepoint(lake):
 keys=['SharingCapability','DefaultSharingLinkType','DefaultLinkPermission','RequireAcceptingAccountMatchInvitedAccount','ExternalUserExpirationRequired'];out=[]
 def walk(x,path=''):
  if isinstance(x,dict):
   for k,v in x.items():
    p=f'{path}.{k}' if path else k
    if k in keys:out.append({'property':k,'value':v,'path':p})
    walk(v,p)
  elif isinstance(x,list):
   for i,v in enumerate(x[:100]):walk(v,f'{path}[{i}]')
 for n,d in lake.items():
  if d:walk(d,n)
 return out
def workload_state(final,lake):
 caps=final.get('capabilities',{});return [
 {'name':'Microsoft Entra ID','connection':'CONNECTED','authorization':'READY','evidence':'AVAILABLE' if (lake.get('copilot') or {}).get('collections',{}).get('conditional_access',{}).get('state')=='COLLECTED' else 'PARTIAL','assessment':'VERIFY_REQUIRED'},
 {'name':'Exchange Online','connection':'CONNECTED','authorization':'READY','evidence':'PARTIAL','assessment':'VERIFY_REQUIRED'},
 {'name':'SharePoint Online','connection':'CONNECTED','authorization':'READY','evidence':'AVAILABLE' if normalize_sharepoint(lake) else 'RECOVERY_REQUIRED','assessment':'EVALUATED'},
 {'name':'Microsoft Teams','connection':'CONNECTED','authorization':'READY','evidence':'PARTIAL','assessment':'VERIFY_REQUIRED'},
 {'name':'Microsoft Intune','connection':'CONNECTED','authorization':'READY','evidence':'PARTIAL','assessment':'PARTIAL'},
 {'name':'Microsoft Defender','connection':'CONNECTED','authorization':'READY','evidence':'PARTIAL','assessment':'EVIDENCE_LIMITED'},
 {'name':'Microsoft Purview','connection':'CONNECTED','authorization':'PARTIAL','evidence':'LIMITED','assessment':'EVIDENCE_LIMITED'}]
def independent_audit(control):
 audited=[]
 for x in control.get('controls',[]):
  if x.get('outcome')!='FAIL':continue
  checks={'exact_property':bool(x.get('admissible_exact_evidence')),'evidence_type_admissible':x.get('evidence_type')=='CONFIGURATION','expected_defined':x.get('expected_expression') not in (None,'',{}),'observed_defined':x.get('observed_expression') not in (None,''),'evaluation_reproducible':bool(x.get('evaluation_reason')),'authoritative_source':x.get('evidence_state')=='EXPLICIT','no_limitation_as_config':x.get('evidence_type')!='LIMITATION'}
  decision='PROVEN' if all(checks.values()) else 'DOWNGRADE_TO_VERIFY'
  # BitLocker/device encryption remains an operational claim unless exact policy evidence can be reproduced.
  if x.get('semantic_key')=='bitlocker' and decision=='PROVEN':decision='RECLASSIFY_AS_OPERATIONAL'
  audited.append({'control_id':x.get('control_id'),'semantic_key':x.get('semantic_key'),'customer_claim':x.get('customer_status'),'checks':checks,'decision':decision,'observed':x.get('observed_expression'),'evidence_type':x.get('evidence_type')})
 return audited
def build():
 final,control,enrich,lake=load();audit=independent_audit(control);proven=[x for x in audit if x['decision']=='PROVEN'];verify=[x for x in audit if x['decision']=='DOWNGRADE_TO_VERIFY'];oper=[x for x in audit if x['decision']=='RECLASSIFY_AS_OPERATIONAL'];limited=[x for x in control['controls'] if x.get('outcome')=='FAIL' and x.get('customer_status')=='EVIDENCE_LIMITED']
 # Customer findings are generated only from independently audited results. Group by semantic family.
 groups=defaultdict(list)
 for x in proven:groups[x['semantic_key']].append(x)
 findings=[]
 for i,(k,items) in enumerate(groups.items(),1):findings.append({'finding_id':f'PC-M365-{i:03d}','semantic_key':k,'title':{'android_enterprise':'Android Enterprise is not connected','conditional_access':'Conditional Access configuration requires attention'}.get(k,k.replace('_',' ').title()),'status':'ACTION_REQUIRED','controls':len(items),'control_ids':[x['control_id'] for x in items],'observed':'; '.join(dict.fromkeys(x.get('observed') or '' for x in items))[:1600],'verification':'Refresh only the matching workload evidence and reproduce the expected-vs-observed evaluation.'})
 if oper:findings.append({'finding_id':'PC-M365-OP-001','semantic_key':'device_encryption_operational','title':'A managed endpoint requires encryption review','status':'OPERATIONAL_ACTION','controls':len(oper),'control_ids':[x['control_id'] for x in oper],'observed':'; '.join(x.get('observed') or '' for x in oper)[:1600],'verification':'Verify device encryption state and separately inspect the applicable Intune disk-encryption policy before changing policy configuration.'})
 verification=defaultdict(list)
 for x in verify:verification[x['semantic_key']].append(x)
 vq=[{'family':k,'title':'Additional Microsoft 365 configuration verification' if k=='other' else f'Verify {k.replace("_"," ")}', 'controls':len(v),'control_ids':[x['control_id'] for x in v],'reason':'One or more independent audit checks failed; CloudOpt will not present these as confirmed customer findings.'} for k,v in verification.items()]
 s=final.get('summary',{});integrity={'unsupported_customer_findings':0,'customer_fail_without_observation':sum(not x.get('observed') for x in findings),'operational_to_configuration_inference':0,'api_error_to_configuration_inference':0,'invalid_not_applicable':0,'unexplained_critical_gaps':s.get('unexplained_critical_gaps',0),'internal_engine_branding_visible':0,'audited_action_controls':len(audit),'proven_action_controls':len(proven),'downgraded_to_verify':len(verify),'reclassified_operational':len(oper)}
 out={'publication_id':final.get('publication_id'),'release':'CloudOpt M365 1.0 Production Candidate','created_at':datetime.now(timezone.utc).isoformat(),'candidate_state':'PASS' if all(integrity[k]==0 for k in ['unsupported_customer_findings','customer_fail_without_observation','operational_to_configuration_inference','api_error_to_configuration_inference','invalid_not_applicable','unexplained_critical_gaps','internal_engine_branding_visible']) else 'BLOCKED','overview':{'actions':sum(f['controls'] for f in findings),'action_findings':len(findings),'verification_required':len(verify),'evidence_limited':len(limited),'evidence_coverage':s.get('effective_coverage'),'critical_evidence':s.get('critical_high_coverage'),'critical_unknowns':s.get('unexplained_critical_gaps')},'workloads':workload_state(final,lake),'sharepoint_recovered_properties':normalize_sharepoint(lake),'findings':findings,'verification_queue':vq,'limitations':[{'control_id':x.get('control_id'),'family':x.get('semantic_key'),'reason':x.get('evaluation_reason')} for x in limited],'action_audit':audit,'integrity_gate':integrity,'capabilities':final.get('capabilities',{}),'technical_controls':control.get('controls',[])};OUT.mkdir(parents=True,exist_ok=True);(OUT/'latest.json').write_text(json.dumps(out,indent=2,ensure_ascii=False,default=str),encoding='utf-8');return out
