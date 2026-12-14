from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field

ConsentState = Literal["NOT_AUTHORIZED", "PENDING", "AUTHORIZED", "FAILED", "REVOKED"]
WorkloadState = Literal[
    "READY", "PERMISSION_REQUIRED", "NOT_LICENSED", "NOT_ENABLED",
    "API_NOT_AVAILABLE", "AUTHENTICATION_FAILED", "NOT_TESTED"
]

class ConsentConfig(BaseModel):
    client_id: str
    redirect_uri: str
    application_display_name: str = "Syntura CloudOpt"
    authority_host: str = "https://login.microsoftonline.com"
    scope: str = "https://graph.microsoft.com/.default"
    state_ttl_minutes: int = 15

class TenantAuthorization(BaseModel):
    customer_id: str
    tenant_id: str
    tenant_domain: str | None = None
    consent_state: ConsentState = "NOT_AUTHORIZED"
    consented_at: datetime | None = None
    consent_verified_at: datetime | None = None
    application_client_id: str
    credential_reference: str | None = None
    authorization_version: str = "r12-consent-v1"
    enabled_workloads: list[str] = Field(default_factory=lambda: [
        "graph", "exchange", "sharepoint", "teams", "intune", "defender", "purview"
    ])
    workload_readiness: dict[str, WorkloadState] = Field(default_factory=dict)
    last_connection_test: datetime | None = None
    last_successful_assessment: str | None = None
    notes: list[str] = Field(default_factory=list)

class AuthorizationRequest(BaseModel):
    customer_id: str
    tenant_id: str
    tenant_domain: str | None = None
    return_path: str = "/"

class ReadinessUpdate(BaseModel):
    workload_readiness: dict[str, WorkloadState]
    credential_reference: str | None = None
    notes: list[str] = Field(default_factory=list)

class AuthorizationStatus(BaseModel):
    authorization: TenantAuthorization | None
    can_run_assessment: bool
    blockers: list[str]
    required_workloads: list[str]
    permissions_disclosure: list[dict[str, Any]]
