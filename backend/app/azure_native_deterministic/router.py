from fastapi import APIRouter,HTTPException
from .runtime import run,read,LATEST,CONTRACTS
router=APIRouter(prefix='/resolution/azure64-deterministic',tags=['CloudOpt 0.8 Native Deterministic Azure'])
@router.post('/run')
def execute():
 try:return run()
 except Exception as e:raise HTTPException(500,str(e))
@router.get('/latest')
def latest():return read(LATEST,{'state':'NOT_RUN'})
@router.get('/contracts')
def contracts():return read(CONTRACTS,{'contracts':[]})
