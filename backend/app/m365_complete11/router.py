from fastapi import APIRouter,HTTPException
from .engine import build
router=APIRouter(prefix='/api/m365/complete11',tags=['CloudOpt M365 Complete 1.1'])
@router.get('/latest')
def latest():
 try:return build()
 except Exception as e:raise HTTPException(500,str(e))
