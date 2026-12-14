from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any

@dataclass
class IntelligenceItem:
    item_id: str
    provider: str
    scope: str
    item_type: str
    control_id: str
    title: str
    pillar: str
    severity: str
    priority: int
    reason_code: str
    observed: Any
    evidence_references: list[str]
    recommendation: str
    remediation: str
    verification: str
    confidence: int
    framework_mappings: list[str]

    def to_dict(self): return asdict(self)
