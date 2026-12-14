from fastapi import APIRouter,HTTPException
from .engine import build
router=APIRouter(prefix='/api/m365/customer-ready',tags=['M365 Customer Ready 1.0'])
@router.get('/latest')
def latest():
 try:return build()
 except Exception as e:raise HTTPException(500,str(e))
