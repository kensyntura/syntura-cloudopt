from __future__ import annotations
from .assessment_states import AssessmentState, EvidenceState
from .coverage import calculate_coverage
from .evidence_contracts import EvidenceRegistry
from .models import EvidenceEnvelope
from .product_integration import contract_summary

def run() -> dict:
    states = [
        AssessmentState.PASS,
        AssessmentState.FAIL,
        AssessmentState.PARTIAL,
        AssessmentState.NOT_COLLECTED,
        AssessmentState.NOT_APPLICABLE,
        AssessmentState.NOT_VERIFIABLE,
        AssessmentState.PERMISSION_REQUIRED,
        AssessmentState.ERROR,
    ]
    coverage = calculate_coverage(states)
    assert coverage["catalogue"] == 8
    assert coverage["applicable"] == 7
    assert coverage["resolved"] == 2
    assert coverage["resolved_evidence_coverage_pct"] == 28.57
    assert coverage["evidence_assisted_coverage_pct"] == 42.86
    assert coverage["reconciled"] is True

    registry = EvidenceRegistry()
    registry.put(EvidenceEnvelope(provider="azure", key="azure.resource_graph", state=EvidenceState.COLLECTED, data={"resources": []}, confidence=100))
    assert registry.get("AZURE", "azure.resource_graph") is not None

    summary = contract_summary()
    assert summary["providers"] == ["azure", "m365", "aws"]
    assert len(summary["assessment_states"]) == 8
    return {"state": "PASS", "coverage": coverage, "contracts": summary}

if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=2))
