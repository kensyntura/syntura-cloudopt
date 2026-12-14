from __future__ import annotations
import hashlib, html, json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND=Path(__file__).resolve().parents[2]
DATA=BACKEND/'data'; ROOT=DATA/'azure_completion'; REPORTS=ROOT/'reports'
INTEL=DATA/'azure_intelligence'/'latest.json'; ASSESS=DATA/'azure_assessment'/'latest.json'
CANON=DATA/'azure_canonical_evidence'/'latest.json'; PROD=DATA/'azure_production_controls'/'latest.json'
COST=DATA/'azure_cost'/'latest.json'; REMEDIATION=ROOT/'remediation.json'; WORKLOADS=ROOT/'workload_profiles.json'

def now(): return datetime.now(timezone.utc).isoformat()
def read(p,default=None):
    if not p.exists(): return {} if default is None else default
    try: return json.loads(p.read_text(encoding='utf-8-sig'))
    except Exception: return {} if default is None else default

def items(v):
    if isinstance(v,list): return [x for x in v if isinstance(x,dict)]
    if isinstance(v,dict):
        for k in ('items','resources','value','data','results','controls','findings'):
            if isinstance(v.get(k),list): return [x for x in v[k] if isinstance(x,dict)]
    return []
def first(*xs):
    for x in xs:
        y=items(x)
        if y:return y
    return []
def state(x): return str(x.get('outcome') or x.get('status') or x.get('state') or 'NOT_ASSESSED').upper()
def sev(x): return str(x.get('severity') or x.get('risk') or 'INFO').upper()
def dom(x): return str(x.get('domain') or x.get('category') or x.get('pillar') or 'Other')
def label(x): return str(x.get('title') or x.get('name') or x.get('control_name') or x.get('control_id') or 'Untitled control')

def build_azure_report_model():
    i,a,c,p,cost=read(INTEL),read(ASSESS),read(CANON),read(PROD),read(COST)
    inv=c.get('inventory') or {}; ev=c.get('evidence') or {}
    resources=first(inv.get('resources') if isinstance(inv,dict) else None,ev.get('resources') if isinstance(ev,dict) else None,c.get('resources'))
    controls=first(p.get('results'),p.get('controls'),a.get('results'),a.get('controls'))
    outcomes=Counter(state(x) for x in controls); failed=Counter(sev(x) for x in controls if state(x)=='FAIL')
    by_type=Counter(str(x.get('type') or 'unknown').lower() for x in resources)
    by_region=Counter(str(x.get('location') or 'unknown').lower() for x in resources)
    by_rg=Counter(str(x.get('resourceGroup') or x.get('resource_group') or 'unknown').lower() for x in resources)
    subs=sorted({str(x.get('subscriptionId') or x.get('subscription_id')) for x in resources if x.get('subscriptionId') or x.get('subscription_id')})
    domains=defaultdict(lambda:{'total':0,'pass':0,'fail':0,'limited':0,'not_applicable':0})
    findings=[]; limits=[]
    for x in controls:
        d=dom(x); s=state(x); z=domains[d]; z['total']+=1
        if s=='PASS':z['pass']+=1
        elif s=='FAIL':z['fail']+=1
        elif s in {'NOT_APPLICABLE','OUT_OF_SCOPE','OUT_OF_SCOPE_PROVIDER'}:z['not_applicable']+=1
        else:z['limited']+=1;limits.append(x)
        if s=='FAIL': findings.append({'id':x.get('cloudopt_id') or x.get('control_id') or x.get('id'),'title':label(x),'domain':d,'severity':sev(x),'observed':x.get('observed') or x.get('reason'),'evidence_source':x.get('evidence_source') or x.get('source'),'recommendation':x.get('remediation') or x.get('recommendation') or 'Validate business context and remediate the control gap.','confidence':x.get('confidence') or 'MEDIUM'})
    for z in domains.values():
        assessed=z['pass']+z['fail'];z['posture']=round(z['pass']/assessed*100,1) if assessed else None;z['evidence_coverage']=round(assessed/z['total']*100,1) if z['total'] else 0
    scores=p.get('scores') or a.get('scores') or {}; executive=i.get('executive') or {}
    cost_model={'status':cost.get('status') or ('COLLECTED' if cost else 'NOT_COLLECTED'),'currency':cost.get('currency'),'actual_cost_records':cost.get('actual_cost_records',len(items(cost.get('records')))),'current_period_cost':cost.get('current_period_cost'),'provider_estimated_savings':cost.get('provider_estimated_savings'),'cloudopt_verified_annual_savings':cost.get('cloudopt_verified_annual_savings'),'realized_savings':cost.get('realized_savings'),'note':'Savings are not inferred without cost or utilization evidence.'}
    rank={'CRITICAL':0,'HIGH':1,'MEDIUM':2,'LOW':3,'INFO':4}
    return {'schema_version':'cloudopt.azure.report.v1','release':'CloudOpt Azure 0.7.2','generated_at':now(),'source':{'canonical_release':c.get('release'),'assessment_id':a.get('assessment_id'),'intelligence_release':i.get('release')},'executive_summary':{'posture':executive.get('posture',scores.get('posture')),'evidence_coverage':executive.get('evidence_coverage',scores.get('evidence_coverage')),'subscriptions_assessed':len(subs),'resources_discovered':len(resources),'resource_groups':len(by_rg),'controls_evaluated':len(controls),'outcomes':dict(outcomes),'failed_by_severity':dict(failed),'top_priorities':sorted(findings,key=lambda x:rank.get(x['severity'],9))[:10]},'estate':{'subscription_ids':subs,'resource_count':len(resources),'resource_group_count':len(by_rg),'by_resource_type':dict(by_type.most_common()),'by_region':dict(by_region.most_common()),'by_resource_group':dict(by_rg.most_common()),'resources':resources},'assessment':{'domains':dict(sorted(domains.items())),'outcomes':dict(outcomes),'scores':scores},'findings':findings,'limitations':limits,'governance':{'domains':{k:v for k,v in domains.items() if any(t in k.lower() for t in ('govern','policy','tag'))}},'security':{'domains':{k:v for k,v in domains.items() if any(t in k.lower() for t in ('security','identity','network','defender'))}},'cost_optimization':cost_model,'workloads':read(WORKLOADS,[]),'remediation':read(REMEDIATION,{'plans':[]}).get('plans',[]),'reporting_principles':['Missing evidence is not converted into failure.','Posture and evidence coverage are independent.','Savings require evidence.','Reports are frozen to identified inputs.']}

