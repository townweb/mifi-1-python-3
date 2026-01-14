from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from valutatrade_hub.infra.storage import JsonStorage


def _utc_iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class HistoryRecord:
    pair: str
    from_currency: str
    to_currency: str
    rate: float
    timestamp: str
    source: str
    meta: dict[str, Any]

    @property
    def record_id(self) -> str:
        return f"{self.pair}_{self.timestamp}"


class ParserStorage:
    """Stores snapshot rates.json + history exchange_rates.json (list) with atomic writes."""

    def __init__(self, rates_path: Path, history_path: Path, storage: JsonStorage | None = None) -> None:
        self._rates_path = rates_path
        self._history_path = history_path
        self._storage = storage or JsonStorage()
        self._storage.ensure_json(self._rates_path, default={"pairs": {}, "last_refresh": None})
        self._storage.ensure_json(self._history_path, default=[])

    def write_snapshot(self, pairs: dict[str, dict[str, Any]], last_refresh: str | None = None) -> None:
        payload = {"pairs": pairs, "last_refresh": last_refresh or _utc_iso_now()}
        self._storage.save_json(self._rates_path, payload)

    def append_history(self, records: list[HistoryRecord]) -> None:
        existing = self._storage.load_json(self._history_path, default=[])
        if not isinstance(existing, list):
            existing = []
        existing_ids = {str(r.get("id")) for r in existing if isinstance(r, dict) and r.get("id")}
        for rec in records:
            if rec.record_id in existing_ids:
                continue
            existing.append(
                {
                    "id": rec.record_id,
                    "from_currency": rec.from_currency,
                    "to_currency": rec.to_currency,
                    "rate": rec.rate,
                    "timestamp": rec.timestamp,
                    "source": rec.source,
                    "meta": rec.meta,
                }
            )
            existing_ids.add(rec.record_id)
        self._storage.save_json(self._history_path, existing)
