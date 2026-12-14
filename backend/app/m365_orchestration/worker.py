from __future__ import annotations

import argparse
import json
import os
import queue
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from app.m365.detailed_publication import publish_detailed_snapshot

from .models import (
    MANIFEST,
    ROOT,
    RUNNER,
    SNAPSHOT,
    STAGE_PROGRESS,
    WORKLOADS,
    load_job,
    log_path,
    now,
    save_job,
    set_workload,
)

HEARTBEAT_INTERVAL_SECONDS = int(os.getenv("CLOUDOPT_M365_HEARTBEAT_INTERVAL", "10"))
WORKER_TIMEOUT_SECONDS = int(os.getenv("CLOUDOPT_M365_WORKER_TIMEOUT", "14400"))

RUNTIME_ROOT = Path(
    os.getenv(
        "CLOUDOPT_M365_RUNTIME_ROOT",
        r"C:\CloudOpt\cloudopt-runtime\m365-r11",
    )
)
MODULE_ROOT = RUNTIME_ROOT / "Modules"
MAESTER_MANIFEST = MODULE_ROOT / "Maester" / "3.0.0" / "Maester.psd1"
PNP_MANIFEST = MODULE_ROOT / "PnP.PowerShell" / "3.5.0" / "PnP.PowerShell.psd1"

KEYWORDS = [
    ("identity", ("identity", "entra", "graph")),
    ("exchange", ("exchange", "exo", "email security")),
    ("defender", ("defender",)),
    ("intune", ("intune", "endpoint")),
    ("sharepoint", ("sharepoint", "onedrive")),
    ("teams", ("microsoft teams", "teams")),
    ("purview", ("purview", "compliance")),
    ("copilot", ("copilot",)),
    ("licensing", ("licensing", "license", "finops")),
]


def infer_progress(line: str) -> int | None:
    match = re.search(r"(?<!\d)(\d{1,3})\s*%", line)
    if match:
        return min(93, max(8, int(int(match.group(1)) * 0.90)))
    match = re.search(r"(\d+)\s*/\s*(\d+)", line)
    if match and int(match.group(2)) > 0:
        return min(93, max(8, int(int(match.group(1)) * 90 / int(match.group(2)))))
    return None


def infer_workload(line: str) -> str | None:
    lowered = line.lower()
    for key, words in KEYWORDS:
        if any(word in lowered for word in words):
            return key
    return None


def reader(stream: Any, output: queue.Queue[str | None]) -> None:
    try:
        for raw in iter(stream.readline, ""):
            output.put(raw.rstrip("\r\n"))
    finally:
        output.put(None)


def powershell_path() -> str:
    configured = os.getenv(
        "CLOUDOPT_PWSH", r"C:\Program Files\PowerShell\7\pwsh.exe"
    )
    if Path(configured).exists():
        return configured
    return "pwsh"


def validate_runtime() -> None:
    missing = [
        str(path)
        for path in (MAESTER_MANIFEST, PNP_MANIFEST, RUNNER)
        if not path.exists()
    ]
    if missing:
        raise RuntimeError(
            "CloudOpt pinned M365 runtime is incomplete. Missing: "
            + "; ".join(missing)
        )


def powershell_literal(value: str) -> str:
    return value.replace("'", "''")


def build_command() -> list[str]:
    validate_runtime()
    bootstrap = (
        "$ErrorActionPreference='Stop';"
        f"Import-Module '{powershell_literal(str(PNP_MANIFEST))}' -Force;"
        f"Import-Module '{powershell_literal(str(MAESTER_MANIFEST))}' -Force;"
        f"& '{powershell_literal(str(RUNNER))}'"
    )
    return [
        powershell_path(),
        "-NoLogo",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        bootstrap,
    ]


def build_worker_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PSModulePath"] = str(MODULE_ROOT)
    env["CLOUDOPT_M365_RUNTIME"] = "r11"
    env["CLOUDOPT_M365_RUNTIME_ROOT"] = str(RUNTIME_ROOT)
    env["CLOUDOPT_M365_MODULE_ROOT"] = str(MODULE_ROOT)
    return env


def read_summary() -> dict[str, Any]:
    summary: dict[str, Any] = {}
    if SNAPSHOT.exists():
        try:
            snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8-sig"))
            summary = snapshot.get("summary", snapshot.get("metrics", {})) or {}
        except (OSError, json.JSONDecodeError):
            summary = {}
    if MANIFEST.exists():
        try:
            manifest = json.loads(MANIFEST.read_text(encoding="utf-8-sig"))
            summary = {
                **summary,
                "posture": manifest.get("posture", summary.get("posture", 0)),
                "evidence_coverage": manifest.get(
                    "evidence_coverage", summary.get("evidence_coverage", 0)
                ),
                "publication_state": manifest.get(
                    "publication_state", "EVIDENCE_INCOMPLETE"
                ),
            }
        except (OSError, json.JSONDecodeError):
            pass
    return summary


