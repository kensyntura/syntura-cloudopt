from fastapi import APIRouter,HTTPException
from .collector import collect as collect_full,read,LATEST as EVIDENCE
from .evaluator import evaluate,LATEST as ASSESS
router=APIRouter(prefix='/full-evidence',tags=['Azure Full Evidence Closure'])
@router.post('/collect')
def collect():return collect_full()
@router.post('/evaluate')
def assess():return evaluate()
@router.get('/latest')
def latest():return {'evidence':read(EVIDENCE,{}),'assessment':read(ASSESS,{})}
