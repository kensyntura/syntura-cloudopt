from __future__ import annotations
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
DATA = BACKEND / "data"
GATE = DATA / "cloudopt_integrity_gate" / "latest.json"
INTELLIGENCE = DATA / "cloudopt_customer_intelligence" / "latest.json"
OUT = DATA / "cloudopt_product_acceptance"
LATEST = OUT / "latest.json"

ALLOWED_ITEM_TYPES = {
    "ASSURANCE", "CONFIRMED_FINDING", "VERIFICATION_REQUIRED", "EVIDENCE_GAP",
    "CUSTOMER_ACTION_REQUIRED", "CUSTOMER_ATTESTATION_REQUIRED", "ASSESSMENT_ERROR"
}
REPORTS = (
    "executive_assessment", "technical_findings", "evidence_coverage",
    "optimization", "remediation_plan", "framework_assurance"
)

def read(path: Path) -> dict:
    if not path.exists():
        raise RuntimeError(f"Required Build 8 input is missing: {path}")
    return json.loads(path.read_text(encoding="utf-8-sig"))

def save(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

def now() -> str:
    return datetime.now(timezone.utc).isoformat()

def _gate(name: str, passed: bool, blocking: bool, detail: dict) -> dict:
    return {"name": name, "pass": bool(passed), "blocking": blocking, "detail": detail}

def run_acceptance() -> dict:
    gate = read(GATE)
    intel = read(INTELLIGENCE)
    technical = gate.get("technical") or {}
    items = intel.get("items") or []
    item_counts = Counter(str(x.get("item_type") or "UNKNOWN") for x in items)

    catalogue = int(technical.get("catalogue") or 0)
    applicable = int(technical.get("applicable") or 0)
    resolved = int(technical.get("resolved") or 0)
    partial = int(technical.get("partial") or 0)
    resolved_pct = float(technical.get("resolved_evidence_coverage_pct") or 0)
    assisted_pct = float(technical.get("evidence_assisted_coverage_pct") or 0)

    technical_ok = catalogue == 4144 and resolved + partial == applicable
    intelligence_ok = (
        intel.get("state") == "PASS" and bool(intel.get("reconciled")) and
        len(items) == applicable and not (set(item_counts) - ALLOWED_ITEM_TYPES)
    )
    upstream_ok = (
        gate.get("state") in {"READY", "CONDITIONAL"} and bool(gate.get("reconciled"))
    )
    truth_ok = resolved_pct <= assisted_pct <= 100.0

    confirmed = item_counts.get("CONFIRMED_FINDING", 0)
    verification = item_counts.get("VERIFICATION_REQUIRED", 0)
    assurance = item_counts.get("ASSURANCE", 0)
    classified = sum(item_counts.values())

    reporting_allowed = upstream_ok and technical_ok and intelligence_ok and truth_ok
    limited = gate.get("state") == "CONDITIONAL" or partial > 0 or int((gate.get("evidence") or {}).get("unavailable_sources") or 0) > 0
    reporting = {}
    for name in REPORTS:
        if not reporting_allowed:
            reporting[name] = "BLOCKED"
        elif name == "evidence_coverage":
            reporting[name] = "AVAILABLE"
        else:
            reporting[name] = "AVAILABLE_WITH_LIMITATIONS" if limited else "AVAILABLE"

    gates = [
        _gate("upstream_integrity", upstream_ok, True, {"state": gate.get("state"), "reconciled": gate.get("reconciled")}),
        _gate("technical_reconciliation", technical_ok, True, {"catalogue": catalogue, "applicable": applicable, "resolved": resolved, "partial": partial}),
        _gate("customer_intelligence_reconciliation", intelligence_ok, True, {"items": len(items), "applicable": applicable, "counts": dict(item_counts)}),
        _gate("coverage_truth", truth_ok, True, {"resolved_pct": resolved_pct, "assisted_pct": assisted_pct}),
        _gate("reporting_availability", reporting_allowed, True, reporting),
    ]
    reconciled = all(x["pass"] for x in gates if x["blocking"])

    doc = {
        "release": "CloudOpt Azure 1.0 Product Integration Build 8 FIXED",
        "generated_at": now(),
        "provider": "azure",
        "state": "PASS" if reconciled else "BLOCKED",
        "assessment_readiness": gate.get("state"),
        "gates": gates,
        "technical": {
            "catalogue": catalogue, "applicable": applicable, "resolved": resolved,
            "partial": partial, "resolved_evidence_coverage_pct": resolved_pct,
            "evidence_assisted_coverage_pct": assisted_pct,
        },
        "customer_intelligence": {
            "state": intel.get("state"), "items": len(items), "classified": classified,
            "counts": dict(item_counts), "confirmed_findings": confirmed,
            "verification_queue": verification, "assurance": assurance,
            "reconciled": intelligence_ok,
        },
        "reporting": reporting,
        "reporting_contract": {
            "sections": list(REPORTS),
            "limitation_disclosure_required": limited,
            "posture_and_evidence_coverage_separate": True,
            "framework_and_technical_denominators_separate": True,
        },
        "truth_guardrail": "Reports preserve upstream evidence states. Conditional assessments remain reportable with explicit limitations; missing or partial evidence never becomes PASS or a confirmed finding.",
        "reconciled": reconciled,
    }
    save(LATEST, doc)
    return doc
