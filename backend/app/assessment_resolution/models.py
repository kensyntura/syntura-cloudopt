from __future__ import annotations
from dataclasses import dataclass,field,asdict
from typing import Any
FINAL={'PASS','FAIL','PARTIAL','NOT_APPLICABLE'}
@dataclass
class EvidenceRequirement:
 key:str; provider:str; freshness_minutes:int=60; required:bool=True; alternate_keys:list[str]=field(default_factory=list)
@dataclass
class ResolutionPolicy:
 missing_evidence:str='AUTO_ACQUIRE'; partial:str='AUTO_RESOLVE'; retries:int=3; allow_customer_action:bool=True
@dataclass
class ControlContract:
 control_id:str; provider:str; title:str; domain:str; severity:str; applicability:dict[str,Any]; required_evidence:list[EvidenceRequirement]; evaluator:str; evaluator_args:dict[str,Any]=field(default_factory=dict); resolution:ResolutionPolicy=field(default_factory=ResolutionPolicy); recommendation:dict[str,Any]=field(default_factory=dict)
@dataclass
class ResolutionResult:
 control_id:str; state:str; reason_code:str; reason:str; confidence:int; observed:Any=None; evidence:list[dict[str,Any]]=field(default_factory=list); recommendation:dict[str,Any]=field(default_factory=dict); customer_action:dict[str,Any]|None=None; resolution_log:list[dict[str,Any]]=field(default_factory=list)
 def to_dict(self):return asdict(self)
