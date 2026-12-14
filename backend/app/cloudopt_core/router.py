from __future__ import annotations
from fastapi import APIRouter
from pydantic import BaseModel
from .coverage import calculate_coverage
from .product_integration import contract_summary

router = APIRouter(prefix="/api/core", tags=["CloudOpt Core"])

class CoverageRequest(BaseModel):
    states: list[str]
    catalogue_size: int | None = None

@router.get("/contracts")
def get_contracts():
    return contract_summary()

@router.post("/coverage")
def post_coverage(request: CoverageRequest):
    return calculate_coverage(request.states, request.catalogue_size)
