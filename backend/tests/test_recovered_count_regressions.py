import csv
import json
import uuid
from collections import Counter
from pathlib import Path

from app.azure_framework_mapping import engine as framework_engine
from app.azure_production_evidence import engine as production_engine
from app.azure_production_evidence import native_metric_binding_promotion as binding_promotion
from app.azure_production_evidence import native_metric_semantic_compiler as metric_compiler
from app.azure_production_evidence import native_metric_semantic_validation as semantic_validation
from app.azure_production_evidence import semantic_enrichment
from app.cloudopt_customer_intelligence import engine as intelligence_engine
from app.cloudopt_integrity_gate import engine as integrity_engine
from app.services.cloudopt_catalogue_semantic_promotion_rc1 import apply_rc1


def _write(path: Path, value) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def _foundation_fixture():
    catalogue_size = 4144
    framework_size = 209
    framework_atomic_size = 86
    framework_records = [
        {
            "framework": "MCSB" if index < framework_atomic_size else "Synthetic",
            "version": "v1" if index < framework_atomic_size else "v2",
            "channel": "Preview" if index == framework_size - 1 else "Stable",
        }
        for index in range(framework_size)
    ]
    evidence_counts = {"COLLECTED": 14, "PARTIAL": 1, "PERMISSION_REQUIRED": 1}
    sources = sum(evidence_counts.values())
    return {
        "catalogue_size": catalogue_size,
        "framework_records": framework_records,
        "framework_size": len(framework_records),
        "framework_atomic_size": sum(
            row["framework"] == "MCSB" and row["version"] == "v1"
            for row in framework_records
        ),
        "evidence_counts": evidence_counts,
        "sources": sources,
        "gate": {
            "state": "CONDITIONAL",
            "reconciled": True,
            "technical": {
                "catalogue": catalogue_size,
                "applicable": 3,
                "resolved": 2,
                "partial": 1,
                "resolved_evidence_coverage_pct": 66.67,
                "evidence_assisted_coverage_pct": 100.0,
            },
            "evidence": {"sources": sources, "counts": evidence_counts, "reconciled": True},
            "frameworks": {
                "snapshot_records": len(framework_records),
                "mcsb_v1_atomic": sum(
                    row["framework"] == "MCSB" and row["version"] == "v1"
                    for row in framework_records
                ),
                "stable_records": sum(row["channel"] != "Preview" for row in framework_records),
                "preview_records": sum(row["channel"] == "Preview" for row in framework_records),
            },
            "gates": [
                {
                    "name": "catalogue_integrity",
                    "pass": True,
                    "detail": {
                        "complete": catalogue_size,
                        "promoted": catalogue_size,
                        "bindings": catalogue_size,
                        "resolved_catalogue": catalogue_size,
                    },
                }
            ],
        },
    }


def test_build4_framework_mapping_reconciles_synthetic_controls(tmp_path, monkeypatch):
    control_ids = [f"fixture-control-{uuid.uuid4().hex}" for _ in range(4)]
    registry = [
        {
            "control_id": control_ids[0],
            "framework": "MCSB",
            "version": "v1",
            "channel": "Stable",
            "technical_control_ids": [control_ids[1]],
        },
        {
            "control_id": control_ids[1],
            "framework": "Synthetic",
            "version": "v1",
            "channel": "Stable",
            "technical_control_ids": [control_ids[2]],
        },
        {
            "control_id": control_ids[2],
            "framework": "Synthetic",
            "version": "v1",
            "channel": "Preview",
            "technical_control_ids": [control_ids[3]],
        },
        {
            "control_id": control_ids[3],
            "framework": "Synthetic",
            "version": "v1",
            "channel": "Stable",
            "evidence_class": "organizational",
        },
    ]
    results = [
        {"control_id": control_ids[1], "state": "FAIL"},
        {"control_id": control_ids[2], "state": "PARTIAL"},
        {"control_id": control_ids[3], "state": "PASS"},
    ]
    registry_path = _write(tmp_path / "registry.json", {"records": registry})
    resolution_path = _write(tmp_path / "resolution.json", {"results": results})
    output_path = tmp_path / "mapping.json"
    monkeypatch.setattr(framework_engine, "REG", registry_path)
    monkeypatch.setattr(framework_engine, "RES", resolution_path)
    monkeypatch.setattr(framework_engine, "OUT", output_path)

    result = framework_engine.run_mapping()

    assert result["registry_records"] == len(registry)
    assert result["technical_catalogue"] == len(results)
    assert result["mcsb_v1_atomic"] == sum(
        row["framework"] == "MCSB" and row["version"] == "v1" for row in registry
    )
    assert result["stable_records"] == sum(row["channel"] != "Preview" for row in registry)
    assert result["preview_records"] == sum(row["channel"] == "Preview" for row in registry)
    assert result["reconciled"]
    assert [row["state"] for row in result["results"]] == [
        "FAIL",
        "PARTIAL",
        "NOT_VERIFIABLE",
        "NOT_VERIFIABLE",
    ]


