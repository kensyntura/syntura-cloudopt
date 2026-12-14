from __future__ import annotations
import csv, html, json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND=Path(__file__).resolve().parents[2]
FINAL=BACKEND/'data'/'m365_finalization'
REPORTS=BACKEND/'data'/'reports'

def latest_final():
    fs=list(FINAL.glob('*-FINAL1.json'))
    if not fs: raise FileNotFoundError('No M365 FINAL1 publication found')
    return max(fs,key=lambda p:p.stat().st_mtime)

def load_final(path:Path|None=None):
    p=path or latest_final(); return json.loads(p.read_text(encoding='utf-8-sig')),p

def sev_rank(s): return {'CRITICAL':0,'HIGH':1,'MEDIUM':2,'LOW':3,'INFO':4}.get(str(s).upper(),9)

def build_model(path:Path|None=None):
    d,p=load_final(path); controls=d.get('controls') or []
    fails=sorted([x for x in controls if x.get('outcome')=='FAIL'],key=lambda x:(sev_rank(x.get('severity')),x.get('domain',''),x.get('title','')))
    passes=[x for x in controls if x.get('outcome')=='PASS']
    limits=[x for x in controls if x.get('outcome') not in {'PASS','FAIL','NOT_APPLICABLE','OUT_OF_SCOPE_PROVIDER'}]
    domains={}
    for x in controls:
        dom=x.get('domain') or 'Other'; z=domains.setdefault(dom,{'total':0,'pass':0,'fail':0,'limited':0,'na':0})
        if x.get('outcome')=='OUT_OF_SCOPE_PROVIDER': continue
        z['total']+=1
        if x.get('outcome')=='PASS':z['pass']+=1
        elif x.get('outcome')=='FAIL':z['fail']+=1
        elif x.get('outcome')=='NOT_APPLICABLE':z['na']+=1
        else:z['limited']+=1
    executive=[]
    for x in fails[:12]:
        executive.append({'priority':str(x.get('severity') or 'Medium').upper(),'theme':x.get('domain'),'finding':x.get('title'),'evidence':x.get('observed') or x.get('reason') or 'See evidence register','business_impact':f"{x.get('domain')} configuration does not meet the expected control state.",'next_step':x.get('remediation') or 'Validate business context, then remediate or document an accepted exception.','confidence':x.get('confidence','MEDIUM')})
    return {'publication_id':d.get('publication_id'),'collection_run_id':d.get('collection_run_id'),'generated_at':datetime.now(timezone.utc).isoformat(),'product_state':d.get('product_state'),'summary':d.get('summary',{}),'trust_gate':d.get('trust_gate',{}),'quality_target':d.get('quality_target',{}),'capabilities':d.get('capabilities',{}),'domains':domains,'executive_findings':executive,'findings':fails,'passes':passes,'limitations':limits,'controls':controls,'source_path':str(p)}

