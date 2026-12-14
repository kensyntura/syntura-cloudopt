from __future__ import annotations
import json, uuid
from pathlib import Path
from fastapi import APIRouter, HTTPException
from app.assessment.engine import run_engine
from .assessment_adapter import build_raw
from .collector import CANONICAL_DIR

router = APIRouter(prefix="/assessment", tags=["Azure Assessment"])
BASELINE = Path(__file__).resolve().parent / "baseline" / "azure-0.6.1-a.json"
RESULT_DIR = CANONICAL_DIR.parent / "azure_assessment"
LATEST = RESULT_DIR / "latest.json"


def run_assessment() -> dict:
    if not BASELINE.exists(): raise HTTPException(500, f"Azure baseline missing: {BASELINE}")
    baseline=json.loads(BASELINE.read_text(encoding="utf-8-sig"))
    raw=build_raw()
    assessment_id="AZ-"+uuid.uuid4().hex[:12]
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    snapshot=run_engine(assessment_id, baseline, raw, snapshot_path=LATEST, provider="azure")
    snapshot["release"]="CloudOpt 0.6.1-D"
    snapshot["source_release"]=raw.get("adapter",{}).get("canonical_release")
    LATEST.write_text(json.dumps(snapshot,indent=2,default=str),encoding="utf-8")
    return snapshot


def assessment_status() -> dict:
    if not LATEST.exists(): return {"release":"CloudOpt 0.6.1-D","state":"NOT_RUN"}
    return json.loads(LATEST.read_text(encoding="utf-8-sig"))

@router.post("/run")
def api_run(): return run_assessment()

@router.get("/latest")
def api_latest(): return assessment_status()






