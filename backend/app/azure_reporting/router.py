from __future__ import annotations
import csv, html, json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router=APIRouter(prefix="/api/azure/reporting",tags=["Azure Reporting"])
BACKEND=Path(__file__).resolve().parents[2];DATA=BACKEND/"data";OUT=DATA/"azure_reporting"
RUN=DATA/"cloudopt_assessment_runs"/"latest.json";RES=DATA/"azure_product_resolution"/"latest.json";INTEL=DATA/"cloudopt_customer_intelligence"/"latest.json";CANON=DATA/"azure_canonical_evidence"/"latest.json";INTEGRITY=DATA/"cloudopt_integrity_gate"/"latest.json"
FILES={"executive_assessment":"CloudOpt-Azure-Executive-Assessment.html","technical_findings":"CloudOpt-Azure-Technical-Findings.csv","evidence_coverage":"CloudOpt-Azure-Evidence-Coverage.csv","optimization":"CloudOpt-Azure-Optimization.csv","remediation_plan":"CloudOpt-Azure-Remediation-Plan.csv","framework_assurance":"CloudOpt-Azure-Framework-Assurance.json"}
TITLES={"executive_assessment":"Executive Assessment","technical_findings":"Technical Findings","evidence_coverage":"Evidence & Coverage","optimization":"Optimization","remediation_plan":"Remediation Plan","framework_assurance":"Framework Assurance"}

def read(p):
 if not p.exists():raise HTTPException(409,f"Required live report input missing: {p}")
 return json.loads(p.read_text(encoding="utf-8-sig"))
def now():return datetime.now(timezone.utc).isoformat()
def inputs():
 run,res,intel,canon,integrity=read(RUN),read(RES),read(INTEL),read(CANON),read(INTEGRITY);rid=str((run.get('scope')or{}).get('evidence_run_id')or'')
 if not rid.startswith('AZLIVE-') or rid!=str(canon.get('run_id')or''):raise HTTPException(409,'Reporting refused non-live or mismatched assessment/evidence lineage.')
 if (run.get('assessment')or{}).get('applicable')!=(res.get('coverage')or{}).get('applicable'):raise HTTPException(409,'Reporting refused assessment/product-resolution mismatch.')
 if (run.get('customer_intelligence')or{}).get('items')!=(intel.get('summary')or{}).get('items'):raise HTTPException(409,'Reporting refused assessment/customer-intelligence mismatch.')
 return run,res,intel,canon,integrity

def write_csv(path,headers,rows):
 path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('w',encoding='utf-8-sig',newline='') as h:w=csv.writer(h);w.writerow(headers);w.writerows(rows)
