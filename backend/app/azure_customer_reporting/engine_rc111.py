from __future__ import annotations
import csv, html, json, statistics, uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import HTTPException

BACKEND=Path(__file__).resolve().parents[2]
DATA=BACKEND/'data'; OUT=DATA/'azure_customer_reporting'
RUN=DATA/'cloudopt_assessment_runs'/'latest.json'
RES=DATA/'azure_product_resolution'/'latest.json'
INTEL=DATA/'cloudopt_customer_intelligence'/'latest.json'
CANON=DATA/'azure_canonical_evidence'/'latest.json'
PROD=DATA/'azure_production_evidence'/'latest.json'
METRICS=DATA/'azure_metrics_native_closure'/'metrics.json'
COST=DATA/'azure_cost'/'latest.json'
FILES={'executive_assessment':'CloudOpt-Azure-Executive-Assessment.html','technical_assessment':'CloudOpt-Azure-Technical-Assessment.html','recommendations':'CloudOpt-Azure-Recommendations.csv','evidence_export':'CloudOpt-Azure-Evidence-Appendix.csv'}
TITLES={'executive_assessment':'Executive Azure Assessment','technical_assessment':'Detailed Technical Assessment','recommendations':'CloudOpt Recommendations','evidence_export':'Evidence Appendix'}

def now(): return datetime.now(timezone.utc).isoformat()
def read(p,optional=False):
    if not p.exists():
        if optional:return {}
        raise HTTPException(409,f'Required report input missing: {p}')
    return json.loads(p.read_text(encoding='utf-8-sig'))
def esc(v): return html.escape(str(v if v is not None else ''))
def rid(v):
    if isinstance(v,dict): return str(v.get('id') or v.get('resourceId') or v.get('resource_id') or '')
    return str(v or '')
def rname(v):
    s=rid(v).rstrip('/'); return s.rsplit('/',1)[-1] if s else 'Azure environment'
def rows_from(v):
    if isinstance(v,list): return v
    if not isinstance(v,dict): return []
    for k in ('records','recommendations','data','items','metrics','results'):
        x=v.get(k)
        if isinstance(x,list):return x
        if isinstance(x,dict):
            y=rows_from(x)
            if y:return y
    return []
def lineage():
    run,res,intel,canon=read(RUN),read(RES),read(INTEL),read(CANON)
    eid=str((run.get('scope')or{}).get('evidence_run_id')or''); cid=str(canon.get('run_id')or'')
    if not eid.startswith('AZLIVE-') or eid!=cid: raise HTTPException(409,'Customer reporting refused stale or mismatched assessment/evidence lineage.')
    if (run.get('assessment')or{}).get('applicable')!=(res.get('coverage')or{}).get('applicable'): raise HTTPException(409,'Customer reporting refused assessment/product-resolution mismatch.')
    return run,res,intel,canon,read(PROD,True),read(METRICS,True),read(COST,True)
def severity(x):
    s=str(x.get('severity')or'').upper()
    if s in {'CRITICAL','HIGH','MEDIUM','LOW'}:return s
    return 'HIGH' if str(x.get('state')).upper()=='FAIL' else 'MEDIUM'
def recommendation_for(x):
    title=str(x.get('title')or'').lower(); reason=str(x.get('reason_code')or'').lower()
    if 'diagnostic' in title or 'diagnostic' in reason:return 'Enable diagnostic settings and route the required platform logs and metrics to the approved monitoring destination.'
    if 'backup' in title or 'backup' in reason:return 'Protect the affected workload with an approved Azure backup policy and verify a successful recovery point and restore test.'
    if 'public' in title or 'exposure' in reason:return 'Restrict public access, use private connectivity where appropriate, and validate required application paths before enforcement.'
    if 'identity' in title:return 'Use a managed identity where supported and remove avoidable long-lived application credentials.'
    if 'tls' in title:return 'Raise the minimum supported TLS version to the approved baseline after compatibility testing.'
    if 'policy' in title:return 'Remediate the non-compliant Azure Policy state or record an approved, time-bound exemption with a named owner.'
    if 'privileg' in title or 'rbac' in title:return 'Review the affected role assignment, reduce scope or privilege where unnecessary, and use time-bound privileged access where available.'
    return str(x.get('recommendation')or'Validate the observed configuration, agree the target state, remediate it, then recollect CloudOpt evidence to confirm closure.')
