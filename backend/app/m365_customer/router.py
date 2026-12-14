from fastapi import APIRouter,HTTPException
from .engine import build
router=APIRouter(prefix='/api/m365/customer',tags=['M365 Customer Experience'])
@router.get('/experience')
def experience():
 try:return build()
 except Exception as e:raise HTTPException(500,str(e))