def test_build5_integrity_gate_preserves_partial_evidence(tmp_path, monkeypatch):
    fixture = _foundation_fixture()
    catalogue_size = fixture["catalogue_size"]
    complete_path = _write(
        tmp_path / "complete.json", {"controls": [{} for _ in range(catalogue_size)]}
    )
    promoted_path = _write(
        tmp_path / "promoted.json", {"controls": [{} for _ in range(catalogue_size)]}
    )
    bindings_path = _write(
        tmp_path / "bindings.json", {"bindings": [{} for _ in range(catalogue_size)]}
    )
    resolution_path = _write(
        tmp_path / "resolution.json",
        {
            "coverage": {
                "catalogue": catalogue_size,
                "applicable": 3,
                "resolved": 2,
                "partial": 1,
                "reconciled": True,
                "resolved_evidence_coverage_pct": 66.67,
                "evidence_assisted_coverage_pct": 100.0,
            }
        },
    )
    federation_path = _write(
        tmp_path / "federation.json",
        {"summary": {"sources": fixture["sources"], "counts": fixture["evidence_counts"], "reconciled": True}},
    )
    framework_path = _write(
        tmp_path / "frameworks.json",
        {
            "registry_records": fixture["framework_size"],
            "mcsb_v1_atomic": fixture["framework_atomic_size"],
            "stable_records": fixture["gate"]["frameworks"]["stable_records"],
            "preview_records": fixture["gate"]["frameworks"]["preview_records"],
            "reconciled": True,
        },
    )
    output_path = tmp_path / "integrity.json"
    for attribute, value in {
        "COMPLETE": complete_path,
        "PROMOTED": promoted_path,
        "BIND": bindings_path,
        "RES": resolution_path,
        "FED": federation_path,
        "FW": framework_path,
        "LATEST": output_path,
    }.items():
        monkeypatch.setattr(integrity_engine, attribute, value)

    result = integrity_engine.run_gate("azure")

    assert result["state"] == "CONDITIONAL"
    assert result["technical"]["catalogue"] == catalogue_size
    assert result["technical"]["resolved"] + result["technical"]["partial"] == result["technical"]["applicable"]
    assert result["technical"]["resolved_evidence_coverage_pct"] <= result["technical"]["evidence_assisted_coverage_pct"]
    assert result["evidence"]["gaps"]
    assert all(gate["pass"] for gate in result["gates"])
    assert result["reconciled"]


def test_build6_intelligence_never_promotes_partial_or_missing_evidence(tmp_path, monkeypatch):
    foundation = _foundation_fixture()
    control_ids = [f"fixture-control-{uuid.uuid4().hex}" for _ in range(9)]
    states = (
        ("FAIL", [{"id": f"evidence-{uuid.uuid4().hex}"}]),
        ("FAIL", []),
        ("PARTIAL", []),
        ("NOT_COLLECTED", []),
        ("NOT_VERIFIABLE", []),
        ("PERMISSION_REQUIRED", []),
        ("ERROR", []),
        ("PASS", []),
        ("NOT_APPLICABLE", []),
    )
    resolution = {
        "results": [
            {
                "control_id": control_id,
                "state": state,
                "evidence_references": references,
                "title": f"Synthetic {state.lower()} control",
                "pillar": "Security",
            }
            for control_id, (state, references) in zip(control_ids, states)
        ]
    }
    gate_path = _write(tmp_path / "gate.json", foundation["gate"])
    resolution_path = _write(tmp_path / "resolution.json", resolution)
    frameworks_path = _write(tmp_path / "frameworks.json", {"results": []})
    output_path = tmp_path / "intelligence.json"
    for attribute, value in {
        "GATE": gate_path,
        "RESOLUTION": resolution_path,
        "FRAMEWORKS": frameworks_path,
        "LATEST": output_path,
    }.items():
        monkeypatch.setattr(intelligence_engine, attribute, value)
    monkeypatch.setattr(intelligence_engine, "OUT", tmp_path / "intelligence")

    result = intelligence_engine.run_intelligence("azure")
    item_types = Counter(item["item_type"] for item in result["items"])
    expected_confirmed_findings = sum(
        state == "FAIL" and bool(references) for state, references in states
    )

    assert result["state"] == "PASS"
    assert result["catalogue"] == foundation["catalogue_size"]
    assert result["summary"]["items"] == sum(state != "NOT_APPLICABLE" for state, _ in states)
    assert result["summary"]["confirmed_findings"] == expected_confirmed_findings
    assert item_types["VERIFICATION_REQUIRED"] == sum(
        state in {"FAIL", "PARTIAL"} and not references for state, references in states
    )
    assert result["truth_guardrails"]["invalid_confirmed"] == 0
    assert result["reconciled"]
    assert not any(
        item["item_type"] == "CONFIRMED_FINDING"
        and item["reason_code"] in {"NOT_COLLECTED", "PARTIAL", "PERMISSION_REQUIRED", "ERROR"}
        for item in result["items"]
    )


