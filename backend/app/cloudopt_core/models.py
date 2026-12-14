from __future__ import annotations
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from .assessment_states import AssessmentState, EvidenceState

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()

@dataclass(frozen=True)
class ProviderScope:
    provider: str
    tenant_id: str | None = None
    account_id: str | None = None
    subscription_ids: tuple[str, ...] = ()
    regions: tuple[str, ...] = ()
    environment_ids: tuple[str, ...] = ()

@dataclass(frozen=True)
class EvidenceRequirement:
    provider: str
    key: str
    required: bool = True
    alternate_keys: tuple[str, ...] = ()

@dataclass
class EvidenceEnvelope:
    provider: str
    key: str
    state: EvidenceState
    collected_at: str = field(default_factory=utc_now)
    source: str | None = None
    scope: dict[str, Any] = field(default_factory=dict)
    data: Any = None
    confidence: float = 0.0
    reason_code: str | None = None
    reason: str | None = None
    errors: list[dict[str, Any]] = field(default_factory=list)
    provenance: list[dict[str, Any]] = field(default_factory=list)
    contract_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["state"] = self.state.value
        return value

@dataclass(frozen=True)
class ControlContract:
    control_id: str
    provider: str
    title: str
    domain: str
    severity: str
    required_evidence: tuple[EvidenceRequirement, ...]
    evaluator: str
    evaluator_args: dict[str, Any] = field(default_factory=dict)
    applicability: dict[str, Any] = field(default_factory=dict)
    recommendation: Any = None
    verification: str | None = None
    framework_mappings: tuple[str, ...] = ()
    control_pack: str | None = None
    control_pack_version: str | None = None

@dataclass
class AssessmentResult:
    control_id: str
    state: AssessmentState
    reason_code: str
    message: str
    confidence: float
    provider: str | None = None
    domain: str | None = None
    observed: Any = None
    evidence: list[dict[str, Any]] = field(default_factory=list)
    recommendation: Any = None
    verification: str | None = None
    framework_mappings: list[str] = field(default_factory=list)
    applicability_determined: bool = True

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["state"] = self.state.value
        return value

@dataclass(frozen=True)
class ProviderManifest:
    provider: str
    display_name: str
    connector_version: str
    evidence_contract_version: str
    supported_capabilities: tuple[str, ...]
    assessment_states_version: str = "1.0"