def execute(job_id: str) -> int:
    job = load_job(job_id)
    if not job:
        return 2

    job.update(
        status="CONNECTING",
        stage="Preparing pinned R11 worker",
        progress=3,
        percent=3,
        worker_pid=os.getpid(),
        worker_started_at=job.get("worker_started_at") or now(),
        heartbeat_at=now(),
        started_at=job.get("started_at") or now(),
        message="Connecting Microsoft 365 workloads with pinned runtime...",
        error=None,
        error_code=None,
        runtime={
            "release": "r11",
            "module_root": str(MODULE_ROOT),
            "maester_manifest": str(MAESTER_MANIFEST),
            "pnp_manifest": str(PNP_MANIFEST),
        },
    )
    save_job(job)

    command = build_command()
    worker_env = build_worker_env()

    line_queue: queue.Queue[str | None] = queue.Queue()
    started_monotonic = time.monotonic()
    last_heartbeat = 0.0
    active: str | None = None
    lines: list[str] = []

    try:
        with log_path(job_id).open("a", encoding="utf-8") as log_handle:
            log_handle.write(f"[{now()}] Durable worker PID {os.getpid()} starting.\n")
            log_handle.write(f"[{now()}] Runtime module root: {MODULE_ROOT}\n")
            log_handle.write(f"[{now()}] Maester manifest: {MAESTER_MANIFEST}\n")
            log_handle.write(f"[{now()}] PnP manifest: {PNP_MANIFEST}\n")
            log_handle.write(f"[{now()}] Command: {' '.join(command)}\n")
            log_handle.flush()

            process = subprocess.Popen(
                command,
                cwd=str(ROOT),
                env=worker_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            output_thread = threading.Thread(
                target=reader, args=(process.stdout, line_queue), daemon=True
            )
            output_thread.start()

            job["status"] = "COLLECTING"
            job["message"] = "Microsoft 365 collection started with pinned R11 runtime."
            job["heartbeat_at"] = now()
            save_job(job)

            stream_closed = False
            return_code: int | None = None
            while True:
                if time.monotonic() - started_monotonic > WORKER_TIMEOUT_SECONDS:
                    process.kill()
                    raise TimeoutError(
                        f"Assessment worker exceeded {WORKER_TIMEOUT_SECONDS} seconds."
                    )

                try:
                    line = line_queue.get(timeout=1.0)
                    if line is None:
                        stream_closed = True
                    elif line:
                        lines.append(line)
                        log_handle.write(line + "\n")
                        log_handle.flush()

                        selected = infer_workload(line)
                        if selected and selected != active:
                            if active:
                                set_workload(job, active, "COMPLETE", "Collection complete")
                            active = selected
                            set_workload(job, active, "RUNNING", line[-240:])

                        inferred = infer_progress(line)
                        if inferred is not None:
                            floor = STAGE_PROGRESS.get(active or "", 3)
                            job["progress"] = max(
                                int(job.get("progress", 0) or 0), floor, inferred
                            )
                            job["percent"] = job["progress"]
                        job["message"] = line[-240:]
                        job["heartbeat_at"] = now()
                        save_job(job)
                except queue.Empty:
                    pass

                if time.monotonic() - last_heartbeat >= HEARTBEAT_INTERVAL_SECONDS:
                    job["heartbeat_at"] = now()
                    if active:
                        set_workload(
                            job,
                            active,
                            "RUNNING",
                            job.get("message") or "Collection in progress",
                        )
                    save_job(job)
                    last_heartbeat = time.monotonic()

                return_code = process.poll()
                if return_code is not None and stream_closed and line_queue.empty():
                    break

            if return_code != 0:
                tail = lines[-1] if lines else "No worker output was captured."
                raise RuntimeError(
                    f"Assessment worker exited with code {return_code}. {tail}"
                )

        if active:
            set_workload(job, active, "COMPLETE", "Collection complete")
        for key, _ in WORKLOADS:
            if key == "normalization":
                continue
            target = next(
                (item for item in job["workloads"] if item.get("key") == key), None
            )
            if target and target.get("status") in {"WAITING", "RUNNING"}:
                set_workload(job, key, "COMPLETE", "Collection complete")

        set_workload(job, "normalization", "RUNNING", "Normalizing assessment evidence")
        job.update(
            status="NORMALIZING",
            stage="Normalizing CloudOpt assessment",
            progress=94,
            percent=94,
            heartbeat_at=now(),
            message="Normalizing assessment evidence...",
        )
        save_job(job)

        summary = read_summary()

        job.update(
            status="PERSISTING",
            stage="Persisting assessment snapshot",
            progress=98,
            percent=98,
            heartbeat_at=now(),
            message="Persisting completed assessment snapshot...",
        )
        save_job(job)

        publication = publish_detailed_snapshot(
            job_id=job_id,
            source_snapshot=SNAPSHOT,
            backend_root=Path(__file__).resolve().parents[2],
        )

        set_workload(job, "normalization", "COMPLETE", "Normalization complete")
        job.update(
            status="COMPLETED",
            stage="Assessment complete",
            progress=100,
            percent=100,
            heartbeat_at=now(),
            completed_at=now(),
            message="Assessment completed successfully",
            summary=summary,
            **publication,
        )
        save_job(job)
        return 0

    except Exception as exc:
        job.update(
            status="FAILED",
            stage="Assessment failed",
            heartbeat_at=now(),
            completed_at=now(),
            message=str(exc),
            error=str(exc),
            error_code="ASSESSMENT_WORKER_FAILED",
        )
        save_job(job)
        try:
            with log_path(job_id).open("a", encoding="utf-8") as log_handle:
                log_handle.write(f"[{now()}] FAILED: {exc}\n")
        except OSError:
            pass
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="CloudOpt durable M365 assessment worker")
    parser.add_argument("--job-id", required=True)
    arguments = parser.parse_args()
    return execute(arguments.job_id)


if __name__ == "__main__":
    raise SystemExit(main())