def test_backup_diagnostics_retains_partial_and_unavailable_states(tmp_path, monkeypatch):
    import importlib

    router = importlib.import_module("app.azure_backup_diagnostics_closure.router")
    Req = router.Req

    subscription = uuid.uuid4().hex
    resource_id = f"/subscriptions/{subscription}/resourceGroups/fixture/providers/test/type/resource"
    canonical_path = _write(
        tmp_path / "canonical.json",
        {
            "subscriptions": [{"subscription_id": subscription}],
            "inventory": {"resources": [{"id": resource_id, "type": "test/type"}]},
        },
    )
    closure_path = tmp_path / "closure.json"
    latest_path = tmp_path / "backup-diagnostics.json"
    monkeypatch.setattr(router, "CANON", canonical_path)
    monkeypatch.setattr(router, "CLOSURE", closure_path)
    monkeypatch.setattr(router, "LATEST", latest_path)

    def synthetic_az(args, timeout):
        if "diagnostic-settings" in args:
            return None, "NOT_APPLICABLE", None
        if args[:2] == ["backup", "vault"]:
            return None, "PERMISSION_REQUIRED", "synthetic permission limitation"
        return None, "ERROR", "synthetic collection limitation"

    monkeypatch.setattr(router, "az", synthetic_az)
    result = router.collect(
        Req(customer_id=f"fixture-{uuid.uuid4().hex}", environment_id=f"fixture-{uuid.uuid4().hex}")
    )

    assert result["diagnostics"]["state"] == "PARTIAL"
    assert result["diagnostics"]["summary"]["not_applicable"] == len(
        result["diagnostics"]["data"]
    )
    assert result["backup"]["state"] == "PARTIAL"
    assert result["backup"]["summary"]["errors"] > 0
    assert result["diagnostics"]["state"] != "FAIL"
    assert result["backup"]["state"] != "FAIL"


def test_catalogue_semantic_promotion_uses_synthetic_control_ids():
    from app.services import cloudopt_catalogue_semantic_promotion_rc1 as promotion

    approved_id = f"fixture-control-{uuid.uuid4().hex}"
    untouched_id = f"fixture-control-{uuid.uuid4().hex}"
    results = [
        {"control_id": approved_id, "state": "PARTIAL"},
        {"control_id": untouched_id, "state": "PARTIAL"},
        {"control_id": approved_id, "state": "FAIL"},
    ]
    manifest = {
        "approved": [
            {
                "control_id": approved_id,
                "rationale": "Synthetic fixture scope is not applicable.",
                "source_assessment_run_id": f"fixture-run-{uuid.uuid4().hex}",
            }
        ]
    }

    promoted, applied = apply_rc1(results, manifest)

    assert applied == sum(
        row["control_id"] == approved_id and row["state"] == "PARTIAL"
        for row in results
    )
    assert promoted[0]["state"] == "NOT_APPLICABLE"
    assert promoted[0]["evidence_basis"]["type"] == "catalogue_semantic_promotion"
    assert promoted[1]["state"] == "PARTIAL"
    assert promoted[2]["state"] == "FAIL"
    source = Path(promotion.__file__).read_text(encoding="utf-8")
    assert "def apply_rc1" in source


