from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from .engine import build, production_gate, load, LATEST, REMEDIATION, save, now
router=APIRouter(prefix="/intelligence",tags=["Azure Intelligence"])
class Approval(BaseModel): decision_id:str; approve:bool; note:str|None=None
@router.post("/build")
def api_build():
    try:return build()
    except Exception as e:raise HTTPException(500,str(e))
@router.get("/latest")
def latest(): return load(LATEST,{"release":"CloudOpt Azure 0.7.0","state":"NOT_BUILT"})
@router.post("/production-gate")
def gate():
    try:return production_gate()
    except Exception as e:raise HTTPException(500,str(e))
@router.post("/remediation/approval")
def approval(body:Approval):
    d=load(REMEDIATION,{"plans":[]}); found=False
    for p in d.get("plans",[]):
        if p.get("decision_id")==body.decision_id:
            p["approval_state"]="APPROVED" if body.approve else "REJECTED";p["approval_note"]=body.note;p["updated_at"]=now();found=True
    if not found: raise HTTPException(404,"Decision not found")
    save(REMEDIATION,d);return {"decision_id":body.decision_id,"approval_state":"APPROVED" if body.approve else "REJECTED","execution_state":"NOT_STARTED","guardrail":"Approval does not execute an Azure change. Execution remains guided/manual in 0.7.0."}
