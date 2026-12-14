from __future__ import annotations

import importlib
import json
import uuid
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from fastapi import HTTPException
from openpyxl import load_workbook


def _report_payload(scope_marker: str) -> dict:
    run_id = f"fixture-run-{uuid.uuid4().hex}"
    control_id = f"fixture-control-{uuid.uuid4().hex}"
    resource_id = f"fixture-resource-{uuid.uuid4().hex}"
    results = [
        {
            "control_id": control_id,
            "state": "PARTIAL",
            "title": f"Scoped control {scope_marker}",
            "reason_code": "EVIDENCE_REQUIRED",
            "evidence_references": [resource_id],
        },
        {
            "control_id": f"fixture-control-{uuid.uuid4().hex}",
            "state": "PASS",
            "title": "Synthetic passing control",
            "reason_code": "EVALUATED",
            "evidence_references": [],
        },
    ]
    finding = {
        "item_id": f"fixture-finding-{uuid.uuid4().hex}",
        "item_type": "VERIFICATION_REQUIRED",
        "title": f"Review {scope_marker}",
        "severity": "MEDIUM",
        "state": "PARTIAL",
        "evidence_references": [resource_id],
        "recommendation": "Review the scoped evidence before disposition.",
        "verification": "Confirm evidence completeness.",
    }
    return {
        "scope": {
            "customer": f"fixture-customer-{uuid.uuid4().hex}",
            "provider": "azure",
            "tenant": str(uuid.uuid4()),
            "subscription": str(uuid.uuid4()),
            "run_id": run_id,
        },
        "run_state": "EXECUTED",
        "generated_utc": "synthetic",
        "inventory": {"status": "AVAILABLE", "resource_count": len(results)},
        "assessment": {
            "status": "CONDITIONAL",
            "integrity_state": "CONDITIONAL",
            "coverage": {"applicable": len(results)},
            "results": results,
        },
        "findings": {
            "summary": {
                "confirmed_findings": 0,
                "verification_queue": 1,
                "assurance_items": 0,
            },
            "items": [finding],
        },
        "optimization": {
            "status": "PARTIAL",
            "engines_executed": 1,
            "engines_total": 1,
            "candidates": [
                {
                    "title": f"Candidate {scope_marker}",
                    "state": "REVIEW_REQUIRED",
                    "reason": "Synthetic candidate requires validation.",
                }
            ],
        },
        "financial": {
            "status": "HISTORICAL_UNRECONCILED",
            "months": 1,
            "currency": "USD",
            "historical_total": "12.34",
            "monthly_trend": [
                {"month": "2026-01-01", "actual_cost": "12.34"}
            ],
        },
        "evidence": {
            "status": "PARTIAL",
            "domains": [{"name": "synthetic_domain", "state": "PARTIAL", "records": 1}],
        },
    }


def _artifact_text(path: Path) -> str:
    if path.suffix in {".docx", ".xlsx"}:
        with ZipFile(path) as archive:
            return "\n".join(
                archive.read(name).decode("utf-8", errors="ignore")
                for name in archive.namelist()
                if name.endswith((".xml", ".rels"))
            )
    return path.read_bytes().decode("latin-1", errors="ignore")