def test_entra_evidence_maps_synthetic_permission_failures(tmp_path, monkeypatch):
    import importlib

    router = importlib.import_module("app.azure_entra_evidence.router")
    CollectRequest = router.CollectRequest

    monkeypatch.setattr(router, "LATEST", tmp_path / "entra.json")
    monkeypatch.setattr(router, "CLOSURE", tmp_path / "closure.json")
    monkeypatch.setattr(router, "acquire_token", lambda *_: ("synthetic-token", "synthetic-fixture"))
    fixture_counts = {}

    def synthetic_graph(token, path):
        assert token == "synthetic-token"
        if "conditionalAccess" in path:
            return {"state": "PERMISSION_REQUIRED", "records": 0, "data": [], "error": "synthetic"}
        record_id = f"fixture-record-{uuid.uuid4().hex}"
        fixture_counts[path] = 1
        return {"state": "COLLECTED", "records": 1, "data": [{"id": record_id}], "error": None}

    monkeypatch.setattr(router, "graph", synthetic_graph)
    request = CollectRequest(
        customer_id=f"fixture-{uuid.uuid4().hex}",
        environment_id=f"fixture-{uuid.uuid4().hex}",
        tenant_id=str(uuid.uuid4()),
    )

    result = router.collect(request)

    expected_records = sum(fixture_counts.values())
    assert result["state"] == "PERMISSION_REQUIRED"
    assert result["records"] == expected_records
    assert result["datasets"]["conditional_access"]["state"] == "PERMISSION_REQUIRED"
    assert result["truth_guardrail"].find("Permission failures remain PERMISSION_REQUIRED") >= 0
    assert "synthetic-token" not in json.dumps(result)


def test_rc5_resolution_preserves_evidence_lineage(tmp_path, monkeypatch):
    from app.azure_provider import live_dynamic_pipeline as pipeline

    monkeypatch.setattr(pipeline.product, "LATEST", tmp_path / "resolution.json")

    control_id = f"fixture-control-{uuid.uuid4().hex}"
    subscription = uuid.uuid4().hex
    resource_id = f"/subscriptions/{subscription}/resourceGroups/fixture/providers/test/type/resource"
    source_run = f"fixture-run-{uuid.uuid4().hex}"
    source = {
        "results": [
            {
                "control_id": control_id,
                "state": "FAIL",
                "severity": "HIGH",
                "evidence": [{"id": resource_id}],
            }
        ]
    }
    resolution = {
        "binding_summary": {"bound": 1},
        "results": [
            {
                "control_id": control_id,
                "pillar": "Security",
                "service_pack": "core",
                "title": "Synthetic control",
                "state": "FAIL",
                "reason_code": "SYNTHETIC",
                "confidence": 100,
                "observed": 1,
                "evaluator": {"type": "native_deterministic_azure64"},
            }
        ],
    }

    result = pipeline._live_resolution(resolution, source, source_run)
    row = result["results"][0]

    assert row["evidence_references"] == [resource_id]
    assert len(row["provenance"]) == len(source["results"][0]["evidence"])
    assert result["source_run_id"] == source_run


def test_native_metric_compiler_classifies_fixture_rows(tmp_path):
    rows = [
        {
            "control_id": f"fixture-control-{uuid.uuid4().hex}",
            "service_pack": "app_service",
            "title": "Synthetic native metric",
            "Evaluator": "metric_threshold",
            "Args": json.dumps({"metric": "response_time"}),
        },
        {
            "control_id": f"fixture-control-{uuid.uuid4().hex}",
            "service_pack": "cost_management",
            "title": "Synthetic non-metric control",
            "Evaluator": "metric_threshold",
            "Args": json.dumps({"metric": "rightsizing"}),
        },
        {
            "control_id": f"fixture-control-{uuid.uuid4().hex}",
            "service_pack": "unregistered_fixture_pack",
            "title": "Synthetic semantic definition",
            "Evaluator": "metric_threshold",
            "Args": json.dumps({"metric": "unknown_metric"}),
        },
    ]
    source_path = tmp_path / "fixture.csv"
    with source_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    result = metric_compiler.compile_csv(source_path, tmp_path / "classification.json")

    assert result["records"] == len(rows)
    assert result["classification_counts"] == {
        "ADVISOR_SEMANTIC": 1,
        "NATIVE_METRIC_CANDIDATE": 1,
        "SEMANTIC_DEFINITION_REQUIRED": 1,
    }
    assert result["duplicates"] == []
    assert "do not directly produce PASS" in result["guardrail"]


