from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


TESTS = {
    "Test-CloudOpt-Azure-1.0-Build4": "test_build4_framework_mapping_reconciles_synthetic_controls",
    "Test-CloudOpt-Azure-1.0-Build5": "test_build5_integrity_gate_preserves_partial_evidence",
    "Test-CloudOpt-Azure-1.0-Build6": "test_build6_intelligence_never_promotes_partial_or_missing_evidence",
    "Test-CloudOpt-Azure-Backup-Diagnostics-Closure": "test_backup_diagnostics_retains_partial_and_unavailable_states",
    "Test-CloudOpt-Azure-Catalogue-Semantic-Promotion-RC1-Production-Integration": "test_catalogue_semantic_promotion_uses_synthetic_control_ids",
    "Test-CloudOpt-Azure-Entra-Evidence": "test_entra_evidence_maps_synthetic_permission_failures",
    "Test-CloudOpt-Azure-Live-Dynamic-Pipeline-RC5": "test_rc5_resolution_preserves_evidence_lineage",
    "Test-CloudOpt-Azure-Native-Metric-Semantic-Compiler": "test_native_metric_compiler_classifies_fixture_rows",
    "Test-CloudOpt-Azure-Native-Metrics-Utilization": "test_native_metrics_use_synthetic_samples_and_keep_missing_partial",
    "Test-CloudOpt-Azure-Native-Metric-Binding-Promotion": "test_native_metric_binding_promotion_uses_isolated_fixture_inputs",
    "Test-CloudOpt-Azure-Native-Metric-Semantic-Validation": "test_native_metric_semantic_validation_reconciles_fixture_bindings",
    "Test-CloudOpt-Azure-Production-Evidence-Consolidated-RC1": "test_production_evidence_rc1_validates_synthetic_evaluator_contracts",
    "Test-CloudOpt-Azure-Production-Evidence-Consolidated-RC2": "test_production_evidence_rc2_keeps_unsupported_metrics_unresolved",
    "Test-CloudOpt-Azure-RBAC-Native": "test_native_rbac_evaluation_keeps_broad_scope_unconfirmed",
    "Test-CloudOpt-Azure-Semantic-Contract-Completion": "test_semantic_contract_completion_uses_only_explicit_fixture_metadata",
    "test_contract": None,
    "test_recovered_count_regressions": None,
    "test_scoped_authorization": None,
    "test_scoped_reporting": None,
    "test_scoped_execution": None,
}


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: run_isolated_regression.py <regression script or test module>", file=sys.stderr)
        return 2
    test_key = Path(sys.argv[1]).stem
    if test_key not in TESTS:
        print("No isolated regression target is registered for this script.", file=sys.stderr)
        return 2
    test_name = TESTS[test_key]

    root = Path(__file__).resolve().parents[1]
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(root / "backend"))

    isolation_path = Path(__file__).with_name("cloudopt_test_isolation.py")
    spec = importlib.util.spec_from_file_location("cloudopt_test_isolation", isolation_path)
    if spec is None or spec.loader is None:
        print("Test isolation harness could not be loaded.", file=sys.stderr)
        return 2
    isolation = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(isolation)
    isolation.install_test_isolation(root)

    import pytest

    test_module = {
        "test_contract": "test_contract.py",
        "test_scoped_authorization": "test_scoped_authorization.py",
        "test_scoped_reporting": "test_scoped_reporting.py",
        "test_scoped_execution": "test_scoped_execution.py",
        "test_recovered_count_regressions": "test_recovered_count_regressions.py",
    }.get(test_key, "test_recovered_count_regressions.py")
    node = str(root / "backend" / "tests" / test_module)
    if test_name:
        node += f"::{test_name}"
    return int(pytest.main(["-q", "-p", "no:cacheprovider", node]))


if __name__ == "__main__":
    raise SystemExit(main())
