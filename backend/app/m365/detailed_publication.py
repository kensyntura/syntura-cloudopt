from __future__ import annotations
import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict


def _canonical_json(data: Dict[str, Any]) -> bytes:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def publish_detailed_snapshot(job_id: str, source_snapshot: Path, backend_root: Path) -> Dict[str, Any]:
    if not source_snapshot.exists():
        raise FileNotFoundError(f"Assessment snapshot not found: {source_snapshot}")
    source = json.loads(source_snapshot.read_text(encoding="utf-8-sig"))
    controls = source.get("controls") or source.get("results") or source.get("items") or []
    summary = source.get("summary") or source.get("metrics") or {}
    if not isinstance(controls, list):
        raise ValueError("Assessment controls collection is not a list")
    expected = int(summary.get("controls", len(controls)) or len(controls))
    if len(controls) != expected:
        raise ValueError(f"Snapshot integrity failure: summary controls={expected}, detailed rows={len(controls)}")
    publication = deepcopy(source)
    publication["assessment_id"] = job_id
    publication["publication_state"] = "DETAILED"
    publication["result_count"] = len(controls)
    publication["controls"] = controls
    publication.pop("integrity_sha256", None)
    digest = hashlib.sha256(_canonical_json(publication)).hexdigest()
    publication["integrity_sha256"] = digest
    out_dir = backend_root / "data" / "m365_assessments"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{job_id}.json"
    temp = out_path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(publication, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    temp.replace(out_path)
    return {"result_snapshot": str(out_path), "result_count": len(controls), "result_sha256": digest, "publication_state": "DETAILED"}
