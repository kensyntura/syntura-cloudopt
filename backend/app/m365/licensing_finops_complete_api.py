from fastapi import APIRouter,HTTPException
from .licensing_finops_complete import complete
router=APIRouter(prefix='/api/m365/v054/licensing-finops',tags=['M365 R12 licensing finops complete'])
@router.get('')
def current():
    try:return complete()
    except FileNotFoundError as e:raise HTTPException(404,str(e))
