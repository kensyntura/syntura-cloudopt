from fastapi import APIRouter
from .engine import evaluate,read,LATEST
router=APIRouter(prefix='/auto-recommendation',tags=['Azure Automated Discovery and Recommendation'])
@router.post('/evaluate')
def run():return evaluate()
@router.get('/latest')
def latest():return read(LATEST,{})
