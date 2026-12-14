"""CloudOpt Azure Catalogue Semantic Promotion RC1 adapter - runtime path fix."""
import json
from pathlib import Path

def _project_root() -> Path:
    # This file is <root>/backend/app/services/<file>.py
    return Path(__file__).resolve().parents[3]

def load_manifest(root=None):
    # Deliberately derive from this module. engine.py ROOT points at its data directory.
    project_root = _project_root()
    p = project_root / "backend" / "config" / "azure" / "catalogue-semantic-promotion.rc1.json"
    return json.loads(p.read_text(encoding="utf-8-sig"))

def apply_rc1(results, manifest):
    approved={x["control_id"]:x for x in manifest.get("approved",[])}
    out=[]; applied=0
    for original in results:
        row=dict(original)
        item=approved.get(str(row.get("control_id","")))
        if item and row.get("state")=="PARTIAL":
            row["state"]="NOT_APPLICABLE"
            row["reason_code"]="SEMANTIC_NOT_APPLICABLE"
            row["unresolved_class"]="RESOLVED_OR_NOT_APPLICABLE"
            row["confidence"]=100
            row["evidence_basis"]={"type":"catalogue_semantic_promotion","release":"Catalogue Semantic Promotion RC1","rationale":item.get("rationale"),"source_assessment_run_id":item.get("source_assessment_run_id")}
            applied+=1
        out.append(row)
    return out, applied
