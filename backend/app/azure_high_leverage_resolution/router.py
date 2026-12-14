from fastapi import APIRouter
from .engine import run_resolution,build_registry,read,LATEST,REGISTRY
router=APIRouter(prefix='/high-leverage-resolution',tags=['CloudOpt Azure High-Leverage Resolution'])
@router.post('/run')
def run():return run_resolution()
@router.post('/registry')
def registry():return build_registry()
@router.get('/latest')
def latest():return read(LATEST,{'state':'NOT_RUN'})
@router.get('/semantic-registry')
def semantic_registry():return read(REGISTRY,{'registry':{}})