def esc(v): return html.escape(str('' if v is None else v))
def table(headers,rows): return '<table><tr>'+''.join(f'<th>{esc(x)}</th>' for x in headers)+'</tr>'+''.join('<tr>'+''.join(f'<td>{esc(v)}</td>' for v in r)+'</tr>' for r in rows)+'</table>'
def page(title,body,model):
    css='body{font-family:Segoe UI,Arial;margin:0;color:#14213d;background:#f6f8fc}.cover{background:linear-gradient(135deg,#07152f,#1f5fbf);color:white;padding:55px}main{padding:30px;max-width:1180px;margin:auto}section{background:white;padding:22px;margin-bottom:18px;border-radius:12px}table{border-collapse:collapse;width:100%;font-size:12px}th,td{padding:8px;border-bottom:1px solid #dfe5ef;text-align:left}th{background:#153d6f;color:white}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.metric{background:#edf4ff;padding:18px}.metric b{display:block;font-size:26px}'
    return f'<!doctype html><meta charset="utf-8"><title>{esc(title)}</title><style>{css}</style><header class="cover"><div>SYNTURA CLOUDOPT</div><h1>{esc(title)}</h1><p>Generated {esc(model["generated_at"])}</p></header><main>{body}</main>'
def executive(model):
    e=model['executive_summary']; metrics=''.join(f'<div class="metric"><b>{esc(v)}</b>{k}</div>' for k,v in [('Posture',e.get('posture')),('Evidence coverage',e.get('evidence_coverage')),('Resources',e['resources_discovered']),('Subscriptions',e['subscriptions_assessed'])])
    priorities=table(['Severity','Domain','Finding','Recommendation'],[[x['severity'],x['domain'],x['title'],x['recommendation']] for x in e['top_priorities']])
    domains=table(['Domain','Posture','Coverage','Pass','Fail','Limited'],[[k,v['posture'],v['evidence_coverage'],v['pass'],v['fail'],v['limited']] for k,v in model['assessment']['domains'].items()])
    return page('Azure Assessment & Optimization Report',f'<section><div class="metrics">{metrics}</div><p>Missing evidence is disclosed, not converted into failure.</p></section><section><h2>Top priorities</h2>{priorities}</section><section><h2>Domains</h2>{domains}</section>',model)
def raw_page(title,content,model): return page(title,f'<section><pre style="white-space:pre-wrap">{esc(json.dumps(content,indent=2,default=str))}</pre></section>',model)
def generate_azure_reports():
    model=build_azure_report_model();REPORTS.mkdir(parents=True,exist_ok=True);stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    docs={'executive':('Executive Azure Assessment',executive(model)),'technical':('Azure Technical Findings',raw_page('Azure Technical Findings',{'estate':model['estate'],'findings':model['findings'],'limitations':model['limitations']},model)),'estate':('Azure Estate Inventory',raw_page('Azure Estate Inventory',model['estate'],model)),'governance':('Azure Governance Report',raw_page('Azure Governance Report',model['governance'],model)),'security':('Azure Security Report',raw_page('Azure Security Report',model['security'],model)),'cost':('Azure Cost & Optimization',raw_page('Azure Cost & Optimization',model['cost_optimization'],model)),'remediation':('Azure Remediation Roadmap',raw_page('Azure Remediation Roadmap',model['remediation'],model)),'coverage':('Azure Evidence Coverage',raw_page('Azure Evidence Coverage',{'domains':model['assessment']['domains'],'limitations':model['limitations'],'principles':model['reporting_principles']},model))}
    manifest=[]
    for kind,(title,content) in docs.items():
        name=f'{stamp}-{kind}.html';path=REPORTS/name;path.write_text(content,encoding='utf-8');manifest.append({'report_id':hashlib.sha256(name.encode()).hexdigest()[:12],'type':kind,'title':title,'file_name':name,'generated_at':model['generated_at'],'path':str(path),'media_type':'text/html'})
    name=f'{stamp}-report-model.json';path=REPORTS/name;path.write_text(json.dumps(model,indent=2,ensure_ascii=False,default=str),encoding='utf-8');manifest.append({'report_id':hashlib.sha256(name.encode()).hexdigest()[:12],'type':'model','title':'Azure Report Data Model','file_name':name,'generated_at':model['generated_at'],'path':str(path),'media_type':'application/json'})
    (REPORTS/'manifest.json').write_text(json.dumps({'reports':manifest},indent=2),encoding='utf-8');return manifest
