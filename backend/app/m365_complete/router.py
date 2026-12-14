from fastapi import APIRouter,HTTPException
from .engine import build
router=APIRouter(prefix='/api/m365/complete',tags=['CloudOpt M365 Complete'])
@router.get('/latest')
def latest():
 try:return build()
 except Exception as e:raise HTTPException(500,str(e))
