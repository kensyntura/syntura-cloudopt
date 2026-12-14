from __future__ import annotations
import json
import os
import shutil
import subprocess
from typing import Any
from fastapi import HTTPException


def _powershell() -> str:
    exe = shutil.which("pwsh") or shutil.which("powershell")
    if not exe:
        raise HTTPException(503, "PowerShell was not found for Azure Resource Graph transport.")
    return exe


def _run(query: str, subscriptions: list[str], first: int, skip: int, timeout: int) -> dict[str, Any]:
    clean = [str(x).strip() for x in subscriptions if str(x).strip()]
    if not clean:
        raise HTTPException(409, "No Azure subscriptions selected for Resource Graph query.")

    env = os.environ.copy()
    env["CLOUDOPT_ARG_SUBSCRIPTIONS"] = json.dumps(clean)
    env["CLOUDOPT_ARG_QUERY"] = query
    env["CLOUDOPT_ARG_FIRST"] = str(first)
    env["CLOUDOPT_ARG_SKIP"] = str(skip)

    command = """
$ErrorActionPreference = 'Stop'
$subs = @(ConvertFrom-Json $env:CLOUDOPT_ARG_SUBSCRIPTIONS)
if ($subs.Count -eq 0) { throw 'No subscriptions were passed to Azure Resource Graph.' }
$argsList = @('graph','query','--subscriptions') + $subs + @('-q',$env:CLOUDOPT_ARG_QUERY,'--first',$env:CLOUDOPT_ARG_FIRST,'--skip',$env:CLOUDOPT_ARG_SKIP,'--output','json','--only-show-errors')
$output = & az @argsList 2>&1
if ($LASTEXITCODE -ne 0) { throw ($output | Out-String) }
$output | Out-String
""".strip()

    try:
        cp = subprocess.run(
            [_powershell(), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "Azure Resource Graph query timed out.") from exc

    if cp.returncode:
        raise HTTPException(502, (cp.stderr or cp.stdout or "az graph query failed")[-5000:])

    try:
        return json.loads(cp.stdout.strip() or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(502, f"az graph query returned invalid JSON: {exc}; output={cp.stdout[-1000:]}") from exc


def query_all(subscriptions: list[str], query: str, timeout: int = 180) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    skip = 0
    pages = 0
    reported: int | None = None

    while True:
        pages += 1
        if pages > 10000:
            raise HTTPException(500, "Azure Resource Graph paging safety limit exceeded.")

        response = _run(query, subscriptions, 1000, skip, timeout)
        data = response.get("data") or []
        if not isinstance(data, list):
            raise HTTPException(502, "az graph query did not return data as a list.")

        rows.extend(item for item in data if isinstance(item, dict))

        if reported is None:
            value = response.get("total_records", response.get("totalRecords"))
            if value is not None:
                reported = int(value)

        count = int(response.get("count", len(data)) or 0)
        if count < 1000:
            break
        skip += count

    return rows, {
        "transport": "PowerShell -> az graph query",
        "pages": pages,
        "reported_total": reported,
        "collected": len(rows),
        "reconciled": reported is None or reported == len(rows),
    }
