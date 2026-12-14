from fastapi import APIRouter
from pydantic import BaseModel
from .engine import build_evidence,run,read,LATEST
router=APIRouter(prefix='/api/azure/production-evidence',tags=['Azure Production Evidence Engine'])
class RunIn(BaseModel):customer_id:str;environment_id:str
@router.post('/evidence')
def evidence(v:RunIn):return build_evidence(v.customer_id,v.environment_id)
@router.post('/assess')
def assess(v:RunIn):return run(v.customer_id,v.environment_id,persist=True)
@router.get('/latest')
def latest():return read(LATEST,{'state':'NOT_RUN'})
