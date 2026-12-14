from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any
import uuid

def now() -> str:
    return datetime.now(timezone.utc).isoformat()

@dataclass
class EvidenceRecord:
    assessment_id: str
    control_id: str
    source: str
    collector: str
    collection_state: str
    observed: Any = None
    object_type: str | None = None
    confidence: int = 0
    reason: str | None = None
    provenance: list[dict[str, Any]] = field(default_factory=list)
    evidence_id: str = field(default_factory=lambda: 'EV-' + uuid.uuid4().hex[:12])
    collected_at: str = field(default_factory=now)
    def to_dict(self): return asdict(self)

@dataclass
class ControlResult:
    control_id: str
    domain: str
    title: str
    severity: str
    applicable: bool
    applicability_reason: str
    outcome: str
    confidence: int = 0
    expected: Any = None
    observed: Any = None
    evidence_ids: list[str] = field(default_factory=list)
    affected_objects: list[dict[str, Any]] = field(default_factory=list)
    framework_mappings: list[dict[str, Any]] = field(default_factory=list)
    remediation: dict[str, Any] = field(default_factory=dict)
    verification: dict[str, Any] = field(default_factory=dict)
    message: str | None = None
    provenance: list[dict[str, Any]] = field(default_factory=list)
    def to_dict(self): return asdict(self)
