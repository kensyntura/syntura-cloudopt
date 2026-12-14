STAGES = [
    "connection_validation", "scope_discovery", "evidence_collection",
    "evidence_federation", "applicability", "control_resolution",
    "framework_mapping", "integrity_gate", "customer_intelligence", "reporting",
]
def stage_contract():
    return [{"name": n, "state": "PENDING"} for n in STAGES]
