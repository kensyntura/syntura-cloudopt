from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import (
    ACTIVE_STATES,
    CONFIG,
    RUNNER,
    STATE_DIR,
    base_job,
    load_job,
    load_jobs,
    now,
    parse_time,
    save_job,
)

HEARTBEAT_TIMEOUT_SECONDS = int(os.getenv("CLOUDOPT_M365_HEARTBEAT_TIMEOUT", "45"))
STARTUP_GRACE_SECONDS = int(os.getenv("CLOUDOPT_M365_STARTUP_GRACE", "30"))


def _read_config() -> dict[str, Any]:
    if not CONFIG.exists():
        return {}
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {}


def connection_payload() -> dict[str, Any]:
    cfg = _read_config()
    configured = RUNNER.exists() and CONFIG.exists()
    services = [
        {
            "key": "identity",
            "name": "Microsoft Entra ID",
            "status": "CONNECTED" if configured else "NOT_CONFIGURED",
        },
        {
            "key": "graph",
            "name": "Microsoft Graph",
            "status": "CONNECTED" if configured else "NOT_CONFIGURED",
        },
    ]
    services.extend(
        {
            "key": key,
            "name": name,
            "status": "CONFIGURED" if configured else "NOT_CONFIGURED",
        }
        for key, name in [
            ("exchange", "Exchange Online"),
            ("defender", "Defender"),
            ("intune", "Intune"),
            ("sharepoint", "SharePoint Online"),
            ("teams", "Microsoft Teams"),
            ("purview", "Purview"),
        ]
    )
    return {
        "id": "m365-syntura",
        "connection_id": "m365-syntura",
        "customer_id": cfg.get("CustomerId", "syntura"),
        "tenant_id": cfg.get("TenantId", ""),
        "tenant_name": cfg.get("TenantName", "SynturaKe Experience center"),
        "state": "CONNECTED" if configured else "NOT_CONFIGURED",
        "status": "CONNECTED" if configured else "NOT_CONFIGURED",
        "worker": "READY" if RUNNER.exists() else "NOT_READY",
        "worker_state": "READY" if RUNNER.exists() else "NOT_READY",
        "services": services,
    }


def test_connection() -> dict[str, Any]:
    connection = connection_payload()
    results: list[dict[str, Any]] = []
    results.append(
        {
            "key": "worker",
            "name": "Assessment worker",
            "status": "READY" if RUNNER.exists() else "ERROR",
            "message": str(RUNNER) if RUNNER.exists() else "Assessment runner not found",
        }
    )
    results.append(
        {
            "key": "config",
            "name": "Connection configuration",
            "status": "READY" if CONFIG.exists() else "ERROR",
            "message": str(CONFIG) if CONFIG.exists() else "M365 runner configuration not found",
        }
    )
    try:
        cfg = _read_config()
        required = [
            "CustomerId",
            "TenantId",
            "TenantName",
            "SharePointAdminUrl",
            "SharePointClientId",
        ]
        missing = [
            key
            for key in required
            if not cfg.get(key) or str(cfg.get(key)).startswith("YOUR-")
        ]
        results.append(
            {
                "key": "settings",
                "name": "Tenant settings",
                "status": "READY" if not missing else "ERROR",
                "message": "Configuration complete"
                if not missing
                else "Missing: " + ", ".join(missing),
            }
        )
    except Exception as exc:  # defensive API boundary
        results.append(
            {"key": "settings", "name": "Tenant settings", "status": "ERROR", "message": str(exc)}
        )

    ready = all(item["status"] == "READY" for item in results)
    return {
        "state": "READY" if ready else "ATTENTION",
        "status": "READY" if ready else "ATTENTION",
        "ready": ready,
        "ok": ready,
        "checked_at": now(),
        "message": "Microsoft 365 connection readiness verified."
        if ready
        else "Connection check completed with outstanding requirements.",
        "connection": connection,
        "checks": results,
    }


