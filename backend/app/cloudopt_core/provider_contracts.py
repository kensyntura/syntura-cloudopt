from __future__ import annotations
from typing import Any, Protocol, runtime_checkable
from .models import EvidenceEnvelope, ProviderManifest, ProviderScope

@runtime_checkable
class ProviderAdapter(Protocol):
    def manifest(self) -> ProviderManifest: ...
    def validate(self, scope: ProviderScope) -> dict[str, Any]: ...
    def discover(self, scope: ProviderScope) -> dict[str, Any]: ...
    def collect(self, scope: ProviderScope, evidence_keys: list[str] | None = None) -> list[EvidenceEnvelope]: ...

REQUIRED_PROVIDER_METHODS = ("manifest", "validate", "discover", "collect")

def validate_provider_adapter(adapter: Any) -> dict[str, Any]:
    missing = [name for name in REQUIRED_PROVIDER_METHODS if not callable(getattr(adapter, name, None))]
    return {"valid": not missing, "missing_methods": missing}