def test_scoped_report_bundle_renders_all_formats_without_cross_run_data(tmp_path):
    reporting = importlib.import_module("app.cloudopt_execution.scoped_reporting_api")
    first_marker = f"first-{uuid.uuid4().hex}"
    second_marker = f"second-{uuid.uuid4().hex}"
    first_directory = tmp_path / "first"
    second_directory = tmp_path / "second"
    first_directory.mkdir()
    second_directory.mkdir()

    first_artifacts = reporting._generate_artifacts(
        first_directory, _report_payload(first_marker)
    )
    second_artifacts = reporting._generate_artifacts(
        second_directory, _report_payload(second_marker)
    )

    assert len(first_artifacts) == len(reporting._ARTIFACTS)
    assert {item["key"] for item in first_artifacts} == set(reporting._ARTIFACTS)
    for key, (filename, _) in reporting._ARTIFACTS.items():
        first_file = first_directory / filename
        second_file = second_directory / filename
        assert first_file.is_file()
        assert second_file.is_file()
        assert first_file.resolve().is_relative_to(first_directory.resolve())
        assert second_file.resolve().is_relative_to(second_directory.resolve())
        assert second_marker not in _artifact_text(first_file)
        assert first_marker not in _artifact_text(second_file)

    assert (first_directory / "CloudOpt-Executive-Assessment.pdf").read_bytes().startswith(b"%PDF-")
    assert (first_directory / "CloudOpt-Technical-Assessment.pdf").read_bytes().startswith(b"%PDF-")
    assert (first_directory / "CloudOpt-Technical-Assessment.docx").read_bytes().startswith(b"PK")
    assert (first_directory / "CloudOpt-Remediation-Tracker.xlsx").read_bytes().startswith(b"PK")
    assert second_marker not in (first_directory / "product_reporting_preview.html").read_text(
        encoding="utf-8"
    )
    assert "NOT_VERIFIED" in (first_directory / "product_reporting_preview.html").read_text(
        encoding="utf-8"
    )

    workbook = load_workbook(first_directory / "CloudOpt-Remediation-Tracker.xlsx")
    assert workbook.sheetnames == [
        "Run Summary",
        "Assessment",
        "Findings",
        "Remediation Tracker",
        "Optimization Candidates",
        "Financial History",
        "Evidence",
    ]
    document = Document(first_directory / "CloudOpt-Technical-Assessment.docx")
    assert any("Run-scoped output" in paragraph.text for paragraph in document.paragraphs)


def test_scoped_report_download_requires_allowlisted_existing_artifact(tmp_path, monkeypatch):
    reporting = importlib.import_module("app.cloudopt_execution.scoped_reporting_api")
    scope = ("fixture-customer", "azure", str(uuid.uuid4()), str(uuid.uuid4()), "fixture-run")
    report_path = tmp_path / reporting._ARTIFACTS["executive_pdf"][0]
    report_path.write_bytes(b"%PDF-synthetic")
    monkeypatch.setattr(
        reporting,
        "_authorized_scope",
        lambda *_args, **_kwargs: (object(), str(tmp_path), tmp_path),
    )

    response = reporting.download_scoped_report(*scope, "executive_pdf")
    assert Path(response.path) == report_path
    assert response.media_type == "application/pdf"

    try:
        reporting.download_scoped_report(*scope, "arbitrary_path")
    except HTTPException as error:
        assert error.status_code == 404
    else:
        raise AssertionError("A non-allowlisted report artifact was accepted.")


