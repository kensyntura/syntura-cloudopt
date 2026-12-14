from fastapi import APIRouter,HTTPException
from .engine import build
router=APIRouter(prefix='/api/m365/evidence-intelligence',tags=['M365 Evidence Intelligence'])
@router.get('/latest')
def latest():
 try:return build()
 except Exception as e:raise HTTPException(500,str(e))
