from fastapi import APIRouter,HTTPException
from .engine import build
router=APIRouter(prefix='/api/m365/control-evaluation',tags=['M365 Control Evaluation'])
@router.get('/latest')
def latest():
 try:return build()
 except Exception as e:raise HTTPException(500,str(e))
