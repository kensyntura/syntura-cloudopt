from __future__ import annotations
from .models import *
def load_contract(d):
 return ControlContract(control_id=d['control_id'],provider=d['provider'],title=d['title'],domain=d['domain'],severity=d.get('severity','MEDIUM'),applicability=d.get('applicability',{}),required_evidence=[EvidenceRequirement(**x) for x in d.get('required_evidence',[])],evaluator=d['evaluation']['type'],evaluator_args=d['evaluation'].get('args',{}),resolution=ResolutionPolicy(**d.get('resolution',{})),recommendation=d.get('recommendation',{}))
