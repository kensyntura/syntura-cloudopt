from fastapi import APIRouter
from .engine import build_federation, status

router = APIRouter(prefix="/api/azure/product-integration/evidence", tags=["Azure 1.0 Product Integration"])

@router.get("/status")
def get_status():
    return status()

@router.post("/federate")
def federate():
    return build_federation()