def test_scoped_report_routes_generate_preview_and_downloads_for_authorized_run(
    tmp_path, monkeypatch
):
    reporting = importlib.import_module("app.cloudopt_execution.scoped_reporting_api")
    assessment_reporting = importlib.import_module(
        "app.cloudopt_execution.assessment_reporting"
    )
    product_view = importlib.import_module("app.cloudopt_execution.product_view")
    scope = (
        f"fixture-customer-{uuid.uuid4().hex}",
        "azure",
        str(uuid.uuid4()),
        str(uuid.uuid4()),
        f"fixture-run-{uuid.uuid4().hex}",
    )
    manifest = {
        "state": "EXECUTED",
        "created_utc": "synthetic",
        "execution_completed_utc": "synthetic",
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    requested_permissions = []
    monkeypatch.setattr(
        reporting,
        "_authorized_scope",
        lambda _authorization, permission, requested_scope: (
            requested_permissions.append((permission, requested_scope)) or object(),
            str(tmp_path),
            tmp_path,
        ),
    )
    monkeypatch.setattr(
        assessment_reporting,
        "build",
        lambda _root, _manifest: {"customer_report_readiness": "READY"},
    )
    monkeypatch.setattr(
        product_view,
        "product_view",
        lambda *_args, **_kwargs: _report_payload("synthetic"),
    )

    generated = reporting.generate_scoped_preview(*scope)

    assert generated["run_id"] == scope[-1]
    assert generated["preview_available"] is True
    assert generated["certified_report"] is False
    assert generated["billing_reconciled"] is False
    assert generated["savings_verified"] is False
    assert {artifact["key"] for artifact in generated["artifacts"]} == set(
        reporting._ARTIFACTS
    )

    preview = reporting.read_scoped_preview(*scope)
    assert preview.status_code == 200
    preview_html = preview.body.decode("utf-8")
    assert scope[0] in preview_html
    assert "NOT_VERIFIED" in preview_html
    assert requested_permissions == [
        ("CloudOpt.Execute", scope),
        ("CloudOpt.Read", scope),
    ]

    download = reporting.download_scoped_report(*scope, "executive_pdf")
    assert Path(download.path) == tmp_path / reporting._ARTIFACTS["executive_pdf"][0]
    assert download.media_type == "application/pdf"


def test_scoped_product_view_projects_only_matching_finops_candidates(tmp_path, monkeypatch):
    product_view = importlib.import_module("app.cloudopt_execution.product_view")
    scope = (
        f"fixture-customer-{uuid.uuid4().hex}",
        "azure",
        str(uuid.uuid4()),
        str(uuid.uuid4()),
        f"fixture-run-{uuid.uuid4().hex}",
    )
    run_directory = (
        tmp_path
        / "backend"
        / "data"
        / "cloudopt_customers"
        / scope[0]
        / scope[1]
        / scope[2]
        / scope[3]
        / scope[4]
    )
    run_directory.mkdir(parents=True)

    def write_json(path: Path, value: dict) -> None:
        path.write_text(json.dumps(value), encoding="utf-8")

    engine_rows = [
        {"engine": "unused_detection", "status": "EXECUTED", "candidate_count": 1},
        {"engine": "storage_optimization", "status": "EXECUTED", "candidate_count": 1},
        {"engine": "database_optimization", "status": "BLOCKED", "candidate_count": None},
    ]
    unused_candidates = [
        {
            "resource_id": f"/subscriptions/{scope[3]}/resourceGroups/fixture/providers/test/type/resource",
            "evidence_state": "REVIEW_REQUIRED",
            "potential_saving": None,
        }
    ]
    storage_candidates = [
        {
            "resource_id": f"/subscriptions/{scope[3]}/resourceGroups/fixture/providers/test/type/resource",
            "recommendation_readiness": "NOT_VERIFIED",
            "savings_total": None,
        }
    ]
    write_json(
        run_directory / "manifest.json",
        {
            "schema": "cloudopt.execution.v1",
            "customer_key": scope[0],
            "provider": scope[1],
            "tenant_key": scope[2],
            "subscription_key": scope[3],
            "run_id": scope[4],
        },
    )
    write_json(
        run_directory / "product_reporting_handoff.json",
        {
            "run_id": scope[4],
            "tenant_id": scope[2],
            "subscription_id": scope[3],
        },
    )
    write_json(
        run_directory / "scoped_engine_result.json",
        {
            "run_id": scope[4],
            "tenant_id": scope[2],
            "subscription_id": scope[3],
            "resource_count": 1,
            "resources": [
                {
                    "id": f"/subscriptions/{scope[3]}/resourceGroups/fixture/providers/test/type/resource",
                    "type": "test/type",
                }
            ],
        },
    )
    write_json(
        run_directory / "optimization_migration_result.json",
        {
            "run_id": scope[4],
            "tenant_id": scope[2],
            "subscription_id": scope[3],
            "engines": engine_rows,
        },
    )
    write_json(
        run_directory / "engine_unused_detection.json",
        {
            "candidates": unused_candidates
        },
    )
    write_json(
        run_directory / "engine_storage_optimization.json",
        {
            "opportunity_candidates": storage_candidates
        },
    )
    monkeypatch.setattr(product_view, "authorize_run_access", lambda *_args, **_kwargs: True)

    view = product_view.product_view(
        object(), "", str(tmp_path), *scope
    )

    expected_executed = sum(engine["status"] == "EXECUTED" for engine in engine_rows)
    expected_candidate_count = len(unused_candidates) + len(storage_candidates)
    assert view["optimization"]["engines_executed"] == expected_executed
    assert len(view["optimization"]["candidates"]) == expected_candidate_count
    assert {candidate["engine"] for candidate in view["optimization"]["candidates"]} == {
        engine["engine"] for engine in engine_rows if engine["status"] == "EXECUTED"
    }
    assert all(candidate.get("potential_saving") is None or candidate.get("savings_total") is None for candidate in view["optimization"]["candidates"])

    write_json(
        run_directory / "engine_unused_detection.json",
        {
            "candidates": [
                {
                    "resource_id": f"/subscriptions/{uuid.uuid4()}/resourceGroups/fixture/providers/test/type/foreign",
                    "evidence_state": "REVIEW_REQUIRED",
                }
            ]
        },
    )
    try:
        product_view.product_view(object(), "", str(tmp_path), *scope)
    except PermissionError:
        pass
    else:
        raise AssertionError("A cross-subscription optimization candidate was exposed.")
