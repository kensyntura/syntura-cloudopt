from fastapi import APIRouter
from .endpoint_intune_production import build
router=APIRouter(prefix='/api/m365/v054/endpoint-intune',tags=['M365 R12 Endpoint Intune'])
@router.get('')
def current():return build()
