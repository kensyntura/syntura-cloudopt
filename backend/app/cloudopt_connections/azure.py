from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .permissions import permission_domains
from .token_store import store

SESSION = "azure-default"
ARM_SCOPE = "https://management.azure.com/user_impersonation"
OIDC_SCOPES = ["openid", "profile", "offline_access", ARM_SCOPE]
ARM_SUBSCRIPTIONS = "https://management.azure.com/subscriptions?api-version=2022-12-01"


def _config() -> dict[str, str]:
    return {
        "client_id": os.getenv("CLOUDOPT_ENTRA_CLIENT_ID", "").strip(),
        "redirect_uri": os.getenv("CLOUDOPT_ENTRA_REDIRECT_URI", "").strip(),
        "tenant_mode": os.getenv("CLOUDOPT_ENTRA_TENANT_MODE", "organizations").strip() or "organizations",
        "frontend_uri": os.getenv("CLOUDOPT_FRONTEND_URI", "http://localhost:5173").strip(),
    }


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")

def principal_session(tenant_id: str, object_id: str) -> str:
    identity = f"{tenant_id.lower()}\0{object_id.lower()}".encode("utf-8")
    return "azure-principal-" + hashlib.sha256(identity).hexdigest()


def _pending_session(state: str) -> str:
    return "azure-pending-" + hashlib.sha256(state.encode("utf-8")).hexdigest()


def _decode_jwt_payload(token: str) -> dict[str, Any]:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
    except Exception:
        return {}


def _verified_identity(id_token: str, client_id: str, nonce: str) -> dict[str, Any]:
    # Verify the OAuth ID token using tenant-specific Microsoft signing keys.
    import jwt
    from jwt import PyJWKClient
    untrusted = _decode_jwt_payload(id_token)
    tenant = str(untrusted.get("tid") or "")
    import re
    if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", tenant):
        raise RuntimeError("Azure identity tenant unavailable")
    issuer = f"https://login.microsoftonline.com/{tenant}/v2.0"
    key = PyJWKClient(f"https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys").get_signing_key_from_jwt(id_token).key
    claims = jwt.decode(id_token, key, algorithms=["RS256"], audience=client_id, issuer=issuer,
                        options={"require": ["exp", "iat", "iss", "aud", "tid", "nonce"]}, leeway=60)
    if not secrets.compare_digest(str(claims.get("nonce") or ""), nonce):
        raise RuntimeError("Azure OAuth nonce mismatch")
    if not (claims.get("oid") or claims.get("sub")):
        raise RuntimeError("Azure identity subject missing")
    return claims


def _post_form(url: str, values: dict[str, str]) -> dict[str, Any]:
    data = urllib.parse.urlencode(values).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Microsoft token request failed ({exc.code})") from exc


