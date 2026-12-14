from fastapi import APIRouter,HTTPException
from .engine import promote_library,run_active_assessment,read,LIB,LATEST
router=APIRouter(prefix='/mass-promotion',tags=['CloudOpt Azure Mass Evaluator Promotion'])
@router.post('/promote')
def promote():return promote_library()
@router.post('/assess')
def assess():return run_active_assessment()
@router.get('/library')
def library():return read(LIB,{'controls':[]})
@router.get('/latest')
def latest():return read(LATEST,{'state':'NOT_RUN'})
