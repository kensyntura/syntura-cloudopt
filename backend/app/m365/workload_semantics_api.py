from fastapi import APIRouter,HTTPException
from pathlib import Path
import json
from .publication_bridge import load_published_assessment
from .workload_semantics import summarize
router=APIRouter(prefix="/api/m365/v054/workload-semantics",tags=["M365 R9 workload semantics"])
BASE=Path(__file__).resolve().parents[2];SEC=Path(r"C:\CloudOpt\cloudopt-0.4.0-m365\runs\security")
def current():
    try:pub=load_published_assessment(BASE)
    except Exception as e:raise HTTPException(404,str(e))
    ps=[p for p in SEC.glob("TestResults-*.json") if "affected-objects" not in p.name]
    if not ps:raise HTTPException(404,"No raw assessment result found")
    raw=max(ps,key=lambda p:p.stat().st_mtime);d=summarize(pub,raw);d["assessment_id"]=pub.get("assessment_id");d["raw_file"]=raw.name;return d
@router.get("")
def get_current():return current()
