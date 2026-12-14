from fastapi import APIRouter
from .engine import build_bindings,run_assessment,read,BINDINGS,LATEST
router=APIRouter(prefix='/universal-bindings',tags=['CloudOpt Azure Universal Service Bindings'])
@router.post('/build')
def build():return build_bindings()
@router.post('/assess')
def assess():return run_assessment()
@router.get('/bindings')
def bindings():return read(BINDINGS,{'bindings':[]})
@router.get('/latest')
def latest():return read(LATEST,{'state':'NOT_RUN'})
