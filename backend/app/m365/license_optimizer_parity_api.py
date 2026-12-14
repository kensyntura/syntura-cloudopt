from fastapi import APIRouter
from .license_optimizer_parity import build
router=APIRouter(prefix='/api/m365/v054/license-optimizer-parity',tags=['M365 license optimizer parity'])
@router.get('')
def current():return build()
