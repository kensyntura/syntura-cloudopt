from fastapi import APIRouter
from .engine import evaluate,read,LATEST
router=APIRouter(prefix='/control-integrity',tags=['Azure Control Integrity'])
@router.post('/evaluate')
def run():return evaluate()
@router.get('/latest')
def latest():return read(LATEST,{})
