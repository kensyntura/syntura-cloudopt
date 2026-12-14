from fastapi import APIRouter
from .engine import run_preflight
router = APIRouter(prefix="/api/assessment/azure", tags=["CloudOpt Azure Orchestration"])
@router.get("/preflight")
def preflight():
    return run_preflight()
