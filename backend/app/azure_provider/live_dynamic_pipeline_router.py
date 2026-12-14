from fastapi import APIRouter
from .live_dynamic_pipeline import run_live_dynamic_pipeline
router=APIRouter(prefix="/api/azure/live-dynamic-pipeline",tags=["Azure Live Dynamic Pipeline"])
@router.post("/run")
def run():return run_live_dynamic_pipeline(persist=True)
