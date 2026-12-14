from fastapi import APIRouter,HTTPException
from pathlib import Path
import json
from .licensing_optimization import build
router=APIRouter(prefix='/api/m365/v054/licensing-optimization',tags=['M365 R12 licensing optimization'])
BASE=Path(__file__).resolve().parents[2];SNAP=BASE/'data'/'m365_licensing_finops_live.json'
@router.get('')
def current():
    if not SNAP.exists():raise HTTPException(404,'Live Licensing & FinOps snapshot not collected')
    return build(json.loads(SNAP.read_text(encoding='utf-8-sig')))
