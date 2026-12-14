from __future__ import annotations
from collections import defaultdict
from typing import Iterable
from .models import EvidenceEnvelope

class EvidenceRegistry:
    def __init__(self) -> None:
        self._items: dict[tuple[str, str], EvidenceEnvelope] = {}
        self._history: dict[tuple[str, str], list[EvidenceEnvelope]] = defaultdict(list)

    def put(self, envelope: EvidenceEnvelope) -> None:
        key = (envelope.provider.lower(), envelope.key)
        self._items[key] = envelope
        self._history[key].append(envelope)

    def put_many(self, envelopes: Iterable[EvidenceEnvelope]) -> None:
        for envelope in envelopes:
            self.put(envelope)

    def get(self, provider: str, key: str) -> EvidenceEnvelope | None:
        return self._items.get((provider.lower(), key))

    def history(self, provider: str, key: str) -> list[EvidenceEnvelope]:
        return list(self._history.get((provider.lower(), key), []))

    def snapshot(self) -> list[dict]:
        return [item.to_dict() for item in self._items.values()]
