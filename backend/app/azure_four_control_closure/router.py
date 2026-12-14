from fastapi import APIRouter,HTTPException
from pydantic import BaseModel
from typing import Any
from .service import collect,evaluate,read,save,PROFILES,LATEST
router=APIRouter(prefix='/four-control-closure',tags=['Azure Four Control Closure'])
class ProfilePatch(BaseModel):patch:dict[str,Any]
@router.post('/collect')
def api_collect():return collect()
@router.post('/evaluate')
def api_evaluate():return evaluate()
@router.get('/latest')
def latest():return read(LATEST,{})
@router.get('/workloads')
def workloads():return read(PROFILES,{'profiles':[]})
@router.post('/workloads/{workload_id}')
def update(workload_id:str,body:ProfilePatch):
 d=read(PROFILES,{'profiles':[]});found=None
 allowed={'owner','environment','criticality','rto_hours','rpo_hours','restore_requirement','restore_testing_frequency','break_glass','privileged_access_review'}
 for p in d.get('profiles',[]):
  if p.get('workload_id')==workload_id:
   for k,v in body.patch.items():
    if k in allowed:p[k]=v
   found=p
 if not found:raise HTTPException(404,'Workload not found')
 save(PROFILES,d);return found