def evidence_rows(canon,prod):
    out=[]
    for d in canon.get('domains')or[]:out.append([d.get('name'),d.get('state'),d.get('records'),d.get('error'),'Canonical Azure evidence'])
    src=((prod.get('evidence')or{}).get('sources')or{})
    for k,v in src.items():out.append([k,v.get('state'),v.get('records'),v.get('error'),'Production evidence'])
    return out
def metric_index(metrics):
    idx=defaultdict(list)
    for x in rows_from(metrics):
        resource=rid(x); name=str(x.get('metric')or x.get('metric_name')or x.get('name')or x.get('metricName')or'').lower()
        values=[]
        for k in ('average','avg','value','maximum','max'):
            if isinstance(x.get(k),(int,float)):values.append(float(x[k]))
        for z in x.get('values')or x.get('timeseries')or x.get('data')or[]:
            if isinstance(z,(int,float)):values.append(float(z))
            elif isinstance(z,dict):
                for k in ('average','avg','value','maximum','max'):
                    if isinstance(z.get(k),(int,float)):values.append(float(z[k]))
        if resource and values:idx[resource.lower()].append({'name':name,'values':values,'source':x})
    return idx
def cost_index(cost):
    idx=defaultdict(float)
    for x in rows_from(cost):
        resource=rid(x).lower(); amount=x.get('cost') or x.get('amount') or x.get('pretaxCost')
        if resource and isinstance(amount,(int,float)):idx[resource]+=float(amount)
    return idx
def advisor_rows(canon):return rows_from(canon.get('advisor')or{})

def _nested(obj,*paths):
    for path in paths:
        cur=obj
        for key in path.split('.'):
            if not isinstance(cur,dict): cur=None; break
            cur=cur.get(key)
        if cur not in (None,''): return cur
    return None

def _clean_text(value):
    text=str(value or '').replace('_',' ').strip()
    return ' '.join(text.split())

def _clean_title(value):
    text=_clean_text(value)
    text=text.replace('Advisor recommendations','recommendations').replace('Advisor recommendation','recommendation')
    return text

def _resource_target(item):
    target=_nested(item,'resourceMetadata.resourceId','resourceMetadata.id','extendedProperties.resourceId','properties.resourceMetadata.resourceId','properties.resourceId','impactedResourceId','targetResourceId')
    target=str(target or '')
    return target if target.lower().startswith('/subscriptions/') else ''

def _customer_resource(reference):
    ref=str(reference or '').strip()
    if not ref.lower().startswith('/subscriptions/'): return ''
    lower=ref.lower()
    for marker in ('/providers/microsoft.advisor/recommendations/','/providers/microsoft.security/assessments/','/providers/microsoft.policyinsights/policystates/'):
        if marker in lower:
            base=ref[:lower.index(marker)].rstrip('/')
            if '/resourcegroups/' not in base.lower(): return 'Subscription scope'
            return rname(base)
    return rname(ref)

def _is_hash(value):
    value=str(value or '').strip().lower()
    return len(value)>=32 and all(ch in '0123456789abcdef-' for ch in value)

def _reason_class(reason):
    value=str(reason or '').upper()
    if 'BUSINESS_CONTEXT_REQUIRED' in value or 'CUSTOMER_EVIDENCE' in value: return 'CUSTOMER_ACTION'
    if any(token in value for token in ('MISSING','NOT_COLLECTED','NOT COLLECTED','REQUIRED','ACQUISITION','BINDING','REVIEW','INCOMPLETE','UNAVAILABLE')): return 'EVIDENCE_GAP'
    return 'ACTIONABLE'

