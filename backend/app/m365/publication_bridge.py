from __future__ import annotations
import json
from pathlib import Path
from typing import Any, Dict, Optional


def load_published_assessment(backend_root: Path, assessment_id: Optional[str] = None) -> Dict[str, Any]:
    directory = backend_root / "data" / "m365_assessments"
    if not directory.exists():
        raise FileNotFoundError("No immutable Microsoft 365 assessment publications exist")
    if assessment_id:
        path = directory / f"{assessment_id}.json"
        if not path.exists():
            raise FileNotFoundError(f"Published assessment not found: {assessment_id}")
    else:
        paths = sorted(directory.glob("M365-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not paths:
            raise FileNotFoundError("No immutable Microsoft 365 assessment publications exist")
        path = paths[0]
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    controls = data.get("controls") or data.get("results") or []
    summary = data.get("summary") or data.get("metrics") or {}
    if len(controls) != int(summary.get("controls", len(controls)) or len(controls)):
        raise ValueError("Published assessment row count does not match summary")
    data["_source_file"] = str(path)
    return data
