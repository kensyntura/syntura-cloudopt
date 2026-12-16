"""Build 8.3.14: additive authorization route contract tests.

These tests use synthetic path segments only and never access customer evidence.
"""
import pytest

from app.cloudopt_execution.activation import _scoped_route


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/v1/scoped/environments"),
    ("POST", "/api/v1/scoped/assessment-plan"),
    ("POST", "/api/v1/scoped/runs"),
    ("POST", "/api/v1/scoped/runs/customer/azure/tenant/subscription/run/execute"),
    ("POST", "/api/v1/scoped/runs/customer/azure/tenant/subscription/run/financial-evidence"),
    ("GET", "/api/v1/scoped/runs/customer/azure/tenant/subscription/run/reports/preview"),
    ("POST", "/api/v1/scoped/runs/customer/azure/tenant/subscription/run/reports/preview"),
    ("GET", "/api/v1/scoped/product/customer/azure/tenant/subscription/run"),
    ("GET", "/api/v1/scoped/azure/customer/tenant/subscription/connection"),
    ("GET", "/api/v1/scoped/azure/customer/tenant/subscription/connection/authorize"),
    ("POST", "/api/v1/scoped/azure/customer/tenant/subscription/connection/disconnect"),
])
def test_expected_scoped_route_is_recognized(method, path):
    assert _scoped_route(method, path) is True


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/v1/snapshot"),
    ("GET", "/api/v1/scoped/runs"),
    ("GET", "/api/v1/scoped/runs/customer/azure/tenant/subscription/run/execute"),
    ("POST", "/api/v1/scoped/product/customer/azure/tenant/subscription/run"),
    ("GET", "/api/v1/scoped/runs/customer/azure/tenant/subscription/run/financial-evidence"),
    ("DELETE", "/api/v1/scoped/runs/customer/azure/tenant/subscription/run/execute"),
    ("POST", "/api/v1/scoped/runs/customer/azure/tenant/subscription/run/reports"),
    ("GET", "/api/v1/scoped/runs/../azure/tenant/subscription/run/execute"),
    ("GET", "/api/v1/scoped/unknown"),
])
def test_unapproved_method_or_route_is_denied(method, path):
    assert _scoped_route(method, path) is False