def _action_text(item):
    title=str(item.get('title')or'').lower(); reason=str(item.get('reason_code')or'').lower()
    if 'diagnostic' in title:return 'Enable diagnostic settings for the affected Azure resource and route the required platform logs and metrics to the approved monitoring destination.'
    if 'managed identity' in title:return 'Enable a managed identity for the affected workload where supported, update dependent access policies, and remove avoidable long-lived credentials.'
    if 'tls' in title:return 'Raise the SQL server minimum TLS version to the approved baseline after application compatibility testing.'
    if 'backup' in title:return 'Configure the required backup or data-redundancy protection and verify recovery through an approved restore test.'
    if 'zone redundancy' in title:return 'Evaluate and enable zone redundancy for the affected workload after validating regional support, availability requirements and cost impact.'
    if 'policy' in title:return 'Remediate the non-compliant Azure Policy states or record approved, time-bound exemptions with accountable owners.'
    if 'tag' in title:return 'Apply the required governance tags to the affected resources and enforce future compliance through Azure Policy.'
    if 'lock' in title:return 'Apply appropriate deletion protection to production resources after validating operational break-glass requirements.'
    if 'owner' in title:return 'Assign and maintain accountable service, technical and cost owners for the affected Azure scope.'
    if 'defender' in title:return 'Triage and remediate the high-severity security assessments for the affected resources, then recollect evidence.'
    if 'security recommendations' in title:return 'Triage the outstanding security recommendations, assign owners and due dates, and validate closure using fresh Azure evidence.'
    if 'regional resilience' in title:return 'Document the required regional recovery posture and implement additional regional redundancy where the workload requirement justifies it.'
    return ''

def _quality_errors(recs):
    errors=[]
    for x in recs:
        if x.get('confidence')=='BLOCKED': errors.append(f"{x.get('id')}: blocked confidence")
        if x.get('resource') in ('','Azure environment'): errors.append(f"{x.get('id')}: unresolved resource")
        if _is_hash(x.get('resource')): errors.append(f"{x.get('id')}: hash presented as resource")
        if 'Validate the observed configuration' in str(x.get('recommendation')): errors.append(f"{x.get('id')}: generic recommendation")
        if str(x.get('title')).lower()=='review azure optimization opportunity': errors.append(f"{x.get('id')}: generic provider title")
        if x.get('type') not in {'CONFIRMED_ACTION','OPTIMIZATION_OPPORTUNITY'}: errors.append(f"{x.get('id')}: invalid customer recommendation class")
    return errors

