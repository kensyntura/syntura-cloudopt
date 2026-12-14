from fastapi import APIRouter
from .copilot_readiness_production import build
router=APIRouter(prefix='/api/m365/v054/copilot-readiness',tags=['M365 R12 Copilot readiness'])
@router.get('')
def current():return build()
