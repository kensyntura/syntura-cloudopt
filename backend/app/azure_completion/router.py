from __future__ import annotations
from fastapi import APIRouter,HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from .service import *
from .reporting import build_azure_report_model, generate_azure_reports
router=APIRouter(prefix='/completion',tags=['Azure Production Completion'])
class WorkloadPatch(BaseModel): patch:dict[str,Any]
class Approval(BaseModel): decision_id:str;approve:bool;note:str|None=None;actor:str|None=None
@router.post('/build')
def build():
 try:return build_all()
 except Exception as e:raise HTTPException(500,str(e))
@router.get('/latest')
def latest():return build_all()
@router.post('/workloads/{workload_id}')
def workload(workload_id:str,body:WorkloadPatch):
 try:return update_workload(workload_id,body.patch)
 except KeyError:raise HTTPException(404,'Workload not found')
@router.post('/remediation/approval')
def approval(body:Approval):
 try:return approve(body.decision_id,body.approve,body.note,body.actor)
 except KeyError:raise HTTPException(404,'Decision not found')
@router.get('/reports/model')
def report_model():
 try:return build_azure_report_model()
 except Exception as e:raise HTTPException(500,str(e))
@router.post('/reports/generate')
def reports():return {'reports':generate_azure_reports()}
@router.get('/reports')
def list_reports():return read(REPORTS/'manifest.json',{'reports':[]})
@router.get('/reports/{report_id}/download')
def download(report_id:str):
 for r in read(REPORTS/'manifest.json',{'reports':[]}).get('reports',[]):
  if r['report_id']==report_id:return FileResponse(r['path'],filename=r['file_name'],media_type=r.get('media_type','text/html'))
 raise HTTPException(404,'Report not found')
@router.get('/matrix')
def matrix():return completeness_matrix()

