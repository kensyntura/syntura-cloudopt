from fastapi import APIRouter
from .copilot_parity import build
router=APIRouter(prefix='/api/m365/v054/copilot-parity',tags=['M365 R12 Copilot parity'])
@router.get('')
def current():return build()