def test_native_metrics_use_synthetic_samples_and_keep_missing_partial():
    from app.azure_production_evidence import engine

    control = {
        "service_pack": "virtual_machines",
        "evidence_contracts": ["metrics"],
        "evaluator": {
            "type": "utilization_threshold",
            "args": {
                "metric": "cpu_utilization",
                "operator": "lte",
                "threshold": 50,
                "aggregation": "maximum",
            },
        },
    }
    resources = [
        {
            "id": f"/subscriptions/{uuid.uuid4().hex}/resourceGroups/fixture/providers/microsoft.compute/virtualMachines/resource",
            "type": "microsoft.compute/virtualmachines",
        }
    ]
    types = [resources[0]["type"]]
    evidence = {
        "sources": {
            "monitor": {
                "state": "COLLECTED",
                "data": [
                    {
                        "metric": "cpu_utilization",
                        "resource_id": resources[0]["id"],
                        "values": [20, 35, 45],
                    }
                ],
            }
        }
    }
    result = engine.evaluate(control, evidence, types, resources)
    missing = engine.evaluate(
        control,
        {"sources": {"monitor": {"state": "COLLECTED", "data": []}}},
        types,
        resources,
    )

    assert result[0] == "PASS"
    assert result[1] == "UTILIZATION_NATIVE_EVALUATED"
    assert result[3] == [resources[0]["id"]]
    assert missing[0] == "PARTIAL"
    assert missing[1] == "EVIDENCE_REQUIRED:monitor"


def test_native_metric_binding_promotion_uses_isolated_fixture_inputs(tmp_path):
    candidate_id = f"fixture-control-{uuid.uuid4().hex}"
    advisor_id = f"fixture-control-{uuid.uuid4().hex}"
    not_applicable_id = f"fixture-control-{uuid.uuid4().hex}"
    conflict_id = f"fixture-control-{uuid.uuid4().hex}"
    unsupported_id = f"fixture-control-{uuid.uuid4().hex}"
    items = [
        {
            "control_id": candidate_id,
            "classification": "NATIVE_METRIC_CANDIDATE",
            "service_pack": "app_service",
            "template_metric": "response_time",
            "resource_type": "microsoft.web/sites",
        },
        {
            "control_id": advisor_id,
            "classification": "ADVISOR_SEMANTIC",
            "service_pack": "advisor",
            "template_metric": "rightsizing",
        },
        {
            "control_id": not_applicable_id,
            "classification": "NOT_APPLICABLE_METRIC",
            "service_pack": "cost_management",
        },
        {
            "control_id": conflict_id,
            "classification": "NATIVE_METRIC_CANDIDATE",
            "service_pack": "app_service",
            "template_metric": "request_count",
            "resource_type": "microsoft.web/sites",
        },
        {
            "control_id": unsupported_id,
            "classification": "NATIVE_METRIC_CANDIDATE",
            "service_pack": "app_service",
            "template_metric": "unavailable_metric",
            "resource_type": "microsoft.web/sites",
        },
    ]
    mappings = [
        {
            "semantic_metric": "response_time",
            "resource_type": "microsoft.web/sites",
            "state": "MAPPED",
            "confidence": 0.9,
            "azure_metric": {"name": "httpresponsetime"},
        },
        {
            "semantic_metric": "request_count",
            "resource_type": "microsoft.web/sites",
            "state": "MAPPED",
            "confidence": 0.9,
            "azure_metric": {"name": "requests"},
        },
        {
            "semantic_metric": "request_count",
            "resource_type": "microsoft.web/sites",
            "state": "MAPPED",
            "confidence": 0.9,
            "azure_metric": {"name": "requests"},
        },
    ]
    expansion = {
        "metrics": [
            {"control_ids": [candidate_id], "state": "COLLECTED"},
            {"control_ids": [conflict_id], "state": "COLLECTED"},
            {"control_ids": [unsupported_id], "state": "NOT_SUPPORTED"},
        ]
    }
    classification_path = _write(tmp_path / "classification.json", {"items": items})
    mapping_path = _write(tmp_path / "mapping.json", {"mappings": mappings})
    expansion_path = _write(tmp_path / "expansion.json", expansion)

    result = binding_promotion.promote(
        classification_path,
        mapping_path,
        expansion_path,
        tmp_path / "bindings.json",
    )
    states = {row["control_id"]: row["promotion_state"] for row in result["bindings"]}

    assert result["records"] == len(items)
    assert states[candidate_id] == "APPROVED_BINDING"
    assert states[advisor_id] == "REDIRECTED"
    assert states[not_applicable_id] == "NOT_SUPPORTED"
    assert states[conflict_id] == "CONFLICT"
    assert states[unsupported_id] == "NOT_SUPPORTED"
    assert result["quality"]["thresholds_approved"] == 0
    assert result["quality"]["assessment_outcomes_changed"] == 0
    assert result["quality"]["reconciled"]


