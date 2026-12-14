from __future__ import annotations
import json
from fastapi import APIRouter,HTTPException
from .engine import FED_DIR,run
router=APIRouter(prefix="/api/m365/federation",tags=["M365 Canonical Evidence Federation"])
@router.post("/publish")
def publish():
    try:d,p=run();return {"assessment_id":d["assessment_id"],"summary":d["summary"],"path":str(p),"publication_hash":d["publication_hash"]}
    except Exception as e:raise HTTPException(500,str(e))
@router.get("/latest")
def latest():
    p=FED_DIR/"latest.json"
    if not p.exists():raise HTTPException(404,"No federated publication exists")
    idx=json.loads(p.read_text(encoding="utf-8"));return json.loads(open(idx["path"],encoding="utf-8").read())
