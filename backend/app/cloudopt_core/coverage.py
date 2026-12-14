from __future__ import annotations
from collections import Counter
from typing import Any, Iterable
from .assessment_states import AssessmentState, EVIDENCE_ASSISTED, RESOLVED

def _state(value: Any) -> AssessmentState:
    if isinstance(value, AssessmentState):
        return value
    if hasattr(value, "state"):
        value = value.state
    return AssessmentState(str(value))

def pct(numerator: int, denominator: int) -> float:
    return round((numerator / denominator) * 100, 2) if denominator else 100.0

def calculate_coverage(results: Iterable[Any], catalogue_size: int | None = None) -> dict[str, Any]:
    states = [_state(item) for item in results]
    catalogue = catalogue_size if catalogue_size is not None else len(states)
    if catalogue < len(states):
        raise ValueError("catalogue_size cannot be smaller than the supplied result count")

    counts = Counter(state.value for state in states)
    disposed = len(states)
    applicability_determined = sum(state != AssessmentState.ERROR for state in states)
    applicable = sum(state != AssessmentState.NOT_APPLICABLE for state in states)
    resolved = sum(state in RESOLVED for state in states)
    assisted = sum(state in EVIDENCE_ASSISTED for state in states)
    unresolved = applicable - assisted

    return {
        "contract_version": "1.0",
        "catalogue": catalogue,
        "results_received": len(states),
        "applicable": applicable,
        "not_applicable": counts[AssessmentState.NOT_APPLICABLE.value],
        "resolved": resolved,
        "partial": counts[AssessmentState.PARTIAL.value],
        "unresolved": unresolved,
        "counts": {state.value: counts[state.value] for state in AssessmentState},
        "catalogue_disposition_pct": pct(disposed, catalogue),
        "applicability_coverage_pct": pct(applicability_determined, catalogue),
        "resolved_evidence_coverage_pct": pct(resolved, applicable),
        "evidence_assisted_coverage_pct": pct(assisted, applicable),
        "reconciled": sum(counts.values()) == len(states),
        "truth_guardrail": "PARTIAL contributes to evidence-assisted coverage but never to resolved evidence coverage.",
    }
