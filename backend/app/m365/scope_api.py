from fastapi import APIRouter,HTTPException
from pathlib import Path
import json
from .publication_bridge import load_published_assessment
from .scope_reconciliation import reconcile
router=APIRouter(prefix="/api/m365/v054/scope-reconciliation",tags=["M365 R6 scope reconciliation"])
BASE=Path(__file__).resolve().parents[2]; SCOPE=BASE/"data"/"m365_scope.json"
def current():
    try: pub=load_published_assessment(BASE)
    except Exception as e: raise HTTPException(404,str(e))
    if not SCOPE.exists(): raise HTTPException(404,"M365 scope contract not found")
    scope=json.loads(SCOPE.read_text(encoding="utf-8-sig")); return reconcile(pub,scope)
@router.get("")
def summary():
    d=current();return {k:v for k,v in d.items() if k not in {"controls","closure_queue"}}
@router.get("/queue")
def queue():
    d=current();return {"assessment_id":d["assessment_id"],"summary":d["summary"],"queue_counts":d["closure_queue_counts"],"queue":d["closure_queue"]}
