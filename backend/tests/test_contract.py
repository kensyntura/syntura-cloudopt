import uuid

import pytest
from fastapi.testclient import TestClient

from app import main, reports


client = TestClient(main.app)


@pytest.fixture
def synthetic_snapshot(monkeypatch):
    findings = [
        {
            "id": f"finding-{uuid.uuid4().hex}",
            "control": "synthetic-control",
            "severity": "Critical",
            "title": "Synthetic critical finding",
            "provider": "Synthetic Azure",
            "domain": "Synthetic",
            "outcome": "FAIL",
            "confidence": 80,
            "affected": 1,
            "age": 1,
            "impact": "Synthetic impact",
            "evidence": "Synthetic evidence",
            "remediation": "Synthetic remediation",
        },
        {
            "id": f"finding-{uuid.uuid4().hex}",
            "control": "synthetic-control",
            "severity": "High",
            "title": "Synthetic high finding",
            "provider": "Synthetic Azure",
            "domain": "Synthetic",
            "outcome": "PARTIAL",
            "confidence": 60,
            "affected": 1,
            "age": 1,
            "impact": "Synthetic impact",
            "evidence": "Synthetic evidence",
            "remediation": "Synthetic remediation",
        },
        {
            "id": f"finding-{uuid.uuid4().hex}",
            "control": "synthetic-control",
            "severity": "Critical",
            "title": "Second synthetic critical finding",
            "provider": "Synthetic Azure",
            "domain": "Synthetic",
            "outcome": "FAIL",
            "confidence": 80,
            "affected": 1,
            "age": 1,
            "impact": "Synthetic impact",
            "evidence": "Synthetic evidence",
            "remediation": "Synthetic remediation",
        },
    ]
    opportunities = [
        {
            "id": f"opportunity-{uuid.uuid4().hex}",
            "monthly": 120,
            "annual": 120 * 12,
            "resource": "synthetic-resource-a",
            "provider": "Synthetic Azure",
            "category": "Synthetic",
            "current": "Synthetic current",
            "recommended": "Synthetic recommended",
            "risk": "Low",
            "confidence": 80,
            "criticality": "Low",
        },
        {
            "id": f"opportunity-{uuid.uuid4().hex}",
            "monthly": 85,
            "annual": 85 * 12,
            "resource": "synthetic-resource-b",
            "provider": "Synthetic Azure",
            "category": "Synthetic",
            "current": "Synthetic current",
            "recommended": "Synthetic recommended",
            "risk": "Low",
            "confidence": 80,
            "criticality": "Low",
        },
    ]
    monthly_savings = sum(item["monthly"] for item in opportunities)
    snapshot = {
        "snapshot_id": f"synthetic-{uuid.uuid4().hex}",
        "captured_on": "2000-01-01",
        "customer": {
            "name": "Synthetic Test Scope",
            "classification": "Synthetic",
        },
        "kpis": {
            "posture": 70,
            "confidence": 80,
            "critical": sum(item["severity"] == "Critical" for item in findings),
            "high": sum(item["severity"] == "High" for item in findings),
            "monthly_spend": 500,
            "potential_monthly_savings": monthly_savings,
            "verified_annual_savings": monthly_savings * 12,
        },
        "providers": [
            {
                "name": "Synthetic Azure",
                "score": 70,
                "confidence": 80,
                "critical": sum(item["severity"] == "Critical" for item in findings),
                "saving": monthly_savings,
            }
        ],
        "findings": findings,
        "opportunities": opportunities,
        "roadmap": [
            {"period": "Synthetic", "items": ["Review fixture evidence"]}
        ],
        "actions": [],
    }
    monkeypatch.setattr(main, "SNAPSHOT", snapshot)
    monkeypatch.setattr(reports, "d", snapshot)
    return snapshot


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_snapshot(synthetic_snapshot):
    result = main.snapshot()
    assert result["kpis"]["confidence"] != result["kpis"]["posture"]
    assert result["snapshot_id"] == synthetic_snapshot["snapshot_id"]


def test_reconciliation(synthetic_snapshot):
    result = main.reconcile()
    expected_critical = sum(
        finding["severity"] == "Critical"
        for finding in synthetic_snapshot["findings"]
    )
    expected_savings = sum(
        opportunity["monthly"]
        for opportunity in synthetic_snapshot["opportunities"]
    )
    assert result["critical"] == expected_critical
    assert result["potential_monthly_savings"] == expected_savings
    assert result["reporting_source"] == "immutable_snapshot"


def test_reports(synthetic_snapshot):
    for report_format in ("pdf", "docx", "xlsx"):
        response = main.report(report_format)
        assert response.status_code == 200
        assert len(response.body) > 1000


def test_legacy_snapshot_reconciliation_and_report_routes_are_denied():
    paths = (
        "/api/v1/snapshot",
        "/api/v1/reconcile",
        "/api/v1/reports/pdf",
    )
    for path in paths:
        assert client.get(path).status_code == 403
