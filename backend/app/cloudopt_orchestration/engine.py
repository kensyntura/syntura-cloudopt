import json
from pathlib import Path

from .stages import stage_contract

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DATA = BACKEND_ROOT / "data"


def _load(rel):
    p = DATA / rel
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def run_preflight():
    gate = _load("cloudopt_integrity_gate/latest.json") or {}
    intelligence = _load("cloudopt_customer_intelligence/latest.json") or {}
    acceptance = _load("cloudopt_product_acceptance/latest.json") or {}

    technical = gate.get("technical", {})

    acceptance_technical = acceptance.get("technical", {})
    acceptance_intelligence = acceptance.get("customer_intelligence", {})

    acceptance_catalogue = acceptance_technical.get("catalogue")
    acceptance_intelligence_items = acceptance_intelligence.get("items")

    blockers = []

    if not DATA.is_dir():
        blockers.append("data_directory")

    if technical.get("catalogue") != 4144:
        blockers.append("technical_catalogue")

    if not gate.get("reconciled"):
        blockers.append("integrity_reconciliation")

    if gate.get("state") not in ("READY", "CONDITIONAL"):
        blockers.append("integrity_state")

    if not intelligence.get("reconciled"):
        blockers.append("customer_intelligence")

    if acceptance:
        if acceptance_catalogue != 4144:
            blockers.append("product_acceptance_catalogue")

        if acceptance_intelligence_items != 64:
            blockers.append("product_acceptance_intelligence")

        if not acceptance.get("reconciled"):
            blockers.append("product_acceptance")

    return {
        "release": "CloudOpt Azure 1.0 Product Integration Build 9 FIXED",
        "state": "PASS" if not blockers else "BLOCKED",
        "readiness": gate.get("state"),
        "catalogue": technical.get("catalogue"),
        "intelligence_items": (
            acceptance_intelligence_items if acceptance else None
        ),
        "orchestration_stages": stage_contract(),
        "blockers": blockers,
        "reconciled": not blockers,
    }
