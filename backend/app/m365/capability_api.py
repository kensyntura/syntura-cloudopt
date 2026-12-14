from fastapi import APIRouter
from pathlib import Path
import json
from .publication_bridge import load_published_assessment
from .trust_api import trust
from .capability_completion import build_capabilities
router=APIRouter(prefix="/api/m365/v054/capabilities",tags=["M365 R12 capability completion"])
BASE=Path(__file__).resolve().parents[2]
PRICING=BASE/"data"/"m365_pricing.json"
@router.get("")
def capabilities():
    pricing=json.loads(PRICING.read_text(encoding="utf-8-sig")) if PRICING.exists() else {}
    return build_capabilities(trust(),load_published_assessment(BASE),pricing)