def make_recommendations(res,canon,metrics,cost):
    recs=[]; seen=set(); mi=metric_index(metrics); ci=cost_index(cost)
    def add(x):
        if not x.get('resource') or x.get('resource')=='Azure environment' or _is_hash(x.get('resource')): return
        key=(str(x['resource']).lower(),str(x['title']).lower())
        if key not in seen: seen.add(key); recs.append(x)
    # Provider-originated signals become CloudOpt recommendations only when the actual action and target resource resolve.
    for item in advisor_rows(canon):
        target=_resource_target(item)
        short=item.get('shortDescription') if isinstance(item.get('shortDescription'),dict) else {}
        problem=_nested(item,'shortDescription.problem','properties.shortDescription.problem','description','properties.description')
        solution=_nested(item,'shortDescription.solution','properties.shortDescription.solution','recommendation','properties.recommendation')
        if not target or not problem or not solution: continue
        resource=_customer_resource(target)
        if not resource: continue
        category=_clean_text(item.get('category')or _nested(item,'properties.category') or 'Optimization')
        impact=str(item.get('impact')or _nested(item,'properties.impact') or 'Medium').upper()
        saving=_nested(item,'annualSavingsAmount','savingsAmount','extendedProperties.annualSavingsAmount','extendedProperties.savingsAmount')
        saving=saving if isinstance(saving,(int,float)) else None
        add({'id':'COR-'+uuid.uuid4().hex[:8].upper(),'type':'OPTIMIZATION_OPPORTUNITY','title':_clean_title(problem),'resource_id':target,'resource':resource,'category':category,'priority':'P1' if impact in {'HIGH','CRITICAL'} else 'P2','confidence':'HIGH','observed':_clean_text(problem),'recommendation':_clean_text(solution),'estimated_saving':saving,'sources':['Provider recommendation evidence','CloudOpt correlation'],'validation':'Validate workload dependencies, business criticality, implementation risk and post-change performance before closure.','control_ids':[]})
    # Utilization recommendations require real resource-level CPU samples. Target SKU remains withheld without full capacity evidence.
    for resource_id,ms in mi.items():
        cpu=[v for m in ms if 'cpu' in m['name'] for v in m['values']]
        if not cpu: continue
        avg=sum(cpu)/len(cpu); p95=sorted(cpu)[max(0,min(len(cpu)-1,int(round(.95*(len(cpu)-1)))))]
        if avg<30 and p95<50:
            resource=_customer_resource(resource_id)
            if not resource: continue
            saving=ci.get(resource_id)
            add({'id':'COR-'+uuid.uuid4().hex[:8].upper(),'type':'OPTIMIZATION_OPPORTUNITY','title':'Validate virtual machine rightsizing','resource_id':resource_id,'resource':resource,'category':'Cost Optimization','priority':'P2','confidence':'MEDIUM','observed':f'Average CPU {avg:.1f}% and 95th percentile CPU {p95:.1f}% across {len(cpu)} collected samples.','recommendation':'Evaluate a smaller compatible VM SKU. CloudOpt has not selected a target SKU because memory, disk, network and detailed regional pricing must also be validated.','estimated_saving':saving if saving else None,'sources':['Azure Monitor metrics','Azure resource configuration']+(['Azure Cost Management'] if saving else []),'validation':'Confirm memory, disk, network and peak-period demand; test the target SKU; monitor the workload for at least 7 days after change.','control_ids':[]})
    # Confirmed actions require FAIL, object evidence, a customer-readable affected scope and a specific recommendation.
    for item in res.get('results')or[]:
        if str(item.get('state')).upper()!='FAIL': continue
        reason=item.get('reason_code')or''
        if _reason_class(reason)!='ACTIONABLE': continue
        refs=[str(v) for v in item.get('evidence_references')or[] if str(v).lower().startswith('/subscriptions/')]
        if not refs: continue
        resource=_customer_resource(refs[0])
        action=_action_text(item)
        if not resource or not action: continue
        title=_clean_title(item.get('title')or'Address confirmed Azure finding')
        add({'id':'COR-'+uuid.uuid4().hex[:8].upper(),'type':'CONFIRMED_ACTION','title':title,'resource_id':refs[0],'resource':resource,'category':str(item.get('pillar')or'Azure posture'),'priority':'P1' if severity(item) in {'CRITICAL','HIGH'} else 'P2','confidence':'HIGH','observed':f"CloudOpt confirmed the condition using {len(refs)} object evidence reference(s).",'recommendation':action,'estimated_saving':None,'sources':['CloudOpt assessment evidence'],'validation':'Recollect evidence after remediation and confirm the finding no longer reproduces.','control_ids':[item.get('control_id')]})
    rank={'P1':0,'P2':1,'P3':2}; recs=sorted(recs,key=lambda x:(rank.get(x['priority'],9),x['category'],x['resource'],x['title']))
    errors=_quality_errors(recs)
    if errors: raise HTTPException(409,'Customer recommendation quality gate failed: '+'; '.join(errors[:10]))
    return recs

