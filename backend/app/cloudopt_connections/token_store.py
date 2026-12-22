from __future__ import annotations

from threading import RLock
from typing import Any


class TokenStore:
    """In-process, server-side token boundary for the controlled real-tenant RC.

    Tokens never enter browser storage or frontend responses. Reauthorization is
    intentionally required after a backend restart. Replace with an encrypted,
    tenant-isolated cache before hosted multi-tenant production use.
    """

    def __init__(self) -> None:
        self._lock = RLock()
        self._values: dict[str, dict[str, Any]] = {}

    def load(self, subject: str) -> dict[str, Any] | None:
        with self._lock:
            value = self._values.get(subject)
            return dict(value) if value else None

    def save(self, subject: str, cache: dict[str, Any]) -> None:
        with self._lock:
            self._values[subject] = dict(cache)

    def consume(self, subject: str) -> dict[str, Any] | None:
        # Atomic one-time state retrieval under the existing lock.
        with self._lock:
            value = self._values.pop(subject, None)
            return dict(value) if value else None

    def delete(self, subject: str) -> None:
        with self._lock:
            self._values.pop(subject, None)


store = TokenStore()
