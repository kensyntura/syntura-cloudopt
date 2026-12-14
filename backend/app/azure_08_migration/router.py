from fastapi import APIRouter,HTTPException
from .migration import run_migration,read,LATEST,CONTRACTS
router=APIRouter(prefix='/resolution/azure64',tags=['CloudOpt 0.8 Azure 64 Migration'])
@router.post('/run')
def run():
 try:return run_migration()
 except Exception as e:raise HTTPException(500,str(e))
@router.get('/latest')
def latest():return read(LATEST,{'state':'NOT_RUN'})
@router.get('/contracts')
def contracts():return read(CONTRACTS,{'contracts':[]})
