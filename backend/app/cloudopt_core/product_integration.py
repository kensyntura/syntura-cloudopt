from __future__ import annotations
from dataclasses import asdict
from typing import Any
from .assessment_states import AssessmentState
from .coverage import calculate_coverage
from .models import ProviderManifest

CORE_VERSION = "1.0.0"
SUPPORTED_PROVIDERS = ("azure", "m365", "aws")

class ProductIntegration:
    def __init__(self) -> None:
        self._providers: dict[str, Any] = {}

    def register_provider(self, adapter: Any) -> ProviderManifest:
        manifest = adapter.manifest()
        if manifest.provider.lower() not in SUPPORTED_PROVIDERS:
            raise ValueError(f"Unsupported provider: {manifest.provider}")
        self._providers[manifest.provider.lower()] = adapter
        return manifest

    def provider(self, name: str) -> Any:
        provider = self._providers.get(name.lower())
        if provider is None:
            raise KeyError(f"Provider is not registered: {name}")
        return provider

    def manifests(self) -> list[dict[str, Any]]:
        return [asdict(adapter.manifest()) for adapter in self._providers.values()]

    @staticmethod
    def publication(provider: str, results: list[Any], catalogue_size: int, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        coverage = calculate_coverage(results, catalogue_size)
        publishable = coverage["reconciled"] and coverage["results_received"] == catalogue_size
        return {
            "cloudopt_core_version": CORE_VERSION,
            "provider": provider.lower(),
            "state": "READY" if publishable else "EVIDENCE_LIMITED",
            "coverage": coverage,
            "metadata": metadata or {},
            "guardrails": [
                "Missing evidence is never converted to PASS.",
                "PARTIAL is not resolved evidence.",
                "Provider-native scores are not CloudOpt posture scores.",
                "Framework mappings do not duplicate technical findings.",
            ],
        }

def contract_summary() -> dict[str, Any]:
    return {
        "release": "CloudOpt Core Build 1",
        "core_version": CORE_VERSION,
        "providers": list(SUPPORTED_PROVIDERS),
        "assessment_states": [x.value for x in AssessmentState],
        "coverage_metrics": [
            "catalogue_disposition_pct",
            "applicability_coverage_pct",
            "resolved_evidence_coverage_pct",
            "evidence_assisted_coverage_pct",
        ],
    }