def _get_json(url: str, access_token: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Azure Resource Manager request failed ({exc.code})") from exc


def begin_authorization(session_id: str = SESSION) -> str:
    if not session_id.startswith("azure-principal-"):
        raise RuntimeError("Unscoped Azure authorization is disabled")
    cfg = _config()
    if not cfg["client_id"] or not cfg["redirect_uri"]:
        raise RuntimeError("Set CLOUDOPT_ENTRA_CLIENT_ID and CLOUDOPT_ENTRA_REDIRECT_URI before authorizing Azure.")
    verifier = _b64url(secrets.token_bytes(64))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    store.save(_pending_session(state), {"state": state, "nonce": nonce, "code_verifier": verifier, "created_at": int(time.time()), "session_id": session_id})
    query = urllib.parse.urlencode({
        "client_id": cfg["client_id"],
        "response_type": "code",
        "redirect_uri": cfg["redirect_uri"],
        "response_mode": "query",
        "scope": " ".join(OIDC_SCOPES),
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    })
    return f"https://login.microsoftonline.com/{cfg['tenant_mode']}/oauth2/v2.0/authorize?{query}"


def complete_authorization(code: str, state: str) -> dict[str, Any]:
    cfg = _config()
    pending_key = _pending_session(state)
    pending = store.consume(pending_key) or {}
    if not state or not secrets.compare_digest(state, str(pending.get("state") or "")):
        raise RuntimeError("Azure authorization state validation failed.")
    # State already consumed atomically before validation or code exchange.
    age = int(time.time()) - int(pending.get("created_at") or 0)
    if age < 0 or age > 600 or not pending.get("nonce") or not pending.get("session_id"):
        raise RuntimeError("Azure authorization request expired or invalid")
    result = _post_form(
        f"https://login.microsoftonline.com/{cfg['tenant_mode']}/oauth2/v2.0/token",
        {
            "client_id": cfg["client_id"],
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": cfg["redirect_uri"],
            "code_verifier": str(pending["code_verifier"]),
            "scope": " ".join(OIDC_SCOPES),
        },
    )
    if "access_token" not in result:
        raise RuntimeError("Microsoft token response did not contain an access token")
    if not result.get("id_token"):
        raise RuntimeError("Azure identity token missing")
    claims = _verified_identity(str(result["id_token"]), cfg["client_id"], str(pending["nonce"]))
    session_id = str(pending["session_id"])
    if not session_id.startswith("azure-principal-"):
        raise RuntimeError("Unscoped Azure authorization is disabled")
    store.save(session_id, {
        "access_token": result["access_token"],
        "refresh_token": result.get("refresh_token"),
        "expires_at": int(time.time()) + int(result.get("expires_in") or 3600),
        "tenant_id": claims.get("tid"),
        "subject": claims.get("oid") or claims.get("sub"),
        "username": claims.get("preferred_username"),
    })
    store.delete(pending_key)
    return connection_status(session_id)


def _token(session_id: str = SESSION, minimum_ttl_seconds: int = 120) -> dict[str, Any] | None:
    value = store.load(session_id)
    if not value or not value.get("access_token"):
        return None
    if int(value.get("expires_at") or 0) - int(time.time()) > minimum_ttl_seconds:
        return value
    refresh = value.get("refresh_token")
    cfg = _config()
    if not refresh:
        store.delete(session_id)
        return None
    result = _post_form(
        f"https://login.microsoftonline.com/{cfg['tenant_mode']}/oauth2/v2.0/token",
        {
            "client_id": cfg["client_id"],
            "grant_type": "refresh_token",
            "refresh_token": str(refresh),
            "scope": " ".join(OIDC_SCOPES),
        },
    )
    value.update({
        "access_token": result["access_token"],
        "refresh_token": result.get("refresh_token") or refresh,
        "expires_at": int(time.time()) + int(result.get("expires_in") or 3600),
    })
    store.save(session_id, value)
    return value


def subscriptions(session_id: str = SESSION) -> list[dict[str, Any]]:
    token = _token(session_id)
    if not token:
        return []
    from urllib.parse import urlsplit
    url = ARM_SUBSCRIPTIONS
    output = []
    seen_urls = set()
    while url:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc.lower() != "management.azure.com" or parts.path != "/subscriptions" or url in seen_urls:
            raise RuntimeError("Untrusted or repeated Azure ARM pagination URL")
        if len(seen_urls) >= 100:
            raise RuntimeError("Azure ARM pagination limit exceeded")
        seen_urls.add(url)
        payload = _get_json(url, str(token["access_token"]))
        if not isinstance(payload, dict) or not isinstance(payload.get("value"), list):
            raise RuntimeError("Invalid Azure ARM subscription response")
        for item in payload["value"]:
            if not isinstance(item, dict):
                continue
            output.append({"subscription_id": item.get("subscriptionId"),
                           "display_name": item.get("displayName"),
                           "state": item.get("state"),
                           "tenant_id": item.get("tenantId") or token.get("tenant_id")})
        url = payload.get("nextLink")
    return output


def connection_status(session_id: str = SESSION) -> dict[str, Any]:
    cfg = _config()
    configured = bool(cfg["client_id"] and cfg["redirect_uri"])
    token = _token(session_id) if configured else None
    subs: list[dict[str, Any]] = []
    arm_error = None
    if token:
        try:
            subs = subscriptions(session_id)
        except Exception as exc:
            arm_error = str(exc)
    connected = bool(token and not arm_error)
    permissions = permission_domains()
    if connected:
        for domain in permissions:
            domain["state"] = "DISCOVERY_PENDING"
        permissions[0]["state"] = "VALIDATED" if subs else "NO_SUBSCRIPTIONS_VISIBLE"
    return {
        "provider": "azure",
        "state": "CONNECTED" if connected else "CONFIGURED" if configured else "CONFIGURATION_REQUIRED",
        "connected": connected,
        "tenant_mode": cfg["tenant_mode"],
        "tenant_id": token.get("tenant_id") if token else None,
        "username": token.get("username") if token else None,
        "pkce_required": True,
        "frontend_secret_allowed": False,
        "authorization_url": "/api/connections/azure/authorize" if configured and not connected else None,
        "permissions": permissions,
        "permission_domains": permissions,
        "subscriptions": subs,
        "subscription_count": len(subs),
        "arm_error": arm_error,
    }


def disconnect(session_id: str = SESSION) -> dict[str, Any]:
    store.delete(session_id)
    return connection_status(session_id)
