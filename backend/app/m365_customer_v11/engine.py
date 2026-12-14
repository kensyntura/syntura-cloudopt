from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any

from app.m365_complete11.engine import build as build_complete11


SEVERITY_RANK = {
    "CRITICAL": 4,
    "HIGH": 3,
    "MEDIUM": 2,
    "LOW": 1,
    "INFO": 0,
}


def _publication_id(complete: dict[str, Any]) -> str:
    evidence_run_id = str(complete.get("evidence_run_id") or "").strip()

    if not evidence_run_id:
        created = str(
            complete.get("created_at")
            or datetime.now(timezone.utc).isoformat()
        )
        evidence_run_id = (
            created.replace(":", "")
            .replace("-", "")
            .replace("+", "")
            .replace(".", "")
        )

    if evidence_run_id.upper().endswith("-FINAL1"):
        evidence_run_id = evidence_run_id[:-7]

    if evidence_run_id.upper().endswith("-COMPLETE11"):
        return evidence_run_id

    return f"{evidence_run_id}-COMPLETE11"


def _finding_id(item: dict[str, Any], index: int) -> str:
    return str(
        item.get("finding_id")
        or f"F-M365-C11-{index:03d}"
    )


def _verification_text(item: dict[str, Any]) -> str:
    source = str(item.get("source") or "canonical Microsoft 365 evidence")

    return (
        "Recollect the affected Microsoft 365 evidence after remediation and "
        f"confirm the expected property through {source}."
    )


def _convert_findings(
    complete: dict[str, Any],
) -> list[dict[str, Any]]:
    source_findings = (
        (complete.get("security") or {}).get("findings")
        or []
    )

    findings: list[dict[str, Any]] = []

    for index, item in enumerate(source_findings, 1):
        if not isinstance(item, dict):
            continue

        observed = str(item.get("observed") or "").strip()
        source = str(
            item.get("source")
            or "CloudOpt canonical Microsoft 365 evidence"
        )
        severity = str(item.get("severity") or "MEDIUM").upper()
        area = str(item.get("area") or "Microsoft 365")

        findings.append(
            {
                "finding_id": _finding_id(item, index),
                "title": str(
                    item.get("title")
                    or f"Review {area} configuration"
                ),
                "theme": area,
                "severity": severity,
                "classification": "CONFIRMED",
                "status": str(
                    item.get("status")
                    or "ACTION_REQUIRED"
                ),
                "control_count": 1,
                "control_ids": [
                    _finding_id(item, index)
                ],
                "observed": observed,
                "expected": str(
                    item.get("expected")
                    or "Configuration aligned to the approved Microsoft 365 baseline."
                ),
                "business_impact": (
                    f"This evidence-backed {area} configuration can affect "
                    "security, governance, compliance, or operational assurance."
                ),
                "recommendation": str(
                    item.get("recommendation")
                    or "Review and remediate the observed configuration."
                ),
                "verification": _verification_text(item),
                "confidence": "HIGH",
                "evidence_sources": [source],
                "affected_objects": item.get("affected_objects") or [],
                "kind": item.get("kind") or "SECURITY",
            }
        )

    findings.sort(
        key=lambda item: (
            -SEVERITY_RANK.get(item["severity"], 0),
            item["title"],
        )
    )

    return findings


def _convert_limitations(
    complete: dict[str, Any],
) -> list[dict[str, Any]]:
    security = complete.get("security") or {}
    limitations: list[dict[str, Any]] = []

    for index, item in enumerate(
        security.get("limitations") or [],
        1,
    ):
        if not isinstance(item, dict):
            continue

        limitations.append(
            {
                "control_id": f"C11-LIM-{index:03d}",
                "area": str(
                    item.get("area")
                    or "Microsoft 365"
                ),
                "title": (
                    f"{item.get('area') or 'Microsoft 365'} evidence limitation"
                ),
                "status": "EVIDENCE_LIMITED",
                "severity": "MEDIUM",
                "explanation": str(
                    item.get("reason")
                    or "Required evidence is incomplete."
                ),
                "next_step": (
                    "Resolve the stated evidence, authorization, licensing, or "
                    "Microsoft API limitation and recollect the affected workload."
                ),
                "source": "CloudOpt M365 Complete 1.1",
            }
        )

    offset = len(limitations)

    for index, item in enumerate(
        security.get("verification_queue") or [],
        1,
    ):
        if not isinstance(item, dict):
            continue

        limitations.append(
            {
                "control_id": f"C11-VERIFY-{offset + index:03d}",
                "area": str(
                    item.get("area")
                    or "Microsoft 365"
                ),
                "title": (
                    f"{item.get('area') or 'Microsoft 365'} verification required"
                ),
                "status": "VERIFY_REQUIRED",
                "severity": "MEDIUM",
                "explanation": str(
                    item.get("reason")
                    or "Additional configuration evidence is required."
                ),
                "next_step": (
                    "Collect the exact tenant property required to verify this area."
                ),
                "source": "CloudOpt M365 Complete 1.1",
            }
        )

    return limitations


