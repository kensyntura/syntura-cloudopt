from fastapi import APIRouter
from .engine import run_acceptance
router = APIRouter(prefix="/api/product/acceptance", tags=["CloudOpt Product Acceptance"])
@router.get("/azure")
def azure_product_acceptance():
    return run_acceptance()
@router.post("/azure/run")
def run_azure_product_acceptance():
    return run_acceptance()
