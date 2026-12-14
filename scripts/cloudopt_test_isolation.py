from __future__ import annotations

import ipaddress
import os
import sys
from pathlib import Path
from typing import Any


_CREDENTIAL_PREFIXES = (
    "AZURE_",
    "ARM_",
    "AWS_",
    "GOOGLE_",
    "MSI_",
    "IDENTITY_",
    "CLOUDOPT_",
    "MSAL_",
)
_ESSENTIAL_ENVIRONMENT = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATHEXT")
_BLOCKED_EVENTS = frozenset(
    {
        "os.exec",
        "os.fork",
        "os.posix_spawn",
        "os.spawn",
        "os.system",
        "socket.sendmsg",
        "socket.sendto",
        "subprocess.Popen",
    }
)
_FILE_EVENTS = frozenset(
    {
        "open",
        "os.chmod",
        "os.chown",
        "os.link",
        "os.listdir",
        "os.mkdir",
        "os.remove",
        "os.rename",
        "os.replace",
        "os.rmdir",
        "os.scandir",
        "os.stat",
        "os.symlink",
        "os.truncate",
        "os.utime",
    }
)
_PROTECTED_REPOSITORY_PATHS = (
    "backend/data",
    "backend/runtime",
    "backend/customer-workspaces",
    "backend/customer_workspaces",
    "backend/customer-evidence",
    "backend/customer_evidence",
    "backend/manifests",
    "backend/evidence",
    "backend/logs",
    "backend/reports",
    "backend/backups",
    "backend/generated-reports",
    "backend/generated_reports",
    "data",
    "runtime",
    "customer-workspaces",
    "customer_workspaces",
    "customer-evidence",
    "customer_evidence",
    "customer-manifests",
    "customer_manifests",
    "manifests",
    "evidence",
    "logs",
    "reports",
    "backups",
    "generated-reports",
    "generated_reports",
)


def install_test_isolation(repository_root: str | os.PathLike[str]) -> None:
    root = Path(repository_root).resolve()
    home = Path.home()
    protected_roots = {
        (root / relative).resolve()
        for relative in _PROTECTED_REPOSITORY_PATHS
    }
    protected_roots.update(
        {
            (home / ".azure").resolve(),
            (home / ".aws").resolve(),
            (home / ".config" / "azure").resolve(),
            (home / ".config" / "gcloud").resolve(),
        }
    )
    essential = {
        name: os.environ[name]
        for name in _ESSENTIAL_ENVIRONMENT
        if name in os.environ
    }
    os.environ.clear()
    os.environ.update(essential)

    checking_path = False

    def is_loopback(host: Any) -> bool:
        if isinstance(host, bytes):
            host = host.decode("ascii", errors="ignore")
        if not isinstance(host, str):
            return False
        if host.lower() == "localhost":
            return True
        try:
            return ipaddress.ip_address(host.split("%", 1)[0]).is_loopback
        except ValueError:
            return False

    def audit(event: str, arguments: tuple[Any, ...]) -> None:
        nonlocal checking_path
        if event in {"socket.connect", "socket.connect_ex", "socket.bind"}:
            address = arguments[1] if len(arguments) > 1 else None
            host = address[0] if isinstance(address, tuple) and address else None
            if is_loopback(host):
                return
            raise PermissionError("Test isolation blocked non-loopback networking.")
        if event == "socket.getaddrinfo":
            host = arguments[0] if arguments else None
            if is_loopback(host):
                return
            raise PermissionError("Test isolation blocked external name resolution.")
        if event in _BLOCKED_EVENTS:
            raise PermissionError("Test isolation blocked external activity.")
        if checking_path or event not in _FILE_EVENTS or not arguments:
            return
        checking_path = True
        try:
            for raw_path in arguments[:2]:
                if not isinstance(raw_path, (str, bytes, os.PathLike)):
                    continue
                candidate = Path(os.fsdecode(raw_path)).resolve()
                if any(
                    candidate == protected or protected in candidate.parents
                    for protected in protected_roots
                ):
                    raise PermissionError("Test isolation blocked protected data access.")
        finally:
            checking_path = False

    sys.addaudithook(audit)
    if any(name.upper().startswith(_CREDENTIAL_PREFIXES) for name in os.environ):
        raise RuntimeError("Test isolation could not clear credential environment.")
    for event, arguments in (
        ("open", (str(root / "backend" / "data" / ".synthetic-guard-probe"), "r", 0)),
        ("subprocess.Popen", ("synthetic", (), None, None)),
        ("socket.connect", (None, ("192.0.2.1", 0))),
    ):
        try:
            sys.audit(event, *arguments)
        except PermissionError:
            continue
        raise RuntimeError("Test isolation guard failed its synthetic probe.")
