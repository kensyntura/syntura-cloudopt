from .release_integration import finalize_and_validate
from .pdf_language_fix import finalize_pdf_language
from .customer_language import patch_pdf_presentation, finalize_customer_language
from pathlib import Path
from fastapi import APIRouter,HTTPException
from fastapi.responses import FileResponse
from .engine import generate,status
from .pdf_service import generate_pdfs
from .customer_report import generate_customer_report
from .tracker import generate_tracker
from .tracker_rc1110_integrity import upgrade_workbook as finalize_risk_tracker_rc1110
# CLOUDOPT_RC118_UNWRAP_LEGACY_TRACKER
while hasattr(generate_tracker, '__wrapped__'):
 generate_tracker = generate_tracker.__wrapped__
patch_pdf_presentation()
router=APIRouter(prefix='/api/azure/customer-reporting',tags=['Azure customer reporting'])

def _out():
    from . import engine
    return Path(engine.OUT)

def _extended_status():
    s=status();out=_out();reports=list(s.get('reports',[]));existing={x.get('key') for x in reports}
    for key,title,name in [('executive_pdf','Executive Assessment PDF','CloudOpt-Azure-Executive-Assessment.pdf'),('technical_pdf','Technical Assessment PDF','CloudOpt-Azure-Technical-Assessment.pdf')]:
        p=out/name
        item={'key':key,'title':title,'ready':p.exists(),'filename':name,'format':'PDF','size_bytes':p.stat().st_size if p.exists() else 0,'download_url':f'/api/azure/customer-reporting/download/{key}','contract_status':'CUSTOMER_READY' if p.exists() else 'BLOCKED'}
        if key not in existing:reports.insert(0,item)
    s['reports']=reports;s['ready_count']=sum(bool(x.get('ready')) for x in reports);return s
@router.get('/status')
def report_status():return _extended_status()
@router.post('/generate')
def create():
    manifest=generate();generate_pdfs(_out(),manifest);generate_customer_report(_out(),manifest);generate_tracker(_out(),manifest);finalize_risk_tracker_rc1110(_out()/'CloudOpt-Azure-Evidence-Risk-Remediation-Tracker.xlsx',_out().parent);finalize_customer_language(_out());finalize_pdf_language(_out());finalize_and_validate(_out());return {'message':'CloudOpt customer report pack generated','manifest':manifest,'status':_extended_status()}
@router.get('/download/{key}')
def download(key:str):
    mapping={'risk_tracker':'CloudOpt-Azure-Evidence-Risk-Remediation-Tracker.xlsx','customer_report':'CloudOpt-Azure-Customer-Assessment-Report.pdf','executive_pdf':'CloudOpt-Azure-Executive-Assessment.pdf','technical_pdf':'CloudOpt-Azure-Technical-Assessment.pdf','executive_assessment':'CloudOpt-Azure-Executive-Assessment.html','technical_assessment':'CloudOpt-Azure-Technical-Assessment.html','recommendations':'CloudOpt-Azure-Recommendations.csv','evidence_export':'CloudOpt-Azure-Evidence-Appendix.csv'}
    if key not in mapping:raise HTTPException(404,'Unknown report')
    p=_out()/mapping[key]
    if not p.exists():raise HTTPException(404,'Generate the customer report pack first')
    mt='application/pdf' if p.suffix=='.pdf' else ('text/csv' if p.suffix=='.csv' else 'text/html')
    return FileResponse(p,media_type=mt,filename=p.name)




# CLOUDOPT_TRACKER_RC11_INTEGRITY_PATCH
from .tracker_rc11_integrity import apply_patch as _cloudopt_tracker_rc11_apply_patch
_cloudopt_tracker_rc11_apply_patch(globals())








