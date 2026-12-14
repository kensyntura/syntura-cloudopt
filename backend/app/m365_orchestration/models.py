from __future__ import annotations

import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(
    os.getenv(
        "CLOUDOPT_M365_ROOT",
        r"C:\CloudOpt\cloudopt-0.4.0-m365",
    )
)

STATE_DIR = Path(
    os.getenv(
        "CLOUDOPT_M365_STATE",
        r"C:\CloudOpt\cloudopt-0.2.0-alpha\backend\data\m365_jobs",
    )
)

RUNNER = ROOT / "scripts" / "Invoke-CloudOptM365Complete.ps1"
CONFIG = ROOT / "config" / "m365-runner.json"
SNAPSHOT = ROOT / "output" / "m365-assessment.json"
MANIFEST = ROOT / "output" / "m365-run-manifest.json"

STATE_DIR.mkdir(parents=True, exist_ok=True)


WORKLOADS = [
    ("identity", "Identity & Access"),
    ("exchange", "Exchange & Email Security"),
    ("defender", "Defender"),
    ("intune", "Endpoint & Intune"),
    ("sharepoint", "SharePoint & OneDrive"),
    ("teams", "Microsoft Teams"),
    ("purview", "Purview & Governance"),
    ("copilot", "Copilot Readiness"),
    ("licensing", "Licensing & FinOps"),
    ("normalization", "CloudOpt normalization"),
]


STAGE_PROGRESS = {
    "identity": 8,
    "exchange": 20,
    "defender": 32,
    "intune": 44,
    "sharepoint": 56,
    "teams": 68,
    "purview": 78,
    "copilot": 86,
    "licensing": 90,
    "normalization": 94,
}


ACTIVE_STATES = {
    "QUEUED",
    "CONNECTING",
    "COLLECTING",
    "RUNNING",
    "EVALUATING",
    "NORMALIZING",
    "PERSISTING",
}


TERMINAL_STATES = {
    "COMPLETED",
    "FAILED",
    "CANCELLED",
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None

    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    except (TypeError, ValueError):
        return None


def base_job(
    job_id: str,
    connection_id: str,
    connection: dict[str, Any],
) -> dict[str, Any]:

    return {
        "id": job_id,
        "connection_id": connection_id,
        "customer_id": connection.get(
            "customer_id",
            "syntura",
        ),
        "tenant_id": connection.get(
            "tenant_id",
            "",
        ),
        "tenant_name": connection.get(
            "tenant_name",
            "SynturaKe Experience center",
        ),
        "assessment_type": "FULL",
        "baseline_version": os.getenv(
            "CLOUDOPT_M365_BASELINE_VERSION",
            "0.4.0",
        ),
        "status": "QUEUED",
        "stage": "Queued",
        "progress": 0,
        "percent": 0,
        "message": "Assessment queued",
        "error": None,
        "error_code": None,
        "worker_pid": None,
        "worker_started_at": None,
        "heartbeat_at": None,
        "current_workload": None,
        "started_at": None,
        "updated_at": now(),
        "completed_at": None,
        "workloads": [
            {
                "key": key,
                "name": name,
                "status": "WAITING",
                "message": None,
            }
            for key, name in WORKLOADS
        ],
        "domains": [],
        "summary": None,
    }


def sync_job(
    job: dict[str, Any],
) -> dict[str, Any]:

    progress = int(
        job.get(
            "progress",
            job.get("percent", 0),
        )
        or 0
    )

    progress = max(
        0,
        min(100, progress),
    )

    job["progress"] = progress
    job["percent"] = progress
    job["updated_at"] = now()

    domains: list[dict[str, Any]] = []

    for workload in job.get(
        "workloads",
        [],
    ):

        if workload.get("key") == "normalization":
            continue

        status = str(
            workload.get(
                "status",
                "WAITING",
            )
        ).upper()

        if status in {
            "COMPLETE",
            "COMPLETED",
        }:
            domain_progress = 100

        elif status == "RUNNING":
            domain_progress = max(
                STAGE_PROGRESS.get(
                    str(
                        workload.get(
                            "key"
                        )
                    ),
                    0,
                ),
                progress,
            )

        else:
            domain_progress = 0

        domains.append(
            {
                "domain": workload.get(
                    "name"
                ),
                "status": status,
                "progress": min(
                    100,
                    domain_progress,
                ),
                "message": workload.get(
                    "message"
                ),
            }
        )

    job["domains"] = domains

    return job


def job_path(
    job_id: str,
) -> Path:

    return STATE_DIR / f"{job_id}.json"


def log_path(
    job_id: str,
) -> Path:

    return STATE_DIR / f"{job_id}.log"


def atomic_write_json(
    path: Path,
    value: dict[str, Any],
) -> None:
    """
    Persist CloudOpt job state safely.

    Windows can temporarily lock the destination JSON while another
    process, antivirus scanner, indexer, or reader has the file open.

    The write therefore uses:

      1. A temporary file in the same directory.
      2. Explicit flush and fsync.
      3. Atomic os.replace().
      4. Retry/backoff for Windows access/sharing violations.
      5. Safe cleanup of abandoned temporary files.

    The existing destination remains intact until os.replace()
    succeeds.
    """

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.stem}-",
        suffix=".tmp",
        dir=str(path.parent),
    )

    replace_succeeded = False
    last_error: OSError | None = None

    try:

        with os.fdopen(
            fd,
            "w",
            encoding="utf-8",
        ) as handle:

            json.dump(
                value,
                handle,
                indent=2,
                ensure_ascii=False,
            )

            handle.flush()
            os.fsync(
                handle.fileno()
            )

        #
        # Retry schedule:
        #
        # 100 ms
        # 200 ms
        # 300 ms
        # ...
        # 800 ms
        #
        # Maximum additional wait:
        # approximately 3.6 seconds.
        #

        for attempt in range(8):

            try:

                os.replace(
                    temporary_name,
                    path,
                )

                replace_succeeded = True

                return

            except PermissionError as exc:

                last_error = exc

            except OSError as exc:

                #
                # Windows:
                #
                # 5  = ERROR_ACCESS_DENIED
                # 32 = ERROR_SHARING_VIOLATION
                #

                winerror = getattr(
                    exc,
                    "winerror",
                    None,
                )

                if winerror not in {
                    5,
                    32,
                }:
                    raise

                last_error = exc

            time.sleep(
                0.10 * (attempt + 1)
            )

        raise RuntimeError(
            "Unable to persist CloudOpt job state "
            "after 8 attempts. "
            f"Destination: {path}. "
            f"Last error: {last_error}"
        )

    finally:

        if not replace_succeeded:

            try:

                if os.path.exists(
                    temporary_name
                ):
                    os.unlink(
                        temporary_name
                    )

            except OSError:
                pass


