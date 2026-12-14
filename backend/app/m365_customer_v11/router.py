from fastapi import APIRouter,HTTPException
from .engine import build
router=APIRouter(prefix='/api/m365/customer/v11',tags=['M365 Customer Experience 1.1'])
@router.get('/experience')
def experience():
 try:return build()
 except Exception as e:raise HTTPException(500,str(e))
