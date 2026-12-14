from fastapi import APIRouter
from .engine import run_intelligence, latest_intelligence
router=APIRouter(prefix="/api/core/customer-intelligence",tags=["CloudOpt Customer Intelligence"])
@router.post("/run")
def run(provider:str="azure"): return run_intelligence(provider)
@router.get("/latest")
def latest(): return latest_intelligence()