def generate_reports():
 run,res,intel,canon,integrity=inputs();OUT.mkdir(parents=True,exist_ok=True);a=run.get('assessment')or{};ci=run.get('customer_intelligence')or{};estate=canon.get('summary')or{};rid=run.get('run_id');eid=(run.get('scope')or{}).get('evidence_run_id')
 cards=[('State',run.get('state')),('Catalogue',(run.get('catalogue')or{}).get('available')),('Applicable',a.get('applicable')),('Resolved',a.get('resolved')),('Partial',a.get('partial')),('Confirmed findings',ci.get('confirmed_findings')),('Verification queue',ci.get('verification_queue')),('Assurance',ci.get('assurance_items')),('Resolved evidence coverage',f"{a.get('resolved_evidence_coverage_pct')}%"),('Evidence-assisted coverage',f"{a.get('evidence_assisted_coverage_pct')}%")]
 card_html=''.join(f'<article><small>{html.escape(str(k))}</small><strong>{html.escape(str(v))}</strong></article>' for k,v in cards)
 executive=f'''<!doctype html><html><head><meta charset="utf-8"><title>CloudOpt Azure Executive Assessment</title><style>body{{font-family:Segoe UI,Arial,sans-serif;margin:40px;color:#162033}}h1{{color:#0b3b82}}.cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}article{{border:1px solid #d5deea;border-radius:10px;padding:15px}}small{{display:block;color:#66758a}}strong{{font-size:22px}}.warn{{background:#fff7d6;padding:14px;border:1px solid #e4bf4b;border-radius:9px;margin:20px 0}}table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #d5deea;padding:8px;text-align:left}}</style></head><body><p>SYNTURA CLOUDOPT | AZURE | CONFIDENTIAL</p><h1>Azure Executive Assessment</h1><p>Assessment {rid}<br>Evidence {eid}<br>Generated {now()}</p><div class="cards">{card_html}</div><div class="warn"><b>Evidence truth</b><p>Resolved evidence coverage is {a.get('resolved_evidence_coverage_pct')}%. Evidence-assisted coverage is {a.get('evidence_assisted_coverage_pct')}%. Partial evidence is not resolved PASS or FAIL. Only evidence-backed FAIL results become confirmed findings.</p></div><h2>Live estate</h2><p>{estate.get('subscription_count')} subscription(s), {estate.get('resource_count')} resources, {estate.get('resource_group_count')} resource groups.</p><h2>Customer Intelligence</h2><p>{ci.get('confirmed_findings')} confirmed findings, {ci.get('verification_queue')} requiring verification, {ci.get('assurance_items')} assurance items.</p></body></html>'''
 (OUT/FILES['executive_assessment']).write_text(executive,encoding='utf-8')
 results=res.get('results')or[];headers=['Control ID','Pillar','Service Pack','Title','State','Reason','Confidence','Evidence References','Source Run']
 write_csv(OUT/FILES['technical_findings'],headers,[[x.get('control_id'),x.get('pillar'),x.get('service_pack'),x.get('title'),x.get('state'),x.get('reason_code'),x.get('confidence'),' | '.join(x.get('evidence_references')or[]),x.get('source_run_id')] for x in results])
 domains=canon.get('domains')or[];write_csv(OUT/FILES['evidence_coverage'],['Evidence domain','State','Records','Error'],[[x.get('name'),x.get('state'),x.get('records'),x.get('error')] for x in domains])
 items=intel.get('items')or[];findings=[x for x in items if x.get('item_type')=='CONFIRMED_FINDING'];verification=[x for x in items if x.get('item_type')=='VERIFICATION_REQUIRED']
 write_csv(OUT/FILES['remediation_plan'],['Item Type','Control ID','Severity','Priority','Title','Recommendation','Evidence References'],[[x.get('item_type'),x.get('control_id'),x.get('severity'),x.get('priority'),x.get('title'),x.get('recommendation'),' | '.join(x.get('evidence_references')or[])] for x in findings+verification])
 optimization=[x for x in results if str(x.get('pillar')or'').lower()=='cost optimization'];write_csv(OUT/FILES['optimization'],headers,[[x.get('control_id'),x.get('pillar'),x.get('service_pack'),x.get('title'),x.get('state'),x.get('reason_code'),x.get('confidence'),' | '.join(x.get('evidence_references')or[]),x.get('source_run_id')] for x in optimization])
 framework={"generated_at":now(),"assessment_run_id":rid,"evidence_run_id":eid,"state":run.get('state'),"catalogue":run.get('catalogue'),"assessment":a,"frameworks":run.get('frameworks'),"integrity_frameworks":integrity.get('frameworks'),"truth_guardrail":run.get('truth_guardrail')};(OUT/FILES['framework_assurance']).write_text(json.dumps(framework,indent=2,default=str),encoding='utf-8')
 return status()
def status():
 run,res,intel,canon,integrity=inputs();files=[]
 for k,f in FILES.items():
  p=OUT/f;st=p.stat() if p.exists() else None;files.append({"key":k,"title":TITLES[k],"ready":bool(st),"filename":f,"format":p.suffix.replace('.','').upper(),"size_bytes":st.st_size if st else 0,"generated_at":datetime.fromtimestamp(st.st_mtime,timezone.utc).isoformat() if st else None,"download_url":f"/api/azure/reporting/download/{k}" if st else None,"contract_status":"AVAILABLE" if k=='evidence_coverage' else "AVAILABLE_WITH_LIMITATIONS" if run.get('state')=='CONDITIONAL' else 'AVAILABLE'})
 return {"provider":"azure","assessment_run_id":run.get('run_id'),"evidence_run_id":canon.get('run_id'),"state":"PASS" if run.get('reconciled') else 'BLOCKED',"assessment_readiness":run.get('state'),"limitation_disclosure_required":run.get('state')=='CONDITIONAL',"ready_count":sum(x['ready'] for x in files),"reports":files}
@router.get('/status')
def get_status():return status()
@router.post('/generate')
def generate():return {"message":"Live Azure RC5 reports generated successfully","status":generate_reports()}
@router.get('/download/{key}')
def download(key:str):
 if key not in FILES:raise HTTPException(404,'Unknown Azure report.')
 p=OUT/FILES[key]
 if not p.exists():raise HTTPException(404,f'{TITLES[key]} has not been generated.')
 media='text/html' if p.suffix=='.html' else 'text/csv' if p.suffix=='.csv' else 'application/json';return FileResponse(path=p,filename=p.name,media_type=media)
