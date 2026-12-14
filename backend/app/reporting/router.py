from pathlib import Path
from fastapi import APIRouter,HTTPException
from .engine import build_model,export,REPORTS
router=APIRouter(prefix='/api/reports',tags=['CloudOpt Reporting'])
@router.get('/m365/model')
def model():
 try:return build_model()
 except Exception as e:raise HTTPException(500,str(e))
@router.post('/m365/export')
def make_export():
 try:
  m=build_model();p=export(m,REPORTS/m['publication_id']);return {'publication_id':m['publication_id'],'output':str(p),'files':[str(x) for x in p.iterdir()]}
 except Exception as e:raise HTTPException(500,str(e))
