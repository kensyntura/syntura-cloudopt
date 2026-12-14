from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any

EVALUATED={"PASS","FAIL"}
LIMITATIONS={"PERMISSION_REQUIRED","API_NOT_AVAILABLE","COLLECTION_ERROR","COLLECTION_TIMEOUT","NOT_LICENSED","NOT_AUTHORIZED","MANUAL_EVIDENCE_REQUIRED","PREREQUISITE_REQUIRED","NOT_COLLECTED"}
TERMINAL={*EVALUATED,"NOT_APPLICABLE","OUT_OF_SCOPE_PROVIDER",*LIMITATIONS}

@dataclass
class EvidenceCandidate:
    source: str
    dataset: str
    evidence_type: str
    state: str
    value: Any=None
    observed: str|None=None
    collected_at: str|None=None
    confidence: str="MEDIUM"
    authoritative: bool=False
    provenance: dict[str,Any]=field(default_factory=dict)
    affected_objects: list[Any]=field(default_factory=list)

@dataclass
class FederatedControl:
    cloudopt_id: str
    title: str
    domain: str
    severity: str
    expected: Any
    outcome: str
    observed: str|None
    confidence: str
    evidence_source: str|None
    evidence_dataset: str|None
    evidence_type: str|None
    limitation: str|None
    reason: str|None
    affected_objects: list[Any]
    candidates_considered: int
    original_outcome: str|None
    original_evidence: Any
    remediation: Any
    verification: Any
    frameworks: Any

    def asdict(self): return asdict(self)
