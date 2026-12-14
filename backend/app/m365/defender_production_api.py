from fastapi import APIRouter
from .defender_production import build
router=APIRouter(prefix='/api/m365/v054/defender',tags=['M365 R12 Defender'])
@router.get('')
def current():return build()
