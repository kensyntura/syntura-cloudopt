from fastapi import APIRouter,HTTPException
from pathlib import Path
import json
from .reconciliation import rows,reconcile
router=APIRouter(prefix="/api/m365/v054/reconciliation",tags=["M365 reconciliation"])
BASE=Path(__file__).resolve().parents[2]; CAT=BASE/"app"/"providers"/"microsoft365"/"baseline"/"m365-0.5.3.json"; OUT=BASE/"data"/"assessment_snapshots"; CTX=BASE/"data"/"m365_reconciliation_context.json"
def load(p): return json.loads(p.read_text(encoding="utf-8-sig"))
def current():
    if not CAT.exists(): raise HTTPException(404,"M365 catalogue not found")
    ps=sorted(list(OUT.glob("*canonical*.json"))+list(OUT.glob("*-m365-0.5.3.json")),key=lambda p:p.stat().st_mtime,reverse=True)
    result=load(ps[0]) if ps else {}; ctx=load(CTX) if CTX.exists() else {}
    return reconcile(rows(load(CAT)),rows(result),ctx)
@router.get("")
def summary():
    d=current(); return {k:v for k,v in d.items() if k!="matrix"}
@router.get("/matrix")
def matrix(): return current()