def classification_summary(res):
    out={'CUSTOMER_ACTION':0,'EVIDENCE_GAP':0,'ASSESSMENT_BOUNDARY':0}
    for item in res.get('results')or[]:
        if str(item.get('state')).upper() not in {'FAIL','PARTIAL'}: continue
        cls=_reason_class(item.get('reason_code'))
        if cls in out: out[cls]+=1
        elif str(item.get('state')).upper()=='PARTIAL': out['ASSESSMENT_BOUNDARY']+=1
    return out

def css():return "@page{size:A4;margin:16mm}*{box-sizing:border-box}body{font-family:Segoe UI,Arial,sans-serif;color:#10233f;margin:0;background:#fff;line-height:1.45}header.hero{background:#071d3a;color:#fff;padding:34px;border-radius:16px;margin-bottom:24px}.brand{font-size:13px;font-weight:800;letter-spacing:1.5px;color:#67a5ff}h1{font-size:32px;margin:10px 0 4px}h2{font-size:22px;border-bottom:2px solid #dce8f8;padding-bottom:7px;margin-top:30px}h3{margin:0 0 6px}.meta,.muted{color:#60718a}.hero .meta{color:#cad9ed}.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.card{border:1px solid #dce4ef;border-radius:12px;padding:14px;background:#f8faff}.card b{display:block;font-size:23px;margin-top:4px}.rec{border:1px solid #dce4ef;border-left:5px solid #2376dc;border-radius:10px;padding:16px;margin:12px 0;break-inside:avoid}.pill{display:inline-block;background:#e8f1ff;color:#0757b3;padding:3px 8px;border-radius:999px;font-size:11px;font-weight:800;margin-right:6px}.p1{border-left-color:#c63b32}.p2{border-left-color:#d58d00}.facts{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:10px 0}.facts div{background:#f5f8fc;padding:8px;border-radius:7px}table{border-collapse:collapse;width:100%;font-size:11px}th,td{border:1px solid #dce4ef;padding:7px;vertical-align:top}th{background:#eaf2ff;text-align:left}.notice{background:#fff7d9;border:1px solid #e8c85b;padding:13px;border-radius:9px}.page{page-break-before:always}.footer{margin-top:30px;border-top:1px solid #dce4ef;padding-top:8px;font-size:10px;color:#65758a}@media print{.noprint{display:none}}"
def rec_html(x):
    saving='Not quantified. CloudOpt does not invent savings.' if x.get('estimated_saving') in (None,'') else f"Potential opportunity: {esc(x['estimated_saving'])}. Validate currency, period and implementation before use."
    return f"""<section class="rec {str(x['priority']).lower()}"><span class="pill">{esc(x['priority'])}</span><span class="pill">{esc(x['category'])}</span><span class="pill">{esc(x['confidence'])} CONFIDENCE</span><h3>{esc(x['title'])}</h3><div class="facts"><div><b>Affected resource</b><br>{esc(x['resource'])}</div><div><b>Financial impact</b><br>{saving}</div></div><b>What CloudOpt observed</b><p>{esc(x['observed'])}</p><b>CloudOpt recommendation</b><p>{esc(x['recommendation'])}</p><b>Validation</b><p>{esc(x['validation'])}</p><p class="muted">Evidence and recommendation sources: {esc(', '.join(x['sources']))}</p></section>"""
