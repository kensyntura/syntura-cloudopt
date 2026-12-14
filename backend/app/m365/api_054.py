from fastapi import APIRouter,HTTPException
from pathlib import Path
import json
from .r3_publication import publish
from .product_intelligence import build
router=APIRouter(prefix="/api/m365/v054",tags=["M365 0.5.4 R3"])
BASE=Path(__file__).resolve().parents[2];LIC=BASE/"data"/"m365_licensing.json"
@router.get("/product-intelligence")
def product_intelligence():
 try:snapshot,source_type=publish(BASE)
 except FileNotFoundError as e:raise HTTPException(404,str(e))
 lic=json.loads(LIC.read_text(encoding="utf-8-sig")) if LIC.exists() else {}
 return build(snapshot,source_type,lic)
