from __future__ import annotations
import json
from pathlib import Path
from threading import RLock
from .models import AssessmentRun

ROOT=Path(__file__).resolve().parents[3]
DATA=ROOT/"data"/"m365-orchestration"
RUNS=DATA/"runs"
RUNS.mkdir(parents=True, exist_ok=True)
_lock=RLock()

def save_run(run: AssessmentRun):
    with _lock:
        (RUNS/f"{run.id}.json").write_text(run.model_dump_json(indent=2), encoding="utf-8")

def load_run(run_id: str)->AssessmentRun:
    p=RUNS/f"{run_id}.json"
    if not p.exists(): raise FileNotFoundError(run_id)
    return AssessmentRun.model_validate_json(p.read_text(encoding="utf-8"))

def list_runs()->list[AssessmentRun]:
    out=[]
    for p in sorted(RUNS.glob("*.json"), key=lambda x:x.stat().st_mtime, reverse=True):
        try: out.append(AssessmentRun.model_validate_json(p.read_text(encoding="utf-8")))
        except Exception: pass
    return out