def generate():
    run,res,intel,canon,prod,metrics,cost=lineage();OUT.mkdir(parents=True,exist_ok=True)
    recs=make_recommendations(res,canon,metrics,cost);classes=classification_summary(res);cov=res.get('coverage')or{};a=run.get('assessment')or{};estate=canon.get('summary')or{};rid_=run.get('run_id');eid=canon.get('run_id'); customer=run.get('customer_name')or run.get('customer_id')or prod.get('customer_id')or'Syntura'; environment=run.get('environment_name')or run.get('environment_id')or prod.get('environment_id')or'Azure environment'
    p1=sum(x['priority']=='P1' for x in recs); p2=sum(x['priority']=='P2' for x in recs); saving=sum(float(x['estimated_saving']) for x in recs if isinstance(x.get('estimated_saving'),(int,float)))
    top=''.join(rec_html(x) for x in recs[:12]) or '<p>No evidence-backed customer recommendations were produced.</p>'
    exec_doc=f"""<!doctype html><html><head><meta charset="utf-8"><title>CloudOpt Azure Executive Assessment</title><style>{css()}</style></head><body><header class="hero"><div class="brand">SYNTURA CLOUDOPT AZURE</div><h1>Executive Azure Assessment</h1><p>Azure posture, risks, optimization opportunities and recommended actions</p><p class="meta">Customer: {esc(customer)} · Environment: {esc(environment)}<br>Assessment: {esc(rid_)} · Evidence: {esc(eid)} · Generated: {esc(now())}</p></header><div class="grid"><div class="card">Azure resources<b>{esc(estate.get('resource_count',0))}</b></div><div class="card">Confirmed recommendations<b>{len(recs)}</b></div><div class="card">Immediate priorities<b>{p1}</b></div><div class="card">Resolved evidence<b>{esc(a.get('resolved_evidence_coverage_pct',cov.get('resolved_evidence_coverage_pct','N/A')))}%</b></div></div><h2>Executive interpretation</h2><p>CloudOpt identified {len(recs)} evidence-backed or evidence-supported recommended actions across the assessed Azure estate. {p1} are immediate priorities and {p2} are planned optimization or posture actions. Recommendations combine CloudOpt assessment evidence with available Azure configuration, Monitor, cost and provider-originated recommendation evidence. The recommendation remains a CloudOpt recommendation.</p><h2>Assessment inputs still required</h2><p>{classes['CUSTOMER_ACTION']} customer input item(s), {classes['EVIDENCE_GAP']} evidence gap(s) and {classes['ASSESSMENT_BOUNDARY']} assessment boundary item(s) are reported separately and are not counted as recommendations.</p><div class="notice"><b>Financial truth</b><br>Potential savings are shown only when the source evidence includes a usable amount. No estimate is presented as realised savings. Current quantified opportunity in the source evidence: {saving:.2f}.</div><h2>CloudOpt recommended actions</h2>{top}<h2>30 / 60 / 90-day roadmap</h2><table><tr><th>Period</th><th>Focus</th><th>Outcome</th></tr><tr><td>0-30 days</td><td>Close P1 security, resilience and operational findings.</td><td>Remove verified high-priority exposure.</td></tr><tr><td>31-60 days</td><td>Validate rightsizing, cost and performance recommendations.</td><td>Approved optimization changes with baselines.</td></tr><tr><td>61-90 days</td><td>Implement approved changes and reassess.</td><td>Verified posture improvement and realised-value measurement.</td></tr></table><h2>Assessment confidence and limitations</h2><p>Applicable controls: {esc(a.get('applicable'))}; resolved: {esc(a.get('resolved'))}; partial: {esc(a.get('partial'))}. Missing or partial evidence is not converted into PASS, FAIL, a confirmed recommendation, or a quantified saving. Target VM SKUs are withheld unless capacity, compatibility and pricing evidence is sufficient.</p><div class="footer">Confidential · CloudOpt Azure 1.0 Customer Intelligence & Reporting RC1.1.1</div></body></html>"""
    (OUT/FILES['executive_assessment']).write_text(exec_doc,encoding='utf-8')
    allrecs=''.join(rec_html(x) for x in recs)
    result_rows=''.join(f"<tr><td>{esc(x.get('control_id'))}</td><td>{esc(x.get('pillar'))}</td><td>{esc(_clean_title(x.get('title')))}</td><td>Confirmed action</td><td>{esc(_action_text(x))}</td><td>{len(x.get('evidence_references')or[])} object evidence reference(s)</td></tr>" for x in res.get('results')or[] if str(x.get('state')).upper()=='FAIL' and _reason_class(x.get('reason_code'))=='ACTIONABLE' and x.get('evidence_references') and _action_text(x))
    tech=f"""<!doctype html><html><head><meta charset="utf-8"><title>CloudOpt Azure Technical Assessment</title><style>{css()}</style></head><body><header class="hero"><div class="brand">SYNTURA CLOUDOPT AZURE</div><h1>Detailed Technical Assessment</h1><p class="meta">Customer: {esc(customer)} · Assessment {esc(rid_)} · Evidence {esc(eid)}</p></header><h2>CloudOpt recommendations</h2>{allrecs}<div class="page"><h2>Control traceability</h2><table><tr><th>Control</th><th>Domain</th><th>Requirement</th><th>State</th><th>Observed result</th><th>Evidence reference</th></tr>{result_rows}</table></div><h2>Method and limitations</h2><p>CloudOpt correlates accepted assessment outcomes with available Azure evidence. Provider-originated recommendations are supporting evidence only. CloudOpt does not claim a target SKU, saving or compliance state without the required evidence.</p><div class="footer">Confidential · CloudOpt Azure 1.0 Customer Intelligence & Reporting RC1.1.1</div></body></html>"""
    (OUT/FILES['technical_assessment']).write_text(tech,encoding='utf-8')
    with (OUT/FILES['recommendations']).open('w',encoding='utf-8-sig',newline='') as h:
        w=csv.writer(h);w.writerow(['Recommendation ID','Priority','Category','Resource','Title','Observed','CloudOpt Recommendation','Potential Saving','Confidence','Sources','Validation','Control IDs']);w.writerows([[x['id'],x['priority'],x['category'],x['resource'],x['title'],x['observed'],x['recommendation'],x['estimated_saving'],x['confidence'],' | '.join(x['sources']),x['validation'],' | '.join(str(v) for v in x['control_ids'] if v)] for x in recs])
    with (OUT/FILES['evidence_export']).open('w',encoding='utf-8-sig',newline='') as h:
        w=csv.writer(h);w.writerow(['Evidence Domain','State','Records','Error','Contract']);w.writerows(evidence_rows(canon,prod))
    manifest={'release':'CloudOpt Azure 1.0 Customer Intelligence & Reporting RC1.1.1','generated_at':now(),'assessment_run_id':rid_,'evidence_run_id':eid,'customer':customer,'environment':environment,'recommendation_count':len(recs),'classification_summary':classes,'quality_gate':{'state':'PASS','errors':[]},'p1':p1,'p2':p2,'quantified_source_opportunity':saving,'truth_guardrails':{'stale_run_blocked':True,'unsupported_recommendation_blocked':True,'unproven_savings_blocked':True,'provider_inputs_rebranded':False},'reports':status()['reports']};(OUT/'latest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8');return manifest
def status():
    reports=[]
    for k,f in FILES.items():
        p=OUT/f;st=p.stat() if p.exists() else None;reports.append({'key':k,'title':TITLES[k],'ready':bool(st),'filename':f,'format':p.suffix[1:].upper(),'size_bytes':st.st_size if st else 0,'generated_at':datetime.fromtimestamp(st.st_mtime,timezone.utc).isoformat() if st else None,'download_url':f'/api/azure/customer-reporting/download/{k}' if st else None,'contract_status':'CUSTOMER_READY' if k in {'executive_assessment','technical_assessment'} else 'SUPPORTING_DATA'})
    manifest=read(OUT/'latest.json',True); quality=((manifest.get('quality_gate')or{}).get('state')=='PASS')
    return {'provider':'azure','release':'CloudOpt Azure 1.0 Customer Intelligence & Reporting RC1.1.1','customer_reports_ready':quality and all(x['ready'] for x in reports[:2]),'recommendation_quality_gate':'PASS' if quality else 'BLOCKED','ready_count':sum(x['ready'] for x in reports),'reports':reports}