def esc(v): return html.escape(str(v if v is not None else ''))
def html_report(m):
    s=m['summary']; rows=''.join(f"<tr><td>{esc(x['priority'])}</td><td>{esc(x['theme'])}</td><td>{esc(x['finding'])}</td><td>{esc(x['evidence'])}</td><td>{esc(x['next_step'])}</td></tr>" for x in m['executive_findings'])
    dom=''.join(f"<tr><td>{esc(k)}</td><td>{v['pass']}</td><td>{v['fail']}</td><td>{v['limited']}</td><td>{v['na']}</td></tr>" for k,v in sorted(m['domains'].items()))
    detailed=''.join(f"<tr><td>{esc(x.get('cloudopt_id'))}</td><td>{esc(x.get('domain'))}</td><td>{esc(x.get('title'))}</td><td>{esc(x.get('outcome'))}</td><td>{esc(x.get('severity'))}</td><td>{esc(x.get('observed') or x.get('reason'))}</td><td>{esc(x.get('evidence_source'))}</td></tr>" for x in m['controls'])
    return f'''<!doctype html><html><head><meta charset="utf-8"><title>CloudOpt Microsoft 365 Assessment</title><style>@page{{size:A4;margin:18mm}}body{{font-family:Segoe UI,Arial;color:#17233a;margin:0}}.cover{{background:linear-gradient(135deg,#080b20,#5536d8);color:#fff;padding:70px 56px;min-height:720px}}.cover h1{{font-size:44px;margin-top:120px}}.page{{padding:34px 46px;page-break-before:always}}.metrics{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}.metric{{background:#f3f6fb;padding:18px;border-radius:12px}}.metric b{{font-size:25px;display:block}}table{{border-collapse:collapse;width:100%;font-size:12px}}th,td{{border-bottom:1px solid #dde4ee;padding:8px;text-align:left;vertical-align:top}}th{{background:#17233a;color:white}}.red{{color:#b42318}}.amber{{color:#9a6700}}.green{{color:#067647}}.note{{background:#fff3cd;padding:13px;border-radius:9px}}h2{{color:#3826a9}}</style></head><body><section class="cover"><p>SYNTURA CLOUDOPT</p><h1>Microsoft 365 Assessment</h1><h2 style="color:#fff">Trusted assessment, optimization and readiness report</h2><p>Publication: {esc(m['publication_id'])}</p><p>State: {esc(m['product_state'])}</p></section><section class="page"><h2>Executive Summary</h2><div class="metrics"><div class="metric"><b>{s.get('pass',0)}</b>PASS</div><div class="metric"><b>{s.get('fail',0)}</b>FAIL</div><div class="metric"><b>{s.get('effective_coverage',0)}%</b>Evidence</div><div class="metric"><b>{s.get('critical_high_coverage',0)}%</b>Critical evidence</div></div><p class="note">This report distinguishes security posture from evidence coverage. Evidence limitations are disclosed and are not converted into failures.</p><h3>Trust gates</h3><pre>{esc(json.dumps(m['trust_gate'],indent=2))}</pre></section><section class="page"><h2>Executive Findings Dashboard</h2><table><tr><th>Priority</th><th>Theme</th><th>Finding</th><th>Evidence</th><th>Suggested next step</th></tr>{rows}</table></section><section class="page"><h2>Workload Summary</h2><table><tr><th>Domain</th><th>Pass</th><th>Fail</th><th>Evidence limited</th><th>N/A</th></tr>{dom}</table><h3>Capability state</h3><pre>{esc(json.dumps(m['capabilities'],indent=2))}</pre></section><section class="page"><h2>Detailed Control Register</h2><table><tr><th>ID</th><th>Domain</th><th>Control</th><th>Outcome</th><th>Severity</th><th>Observed</th><th>Evidence source</th></tr>{detailed}</table></section></body></html>'''

def export(model:dict[str,Any],out:Path):
    out.mkdir(parents=True,exist_ok=True)
    (out/'cloudopt-m365-assessment.html').write_text(html_report(model),encoding='utf-8')
    (out/'report-model.json').write_text(json.dumps(model,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
    with (out/'controls.csv').open('w',newline='',encoding='utf-8-sig') as f:
        keys=['cloudopt_id','domain','title','outcome','severity','expected','observed','confidence','evidence_source','evidence_dataset','evidence_type'];w=csv.DictWriter(f,fieldnames=keys);w.writeheader();[w.writerow({k:x.get(k) for k in keys}) for x in model['controls']]
    with (out/'findings.csv').open('w',newline='',encoding='utf-8-sig') as f:
        keys=['cloudopt_id','domain','title','severity','observed','confidence','remediation','verification'];w=csv.DictWriter(f,fieldnames=keys);w.writeheader();[w.writerow({k:x.get(k) for k in keys}) for x in model['findings']]
    with (out/'limitations.csv').open('w',newline='',encoding='utf-8-sig') as f:
        keys=['cloudopt_id','domain','title','outcome','severity','reason','evidence_source'];w=csv.DictWriter(f,fieldnames=keys);w.writeheader();[w.writerow({k:x.get(k) for k in keys}) for x in model['limitations']]
    return out
