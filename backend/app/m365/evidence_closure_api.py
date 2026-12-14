from fastapi import APIRouter,HTTPException
from pathlib import Path
import json
from .publication_bridge import load_published_assessment
from .scope_reconciliation import reconcile
from .evidence_closure import close
router=APIRouter(prefix="/api/m365/v054/evidence-closure",tags=["M365 R7 evidence closure"])
BASE=Path(__file__).resolve().parents[2];SCOPE=BASE/"data"/"m365_scope.json";CTX=BASE/"data"/"m365_evidence_context.json"
def load(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def current():
 try:pub=load_published_assessment(BASE)
 except Exception as e:raise HTTPException(404,str(e))
 if not SCOPE.exists():raise HTTPException(404,"M365 scope contract missing")
 r6=reconcile(pub,load(SCOPE));ctx=load(CTX) if CTX.exists() else {};return close(r6,ctx)
@router.get("")
def summary():
 d=current();return {k:v for k,v in d.items() if k not in {"controls","closure_queue"}}
@router.get("/queue")
def queue():
 d=current();return {"assessment_id":d["assessment_id"],"summary":d["summary"],"unresolved_by_product":d["unresolved_by_product"],"queue":d["closure_queue"]}
