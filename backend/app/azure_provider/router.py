from __future__ import annotations
from app.azure_provider.assessment_runner import router as assessment_router
import json, shutil, subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/azure", tags=["Azure Provider 0.6.0-A"])
DATA = Path(__file__).resolve().parents[2] / "data" / "azure_provider"
STATE = DATA / "connection.json"

class ScopeSelection(BaseModel):
    subscription_ids: list[str]

def now(): return datetime.now(timezone.utc).isoformat()
def read_state() -> dict[str, Any]:
    if not STATE.exists():
        return {"release":"CloudOpt 0.6.0-A","state":"NOT_CONNECTED","tenant":None,"subscriptions":[],"selected_subscription_ids":[],"last_validated_at":None}
    return json.loads(STATE.read_text(encoding="utf-8-sig"))
def write_state(d: dict[str, Any]):
    DATA.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
def az(args: list[str], timeout: int = 90) -> Any:
    exe = shutil.which("az") or shutil.which("az.cmd")
    if not exe: raise HTTPException(503, "Azure CLI was not found. Install Azure CLI, then run az login.")
    cp = subprocess.run([exe, *args, "--only-show-errors", "-o", "json"], capture_output=True, text=True, timeout=timeout)
    if cp.returncode:
        msg = (cp.stderr or cp.stdout or "Azure CLI command failed").strip()
        raise HTTPException(401 if "login" in msg.lower() else 502, msg[-3000:])
    return json.loads(cp.stdout or "null")
def validate_read(subscription_id: str) -> tuple[str, str | None]:
    try:
        az([
            "resource",
            "list",
            "--subscription",
            subscription_id,
            "--query",
            "[0:1]"
        ], 60)
        return "READ_CONFIRMED", None
    except HTTPException as exc:
        return "INSUFFICIENT_OR_UNAVAILABLE", str(exc.detail)

@router.get("/status")
def status(): return read_state()

@router.post("/discover")
def discover():
    account = az(["account","show"])
    rows = az(["account","list","--all"])
    subscriptions=[]
    for x in rows or []:
        sid=str(x.get("id") or "")
        if not sid: continue
        access, reason = validate_read(sid)
        subscriptions.append({"subscription_id":sid,"name":x.get("name"),"tenant_id":x.get("tenantId"),"state":x.get("state"),"is_default":bool(x.get("isDefault")),"access_state":access,"access_reason":reason,"selected":False})
    prior=read_state(); selected=set(prior.get("selected_subscription_ids") or [])
    for s in subscriptions: s["selected"] = s["subscription_id"] in selected
    state={"release":"CloudOpt 0.6.0-A","state":"DISCOVERED","authentication":"AZURE_CLI_DEVELOPMENT","tenant":{"tenant_id":account.get("tenantId"),"user":(account.get("user") or {}).get("name"),"user_type":(account.get("user") or {}).get("type")},"subscriptions":subscriptions,"selected_subscription_ids":[s["subscription_id"] for s in subscriptions if s["selected"]],"discovered_at":now(),"last_validated_at":now(),"guardrail":"Read-only discovery. No remediation permissions are requested or used."}
    write_state(state); return state

@router.post("/scope")
def save_scope(body: ScopeSelection):
    state=read_state(); known={s["subscription_id"] for s in state.get("subscriptions") or []}; requested=set(body.subscription_ids)
    unknown=sorted(requested-known)
    if unknown: raise HTTPException(400, f"Unknown subscription IDs: {', '.join(unknown)}")
    for s in state.get("subscriptions") or []: s["selected"] = s["subscription_id"] in requested
    state["selected_subscription_ids"]=sorted(requested)
    state["state"]="READY_FOR_ASSESSMENT" if requested and all(s["access_state"]=="READ_CONFIRMED" for s in state["subscriptions"] if s["selected"]) else "SCOPE_REQUIRES_ACCESS"
    state["last_validated_at"]=now(); write_state(state); return state


# CloudOpt 0.6.0-B - Azure Resource Graph canonical inventory
from app.azure_provider.collector import collect as collect_inventory, status as inventory_status

@router.get("/inventory")
def get_inventory():
    return inventory_status()

@router.post("/inventory/collect")
def run_inventory_collection():
    return collect_inventory()

# CloudOpt 0.6.0-C - Azure Policy & Governance evidence
from app.azure_provider.governance import collect_governance, governance_status

@router.get("/governance")
def get_governance():
    return governance_status()

@router.post("/governance/collect")
def run_governance_collection():
    return collect_governance()

# CloudOpt 0.6.0-D - Azure Advisor evidence
from app.azure_provider.advisor import collect_advisor, advisor_status

@router.get("/advisor")
def get_advisor():
    return advisor_status()

@router.post("/advisor/collect")
def run_advisor_collection():
    return collect_advisor()

# CloudOpt 0.6.0-E - Microsoft Defender for Cloud evidence
from app.azure_provider.defender import collect_defender, defender_status

@router.get("/defender")
def get_defender():
    return defender_status()

@router.post("/defender/collect")
def run_defender_collection():
    return collect_defender()

router.include_router(assessment_router)



from app.azure_intelligence.router import router as azure_intelligence_router
router.include_router(azure_intelligence_router)


from app.azure_completion.router import router as azure_completion_router
router.include_router(azure_completion_router)


from app.azure_gate_closure.router import router as azure_gate_closure_router
router.include_router(azure_gate_closure_router)


from app.azure_full_evidence.router import router as azure_full_evidence_router
router.include_router(azure_full_evidence_router)


from app.azure_control_integrity.router import router as azure_control_integrity_router
router.include_router(azure_control_integrity_router)


from app.azure_final_evidence.router import router as azure_final_evidence_router
router.include_router(azure_final_evidence_router)


from app.azure_four_control_closure.router import router as azure_four_control_closure_router
router.include_router(azure_four_control_closure_router)


from app.azure_auto_recommendation.router import router as azure_auto_recommendation_router
router.include_router(azure_auto_recommendation_router)


from app.azure_08_migration.router import router as azure_08_migration_router
router.include_router(azure_08_migration_router)


from app.azure_semantic_native.router import router as azure_semantic_native_router
router.include_router(azure_semantic_native_router)


from app.azure_native_deterministic.router import router as azure_native_deterministic_router
router.include_router(azure_native_deterministic_router)


from app.azure_waf_library.router import router as azure_waf_library_router
router.include_router(azure_waf_library_router)


from app.azure_complete_library.router import router as azure_complete_library_router
router.include_router(azure_complete_library_router)


from app.azure_mass_promotion.router import router as azure_mass_promotion_router
router.include_router(azure_mass_promotion_router)


from app.azure_universal_binding.router import router as azure_universal_binding_router
router.include_router(azure_universal_binding_router)


from app.azure_semantic_resolution.router import router as azure_semantic_resolution_router
router.include_router(azure_semantic_resolution_router)


from app.azure_high_leverage_resolution.router import router as azure_high_leverage_resolution_router
router.include_router(azure_high_leverage_resolution_router)


from app.azure_metrics_native_closure.router import router as azure_metrics_native_closure_router
router.include_router(azure_metrics_native_closure_router)

