from __future__ import annotations
import json
from pathlib import Path
from fastapi import APIRouter,HTTPException
from fastapi.responses import FileResponse
router=APIRouter(prefix='/api/m365/gui-final',tags=['M365 GUI Finalization'])
BACKEND=Path(__file__).resolve().parents[2];FINAL=BACKEND/'data'/'m365_finalization';REPORT_ROOT=Path(r'C:\CloudOpt\reports')
REPORT_FILES={'executive-pdf':'CloudOpt-M365-Executive-Report.pdf','technical-pdf':'CloudOpt-M365-Technical-Assessment.pdf','copilot-pdf':'CloudOpt-Copilot-AI-Readiness.pdf','word':'CloudOpt-M365-Assessment-Editable.docx','excel':'CloudOpt-M365-Assessment-Workbook.xlsx'}
def _final():
 fs=list(FINAL.glob('*-FINAL1.json'))
 if not fs:raise HTTPException(404,'No FINAL1 publication')
 p=max(fs,key=lambda x:x.stat().st_mtime);return json.loads(p.read_text(encoding='utf-8-sig'))
def _view():
 d=_final();s=d.get('summary',{});caps=d.get('capabilities',{});rid=str(d.get('publication_id'));rdir=REPORT_ROOT/rid;lims=[x for x in d.get('controls',[]) if x.get('outcome') not in {'PASS','FAIL','NOT_APPLICABLE','OUT_OF_SCOPE_PROVIDER'}]
 return {'publication_id':rid,'product_state':d.get('product_state'),'feature_freeze':d.get('feature_freeze'),'summary':s,'trust_gate':d.get('trust_gate',{}),'quality_target':d.get('quality_target',{}),'capability_cards':[{'key':'assessment','title':'Assessment','state':d.get('product_state'),'detail':f"{s.get('evaluated',0)}/{s.get('applicable',0)} evaluated"},{'key':'licensing','title':'Licensing & FinOps',**caps.get('licensing_finops',{})},{'key':'endpoint','title':'Endpoint & Intune',**caps.get('endpoint_intune',{})},{'key':'defender','title':'Defender',**caps.get('defender',{})},{'key':'copilot','title':'Copilot & AI',**caps.get('copilot_agent',{})},{'key':'reporting','title':'Reporting','state':'READY','detail':'PDF, Word and Excel'}],'limitations':lims,'limitation_count':len(lims),'lineage':{'collection_run_id':d.get('collection_run_id'),'federation_publication':d.get('source_publication_id'),'final_publication':rid,'engine_version':d.get('engine_version')},'reports':[{'key':k,'name':v,'ready':(rdir/v).exists()} for k,v in REPORT_FILES.items()]}
@router.get('/overview')
def overview():return _view()
@router.get('/limitations')
def limitations():v=_view();return {'publication_id':v['publication_id'],'count':v['limitation_count'],'items':v['limitations']}
@router.get('/lineage')
def lineage():return _view()['lineage']
@router.get('/reports')
def reports():v=_view();return {'publication_id':v['publication_id'],'reports':v['reports']}
@router.get('/reports/{key}')
def download(key:str):
 if key not in REPORT_FILES:raise HTTPException(404,'Unknown report')
 v=_view();p=REPORT_ROOT/v['publication_id']/REPORT_FILES[key]
 if not p.exists():raise HTTPException(404,'Report not generated')
 return FileResponse(p,filename=p.name)
