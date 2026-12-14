from fastapi import APIRouter
from .engine import run_resolution
router=APIRouter(prefix='/api/azure/product-resolution',tags=['Azure 1.0 Product Resolution'])
@router.post('/run')
def run(): return run_resolution()
@router.get('/latest')
def latest():
    from .engine import LATEST,read
    return read(LATEST) or {'state':'NOT_RUN'}