def test_native_metric_semantic_validation_reconciles_fixture_bindings(tmp_path):
    bindings = [
        {
            "control_id": f"fixture-control-{uuid.uuid4().hex}",
            "promotion_state": "APPROVED_BINDING",
            "service_pack": "app_service",
            "semantic_metric": "response_time",
            "azure_metric": {"name": "httpresponsetime"},
        },
        {
            "control_id": f"fixture-control-{uuid.uuid4().hex}",
            "promotion_state": "APPROVED_BINDING",
            "service_pack": "virtual_machines",
            "semantic_metric": "cpu_headroom",
            "azure_metric": {"name": "percentage cpu"},
        },
        {
            "control_id": f"fixture-control-{uuid.uuid4().hex}",
            "promotion_state": "APPROVED_BINDING",
            "service_pack": "virtual_machines",
            "semantic_metric": "database_utilization",
            "azure_metric": {"name": "percentage cpu"},
        },
        {
            "control_id": f"fixture-control-{uuid.uuid4().hex}",
            "promotion_state": "REVIEW_REQUIRED",
            "service_pack": "fixture",
            "semantic_metric": "fixture",
            "azure_metric": {},
        },
    ]
    binding_path = _write(tmp_path / "bindings.json", {"bindings": bindings})

    result = semantic_validation.validate(binding_path, tmp_path / "validation.json")
    decisions = [row["semantic_decision"] for row in result["validations"]]

    assert result["records"] == len(bindings)
    assert result["approved_binding_inputs"] == sum(
        row["promotion_state"] == "APPROVED_BINDING" for row in bindings
    )
    assert decisions == ["DIRECT", "DERIVED", "REJECTED", "OUTSIDE_GATE"]
    assert result["quality"]["approved_bindings_reconciled"]
    assert result["quality"]["thresholds_approved"] == 0
    assert result["quality"]["assessment_outcomes_changed"] == 0


def test_production_evidence_rc1_validates_synthetic_evaluator_contracts():
    control = {
        "control_id": f"fixture-control-{uuid.uuid4().hex}",
        "title": "Synthetic property presence",
        "service_pack": "app_service",
        "evidence_contracts": ["configuration"],
        "evaluator": {
            "type": "property_exists",
            "args": {"path": "properties.httpsOnly"},
        },
    }
    resource = {
        "id": f"/subscriptions/{uuid.uuid4().hex}/resourceGroups/fixture/providers/microsoft.web/sites/app",
        "type": "microsoft.web/sites",
        "properties": {"httpsOnly": True},
    }
    evidence = {"sources": {"resource_graph": {"state": "COLLECTED", "data": [resource]}}}

    contract = production_engine.validate_contract(control)
    result = production_engine.evaluate(
        control, evidence, [resource["type"]], [resource]
    )
    partial = production_engine.evaluate(
        control, {"sources": {}}, [resource["type"]], [resource]
    )

    assert contract["valid"]
    assert result[0] == "PASS"
    assert result[3] == [resource["id"]]
    assert partial[0] == "PARTIAL"
    assert "EVIDENCE_REQUIRED" in partial[1]