def _process_alive(pid: int | None) -> bool:
    if not pid:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = ctypes.windll.kernel32.OpenProcess(
                PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid)
            )
            if not handle:
                return False
            exit_code = wintypes.DWORD()
            ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            ctypes.windll.kernel32.CloseHandle(handle)
            return bool(ok) and exit_code.value == 259  # STILL_ACTIVE
        except Exception:
            return False
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ProcessLookupError, ValueError):
        return False


def _age_seconds(value: str | None) -> float | None:
    parsed = parse_time(value)
    if not parsed:
        return None
    return max(0.0, (datetime.now(timezone.utc) - parsed).total_seconds())


def reconcile_job(job: dict[str, Any]) -> dict[str, Any]:
    status = str(job.get("status", "")).upper()
    if status not in ACTIVE_STATES:
        return job

    pid = job.get("worker_pid")
    alive = _process_alive(int(pid)) if pid else False
    heartbeat_age = _age_seconds(job.get("heartbeat_at"))
    startup_age = _age_seconds(job.get("worker_started_at") or job.get("started_at"))

    within_startup_grace = startup_age is not None and startup_age <= STARTUP_GRACE_SECONDS
    heartbeat_fresh = heartbeat_age is not None and heartbeat_age <= HEARTBEAT_TIMEOUT_SECONDS

    if alive and (heartbeat_fresh or within_startup_grace):
        return job

    reason = "Worker process is no longer running."
    if alive and heartbeat_age is not None and heartbeat_age > HEARTBEAT_TIMEOUT_SECONDS:
        reason = f"Worker heartbeat expired {int(heartbeat_age)} seconds ago."
    elif not pid:
        reason = "Active assessment has no worker process ID."

    job.update(
        status="FAILED",
        stage="Worker terminated",
        message=reason,
        error=reason,
        error_code="WORKER_TERMINATED",
        completed_at=now(),
    )
    save_job(job)
    return job


def get_job(job_id: str) -> dict[str, Any] | None:
    job = load_job(job_id)
    return reconcile_job(job) if job else None


def list_jobs() -> list[dict[str, Any]]:
    return [reconcile_job(job) for job in load_jobs(limit=20)]


def _detached_creation_flags() -> int:
    if os.name != "nt":
        return 0
    return int(getattr(subprocess, "DETACHED_PROCESS", 0)) | int(
        getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    )


def _spawn_worker(job_id: str) -> int:
    backend_root = Path(__file__).resolve().parents[2]
    command = [
        sys.executable,
        "-m",
        "app.m365_orchestration.worker",
        "--job-id",
        job_id,
    ]
    kwargs: dict[str, Any] = {
        "cwd": str(backend_root),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = _detached_creation_flags()
    else:
        kwargs["start_new_session"] = True
    process = subprocess.Popen(command, **kwargs)
    return int(process.pid)


def start_job(connection_id: str = "m365-syntura") -> dict[str, Any]:
    for candidate in list_jobs():
        if str(candidate.get("status", "")).upper() in ACTIVE_STATES:
            return candidate

    connection = connection_payload()
    job_id = "M365-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    job = base_job(job_id, connection_id, connection)
    job.update(
        status="QUEUED",
        stage="Launching durable worker",
        started_at=now(),
        worker_started_at=now(),
        message="Launching independent Microsoft 365 assessment worker...",
    )
    save_job(job)

    try:
        pid = _spawn_worker(job_id)
        job["worker_pid"] = pid
        job["message"] = f"Durable worker started with process ID {pid}."
        save_job(job)
    except Exception as exc:
        job.update(
            status="FAILED",
            stage="Worker launch failed",
            error=str(exc),
            error_code="WORKER_LAUNCH_FAILED",
            message=str(exc),
            completed_at=now(),
        )
        save_job(job)
    return job


def cancel_job(job_id: str) -> dict[str, Any] | None:
    job = load_job(job_id)
    if not job:
        return None
    pid = job.get("worker_pid")
    if pid and _process_alive(int(pid)):
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            else:
                os.killpg(os.getpgid(int(pid)), signal.SIGTERM)
        except Exception:
            pass
    job.update(
        status="CANCELLED",
        stage="Assessment cancelled",
        message="Assessment cancelled by operator.",
        completed_at=now(),
    )
    save_job(job)
    return job
