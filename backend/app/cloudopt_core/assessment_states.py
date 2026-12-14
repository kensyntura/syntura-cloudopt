from __future__ import annotations
from enum import Enum

class AssessmentState(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    PARTIAL = "PARTIAL"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_COLLECTED = "NOT_COLLECTED"
    NOT_VERIFIABLE = "NOT_VERIFIABLE"
    PERMISSION_REQUIRED = "PERMISSION_REQUIRED"
    ERROR = "ERROR"

class EvidenceState(str, Enum):
    COLLECTED = "COLLECTED"
    PARTIAL = "PARTIAL"
    NOT_COLLECTED = "NOT_COLLECTED"
    NOT_VERIFIABLE = "NOT_VERIFIABLE"
    PERMISSION_REQUIRED = "PERMISSION_REQUIRED"
    PREREQUISITE_REQUIRED = "PREREQUISITE_REQUIRED"
    API_NOT_AVAILABLE = "API_NOT_AVAILABLE"
    ERROR = "ERROR"

RESOLVED = frozenset({AssessmentState.PASS, AssessmentState.FAIL})
EVIDENCE_ASSISTED = frozenset({AssessmentState.PASS, AssessmentState.FAIL, AssessmentState.PARTIAL})
UNRESOLVED = frozenset({AssessmentState.NOT_COLLECTED, AssessmentState.NOT_VERIFIABLE, AssessmentState.PERMISSION_REQUIRED, AssessmentState.ERROR})
FINAL_STATES = frozenset(AssessmentState)