def save_job(
    job: dict[str, Any],
    touch: bool = True,
) -> dict[str, Any]:

    if touch:
        sync_job(job)

    atomic_write_json(
        job_path(
            str(job["id"])
        ),
        job,
    )

    return job


def load_job(
    job_id: str,
) -> dict[str, Any] | None:

    path = job_path(job_id)

    if not path.exists():
        return None

    try:

        job = json.loads(
            path.read_text(
                encoding="utf-8"
            )
        )

        return sync_job(job)

    except (
        OSError,
        json.JSONDecodeError,
    ):
        return None


def load_jobs(
    limit: int = 20,
) -> list[dict[str, Any]]:

    rows: list[
        dict[str, Any]
    ] = []

    for path in sorted(
        STATE_DIR.glob(
            "*.json"
        ),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    ):

        if len(rows) >= limit:
            break

        try:

            rows.append(
                sync_job(
                    json.loads(
                        path.read_text(
                            encoding="utf-8"
                        )
                    )
                )
            )

        except (
            OSError,
            json.JSONDecodeError,
        ):
            continue

    return rows


def set_workload(
    job: dict[str, Any],
    key: str,
    status: str,
    message: str | None = None,
) -> None:

    status = status.upper()

    for workload in job.get(
        "workloads",
        [],
    ):

        if workload.get(
            "key"
        ) == key:

            workload["status"] = status
            workload["message"] = message

            break

    if status == "RUNNING":

        job[
            "current_workload"
        ] = key

        floor = STAGE_PROGRESS.get(
            key,
            3,
        )

        job["progress"] = max(
            int(
                job.get(
                    "progress",
                    0,
                )
                or 0
            ),
            floor,
        )

        name = next(
            (
                name
                for workload_key, name
                in WORKLOADS
                if workload_key == key
            ),
            key,
        )

        job["stage"] = (
            f"Assessing {name}"
        )

    sync_job(job)