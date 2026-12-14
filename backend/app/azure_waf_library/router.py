from fastapi import APIRouter,HTTPException
from .runtime import build_library,run_assessment,read,LIB,LATEST
router=APIRouter(prefix='/waf-library',tags=['CloudOpt Azure Well-Architected Library'])
@router.post('/build')
def build():return build_library()
@router.post('/assess')
def assess():return run_assessment()
@router.get('/library')
def library():return read(LIB,{'controls':[]})
@router.get('/latest')
def latest():return read(LATEST,{'state':'NOT_RUN'})