def test_production_evidence_rc2_keeps_unsupported_metrics_unresolved():
    required = {
        "metric_percentile",
        "metric_threshold",
        "utilization_threshold",
        "business_context",
        "backup_coverage",
        "conditional_access",
        "credential_age",
        "diagnostic_coverage",
        "property_threshold",
        "related_resource_exists",
        "related_resource_count",
    }
    control = {
        "control_id": f"fixture-control-{uuid.uuid4().hex}",
        "service_pack": "virtual_machines",
        "evidence_contracts": ["metrics"],
        "evaluator": {
            "type": "metric_threshold",
            "args": {"metric": "fixture_metric", "operator": "lte", "threshold": 10},
        },
    }
    resource = {
        "id": f"/subscriptions/{uuid.uuid4().hex}/resourceGroups/fixture/providers/microsoft.compute/virtualMachines/vm",
        "type": "microsoft.compute/virtualmachines",
    }

    result = production_engine.evaluate(
        control,
        {"sources": {"monitor": {"state": "COLLECTED", "data": []}}},
        [resource["type"]],
        [resource],
    )

    assert required <= production_engine.SUPPORTED
    assert production_engine.validate_contract(control)["valid"]
    assert result[0] == "PARTIAL"
    assert result[1] == "EVIDENCE_REQUIRED:monitor"


def test_native_rbac_evaluation_keeps_broad_scope_unconfirmed(tmp_path, monkeypatch):
    resource_id = f"/subscriptions/{uuid.uuid4().hex}/resourceGroups/fixture/providers/microsoft.web/sites/app"
    assignment_id = f"fixture-assignment-{uuid.uuid4().hex}"
    assignment = {
        "id": assignment_id,
        "roleDefinitionName": "Owner",
        "scope": resource_id,
    }
    evidence_path = _write(
        tmp_path / "rbac.json",
        {"state": "COLLECTED", "assignments": [assignment]},
    )
    monkeypatch.setattr(production_engine, "RBAC_NATIVE", evidence_path)
    resource = {"id": resource_id, "type": "microsoft.web/sites"}
    control = {
        "control_id": f"fixture-control-{uuid.uuid4().hex}",
        "title": "Synthetic service privileged access",
        "service_pack": "app_service",
        "evaluator": {"type": "privileged_access", "args": {}},
    }

    result = production_engine.primitive(control, {"sources": {}}, [resource])
    broad_path = _write(
        tmp_path / "rbac-broad.json",
        {
            "state": "COLLECTED",
            "assignments": [
                {**assignment, "scope": "/"}
            ],
        },
    )
    monkeypatch.setattr(production_engine, "RBAC_NATIVE", broad_path)
    broad = production_engine.primitive(control, {"sources": {}}, [resource])

    assert result[0] == "FAIL"
    assert result[3] == [assignment_id]
    assert broad[0] == "PASS"
    assert broad[3] == [assignment_id]


def test_semantic_contract_completion_uses_only_explicit_fixture_metadata(tmp_path):
    metric_control = {
        "control_id": f"fixture-control-{uuid.uuid4().hex}",
        "service_pack": "virtual_machines",
        "title": "Synthetic response time below 120 ms",
        "evaluator": {"type": "metric_threshold", "args": {}},
    }
    unchanged, missing_status = semantic_enrichment.enrich_control(metric_control, None)
    assert missing_status == "SEMANTIC_DEFINITION_REQUIRED"
    assert unchanged == metric_control

    definition = {
        "control_id": metric_control["control_id"],
        "semantic_type": "metric_threshold",
        "source_authority": "synthetic fixture",
        "source_reference": "fixture reference",
        "source_version": "fixture version",
        "review_state": "APPROVED",
        "metric": "cpu_utilization",
        "operator": "lte",
        "threshold": 80,
        "unit": "percent",
        "aggregation": "maximum",
        "window": "PT1H",
        "resource_type": "microsoft.compute/virtualmachines",
    }
    registry_path = _write(tmp_path / "semantic-definitions.json", {"definitions": [definition]})
    registry, quality = semantic_enrichment.load_registry(registry_path)
    enriched, status = semantic_enrichment.enrich_control(
        metric_control, registry[metric_control["control_id"]]
    )

    assert quality["definitions"] == 1
    assert quality["approved_executable"] == 1
    assert status == "AUTHORITATIVE_SEMANTIC_ENRICHED"
    assert enriched["evaluator"]["type"] == "metric_threshold"
    assert enriched["evaluator"]["args"] == {
        "metric": "cpu_utilization",
        "operator": "lte",
        "threshold": 80,
        "unit": "percent",
        "aggregation": "maximum",
        "window": "PT1H",
        "resource_type": "microsoft.compute/virtualmachines",
    }
    assert enriched["evaluator"]["semantic_provenance"]["review_state"] == "APPROVED"
