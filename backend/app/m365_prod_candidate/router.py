from fastapi import APIRouter,HTTPException
from .engine import build
router=APIRouter(prefix='/api/m365/production-candidate',tags=['M365 Production Candidate'])
@router.get('/latest')
def latest():
 try:return build()
 except Exception as e:raise HTTPException(500,str(e))
