from __future__ import annotations
from typing import Any

def evaluate_applicability(control: dict[str, Any], raw: dict[str, Any]) -> tuple[bool, str]:
    rule = control.get('applicability', {})
    service = rule.get('service')
    services = raw.get('context', {}).get('services', [])
    if service and service not in services:
        return False, 'SERVICE_NOT_DEPLOYED'
    return True, 'APPLICABLE'
