from __future__ import annotations

import json, os, secrets, tempfile, time
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any

from .models import ConsentConfig, TenantAuthorization

BACKEND_ROOT = Path(__file__).resolve().parents[3]
DATA_ROOT = Path(os.getenv("CLOUDOPT_M365_CONSENT_DATA", BACKEND_ROOT / "data" / "m365_consent"))
AUTH_DIR = DATA_ROOT / "authorizations"
STATE_DIR = DATA_ROOT / "states"
CONFIG_PATH = Path(os.getenv("CLOUDOPT_M365_CONSENT_CONFIG", BACKEND_ROOT / "config" / "m365-consent.json"))
for p in (AUTH_DIR, STATE_DIR, CONFIG_PATH.parent): p.mkdir(parents=True, exist_ok=True)
_lock=RLock()


def _atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.stem}-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, indent=2, ensure_ascii=False, default=str)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        try:
            if os.path.exists(tmp): os.unlink(tmp)
        except OSError: pass


def load_config() -> ConsentConfig:
    if not CONFIG_PATH.exists():
        raise RuntimeError(f"M365 consent configuration missing: {CONFIG_PATH}")
    return ConsentConfig.model_validate_json(CONFIG_PATH.read_text(encoding="utf-8-sig"))


def auth_path(customer_id: str, tenant_id: str) -> Path:
    safe=f"{customer_id}--{tenant_id}".replace("/","_").replace("\\","_")
    return AUTH_DIR / f"{safe}.json"


def save_authorization(value: TenantAuthorization) -> TenantAuthorization:
    with _lock: _atomic_json(auth_path(value.customer_id, value.tenant_id), value.model_dump(mode="json"))
    return value


def load_authorization(customer_id: str, tenant_id: str) -> TenantAuthorization | None:
    p=auth_path(customer_id, tenant_id)
    if not p.exists(): return None
    return TenantAuthorization.model_validate_json(p.read_text(encoding="utf-8-sig"))


def create_state(payload: dict[str, Any], ttl_minutes: int) -> str:
    token=secrets.token_urlsafe(48)
    record={**payload,"created_at":time.time(),"expires_at":time.time()+ttl_minutes*60,"used":False}
    _atomic_json(STATE_DIR/f"{token}.json", record)
    return token


def consume_state(token: str) -> dict[str, Any]:
    path=STATE_DIR/f"{token}.json"
    with _lock:
        if not path.exists(): raise ValueError("Invalid or expired consent state")
        record=json.loads(path.read_text(encoding="utf-8-sig"))
        if record.get("used") or time.time()>float(record.get("expires_at",0)):
            raise ValueError("Invalid or expired consent state")
        record["used"]=True; _atomic_json(path, record)
        return record
