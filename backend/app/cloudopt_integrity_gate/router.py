from fastapi import APIRouter
from .engine import run_gate, latest
router=APIRouter(prefix='/api/core/integrity',tags=['CloudOpt Core Integrity'])
@router.post('/run')
def run(): return run_gate('azure')
@router.get('/latest')
def get_latest(): return latest()