def _remediation(
    findings: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    for finding in findings:
        severity = finding["severity"]

        phase = (
            "Immediate · 0–30 days"
            if severity in {"CRITICAL", "HIGH"}
            else "Near term · 31–90 days"
        )

        rows.append(
            {
                "finding_id": finding["finding_id"],
                "phase": phase,
                "title": finding["title"],
                "priority": severity,
                "confidence": finding["confidence"],
                "effort": "Medium",
                "owner": "Customer to assign",
                "status": "PROPOSED",
                "action": finding["recommendation"],
                "verification": finding["verification"],
            }
        )

    return rows


def _technical_controls(
    findings: list[dict[str, Any]],
    limitations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    controls: list[dict[str, Any]] = []

    for finding in findings:
        controls.append(
            {
                "control_id": finding["finding_id"],
                "area": finding["theme"],
                "title": finding["title"],
                "status": finding["status"],
                "severity": finding["severity"],
                "observed": finding["observed"],
                "expected": finding["expected"],
                "evidence_source": ", ".join(
                    finding["evidence_sources"]
                ),
                "confidence": finding["confidence"],
                "frameworks": [],
            }
        )

    for limitation in limitations:
        controls.append(
            {
                "control_id": limitation["control_id"],
                "area": limitation["area"],
                "title": limitation["title"],
                "status": limitation["status"],
                "severity": limitation["severity"],
                "observed": limitation["explanation"],
                "expected": (
                    "Required Microsoft 365 evidence available for deterministic evaluation."
                ),
                "evidence_source": limitation["source"],
                "confidence": "MEDIUM",
                "frameworks": [],
            }
        )

    return controls


def _capabilities(
    complete: dict[str, Any],
) -> dict[str, Any]:
    optimization = complete.get("licence_optimization") or {}
    readiness = complete.get("copilot_ai_readiness") or {}
    workloads = {
        str(item.get("name")): item
        for item in complete.get("workloads") or []
        if isinstance(item, dict)
    }

    return {
        "licensing_finops": {
            "state": optimization.get("state"),
            "skus": optimization.get("sku_count"),
            "users": optimization.get("user_count"),
            "feature_feeds": optimization.get(
                "usage_feeds_collected"
            ),
            "recommendations": optimization.get(
                "recommendation_count"
            ),
            "savings_state": optimization.get(
                "savings_state"
            ),
        },
        "endpoint_intune": {
            "state": (
                workloads.get("intune", {}).get("state")
                or (readiness.get("gates") or {}).get("Endpoint")
            ),
        },
        "defender": {
            "state": (
                workloads.get("defender", {}).get("state")
                or (readiness.get("gates") or {}).get(
                    "Threat Protection"
                )
            ),
        },
        "copilot_agent": {
            "state": readiness.get("overall"),
            "broad_deployment": readiness.get(
                "broad_deployment"
            ),
            "controlled_pilot": readiness.get(
                "controlled_pilot"
            ),
        },
    }


def build() -> dict[str, Any]:
    complete = build_complete11()

    if not isinstance(complete, dict):
        raise RuntimeError(
            "M365 Complete 1.1 returned an invalid result."
        )

    publication_id = _publication_id(complete)

    if publication_id.upper().endswith("-FINAL1"):
        raise RuntimeError(
            f"Obsolete FINAL1 publication rejected: {publication_id}"
        )

    findings = _convert_findings(complete)
    limitations = _convert_limitations(complete)
    remediation = _remediation(findings)
    technical_controls = _technical_controls(
        findings,
        limitations,
    )

    severity_counts = Counter(
        item["severity"]
        for item in findings
    )

    security_summary = (
        (complete.get("security") or {}).get("summary")
        or {}
    )

    return {
        "publication_id": publication_id,
        "release": "CloudOpt M365 Complete 1.1",
        "source_release": complete.get("release"),
        "source_state": complete.get("state"),
        "evidence_run_id": complete.get("evidence_run_id"),
        "created_at": complete.get("created_at"),
        "overview": {
            "assurance": (
                "EVIDENCE LIMITED"
                if limitations
                else "EVIDENCE BACKED"
            ),
            "assessment_state": complete.get("state"),
            "confirmed_findings": len(findings),
            "potential_findings": 0,
            "critical_high_actions": (
                severity_counts["CRITICAL"]
                + severity_counts["HIGH"]
            ),
            # Complete 1.1 does not calculate the old control-denominator
            # coverage metric. Do not invent or inherit the FINAL1 percentage.
            "evidence_coverage": "N/A",
            "critical_evidence": "N/A",
            "critical_unknowns": len(limitations),
            "pass_controls": None,
            "fail_controls": len(findings),
            "capabilities": _capabilities(complete),
            "security_summary": security_summary,
        },
        "findings": findings,
        "remediation": remediation,
        "limitations": limitations,
        "technical_controls": technical_controls,
        "copilot_ai_readiness": complete.get(
            "copilot_ai_readiness"
        )
        or {},
        "licence_optimization": complete.get(
            "licence_optimization"
        )
        or {},
        "workloads": complete.get("workloads") or [],
        "integrity": complete.get("integrity") or {},
        "guardrails": complete.get("guardrails") or [],
    }
