from fastapi import APIRouter
from .scope_api import current as r6_current
from .evidence_closure_api import current as r7_current
from .workload_semantics_api import current as semantics_current
from .trust_model import build_trust
router=APIRouter(prefix='/api/m365/v054/trust',tags=['M365 R10 trust'])
@router.get('')
def trust(): return build_trust(r6_current(),r7_current(),semantics_current())
