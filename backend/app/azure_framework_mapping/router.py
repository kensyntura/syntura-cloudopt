from fastapi import APIRouter
from .engine import run_mapping
router=APIRouter(prefix='/api/azure/frameworks',tags=['Azure Framework Mapping'])
@router.post('/run')
def run(): return run_mapping()
@router.get('/latest')
def latest(): return run_mapping()
