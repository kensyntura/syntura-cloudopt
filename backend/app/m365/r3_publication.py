from __future__ import annotations
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

COMPLETED={"COMPLETED","COMPLETE","PUBLICATION_READY","PUBLISHED"}

def _status(o:Dict[str,Any])->str:return str(o.get("status") or o.get("state") or o.get("publication_state") or "").upper()
def _summary(o:Dict[str,Any])->Dict[str,Any]:
 s=o.get("summary") if isinstance(o.get("summary"),dict) else {}
 return s or o.get("assessment_summary",{}) or {}
def _count(s:Dict[str,Any],*names,default=0):
 for n in names:
  if s.get(n) is not None:
   try:return int(s[n])
   except:pass
 return default

def candidate_from_object(o:Dict[str,Any],path:Path)->Optional[Dict[str,Any]]:
 if _status(o) not in COMPLETED:return None
 s=_summary(o)
 controls=_count(s,"controls","catalogue","catalogue_controls","total_controls")
 evaluated=_count(s,"evaluated","evaluated_controls")
 if not controls and not evaluated:return None
 passed=_count(s,"pass","passed")
 failed=_count(s,"fail","failed")
 nc=_count(s,"not_collected","evidence_gaps","notCollected")
 na=_count(s,"not_applicable","notApplicable")
 applicable=_count(s,"applicable",default=max(0,controls-na))
 posture=s.get("posture")
 coverage=s.get("evidence_coverage",s.get("coverage"))
 try:posture=float(posture) if posture is not None else round(100*passed/evaluated,2) if evaluated else None
 except:posture=None
 try:coverage=float(coverage) if coverage is not None else round(100*evaluated/applicable,2) if applicable else 0
 except:coverage=0
 results=o.get("results") or o.get("controls_detail") or o.get("control_results") or []
 if not isinstance(results,list):results=[]
 stamp=o.get("completed_at") or o.get("updated_at") or o.get("generated_at") or datetime.fromtimestamp(path.stat().st_mtime).isoformat()
 return {"assessment_id":o.get("id") or o.get("assessment_id") or o.get("job_id"),"completed_at":stamp,"status":"COMPLETED","source_file":str(path),"summary":{"controls":controls,"applicable":applicable,"evaluated":evaluated,"pass":passed,"fail":failed,"not_collected":nc,"not_applicable":na,"posture":posture,"evidence_coverage":coverage},"results":results}

def _walk(o:Any,path:Path)->Iterable[Dict[str,Any]]:
 if isinstance(o,dict):
  c=candidate_from_object(o,path)
  if c:yield c
  for v in o.values():yield from _walk(v,path)
 elif isinstance(o,list):
  for v in o:yield from _walk(v,path)

def latest_completed(backend:Path)->Optional[Dict[str,Any]]:
 roots=[backend/"data",backend/"app"]
 candidates=[]
 for base in roots:
  if not base.exists():continue
  for p in base.rglob("*.json"):
   if any(x in p.parts for x in (".venv","node_modules","backups")):continue
   try:
    obj=json.loads(p.read_text(encoding="utf-8-sig"))
    candidates.extend(_walk(obj,p))
   except:continue
 def key(c):
  return (str(c.get("completed_at") or ""),Path(c["source_file"]).stat().st_mtime)
 return max(candidates,key=key) if candidates else None

def load_legacy(backend:Path)->Optional[Dict[str,Any]]:
 ps=sorted((backend/"data"/"assessment_snapshots").glob("*-m365-0.5.3.json"),key=lambda p:p.stat().st_mtime,reverse=True)
 if not ps:return None
 o=json.loads(ps[0].read_text(encoding="utf-8-sig"));o["_source_file"]=str(ps[0]);return o

def publish(backend:Path)->Tuple[Dict[str,Any],str]:
 latest=latest_completed(backend)
 legacy=load_legacy(backend)
 # A newer full orchestration result must win. Detailed legacy data is never mixed into it.
 if latest and latest["summary"]["controls"]>=100:
  return latest,"ORCHESTRATION_PUBLICATION"
 if legacy:return legacy,"LEGACY_CANONICAL"
 if latest:return latest,"ORCHESTRATION_PUBLICATION"
 raise FileNotFoundError("No completed Microsoft 365 assessment could be published")
