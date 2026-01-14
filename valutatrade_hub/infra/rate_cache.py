from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from valutatrade_hub.exceptions import CurrencyNotFoundError
from valutatrade_hub.infra.settings import SettingsLoader
from valutatrade_hub.infra.storage import JsonStorage


@dataclass(frozen=True)
class RateLookup:
    rate: float | None
    updated_at: datetime | None
    source: str | None
    stale: bool


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        v = value.replace("Z", "+00:00")
        return datetime.fromisoformat(v)
    except ValueError:
        return None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RateCache:
    """Reads/validates rates.json, checks TTL, returns rate and supports inversion."""

    def __init__(
        self,
        rates_path: Path | None = None,
        ttl_seconds: int | None = None,
        storage: JsonStorage | None = None,
    ) -> None:
        settings = SettingsLoader()
        self._rates_path = rates_path or settings.rates_path
        self._ttl_seconds = int(ttl_seconds if ttl_seconds is not None else settings.rates_ttl_seconds)
        self._storage = storage or JsonStorage()
        self._storage.ensure_json(self._rates_path, default={"pairs": {}, "last_refresh": None})

    def _load(self) -> dict[str, Any]:
        raw = self._storage.load_json(self._rates_path, default={"pairs": {}, "last_refresh": None})
        if not isinstance(raw, dict):
            return {"pairs": {}, "last_refresh": None}
        pairs = raw.get("pairs") if isinstance(raw.get("pairs"), dict) else {}
        last_refresh = raw.get("last_refresh")
        return {"pairs": pairs, "last_refresh": last_refresh}

    def is_fresh(self) -> bool:
        data = self._load()
        lr = _parse_dt(data.get("last_refresh"))
        if lr is None:
            return False
        age = (_utc_now() - lr).total_seconds()
        return age <= self._ttl_seconds

    def get_rate(self, from_code: str, to_code: str) -> RateLookup:
        from_code = str(from_code).strip().upper()
        to_code = str(to_code).strip().upper()
        if not from_code or not to_code:
            raise CurrencyNotFoundError(f"{from_code}->{to_code}")
        data = self._load()
        pairs: dict[str, Any] = data["pairs"]
        stale = not self.is_fresh()
        pair = f"{from_code}_{to_code}"
        rev = f"{to_code}_{from_code}"

        if pair in pairs:
            info = pairs[pair]
            rate = float(info.get("rate"))
            updated = _parse_dt(info.get("updated_at")) or _parse_dt(data.get("last_refresh"))
            source = str(info.get("source")) if info.get("source") else None
            return RateLookup(rate=rate, updated_at=updated, source=source, stale=stale)

        if rev in pairs:
            info = pairs[rev]
            rate_raw = float(info.get("rate"))
            if rate_raw == 0:
                return RateLookup(rate=None, updated_at=None, source=None, stale=stale)
            rate = 1.0 / rate_raw
            updated = _parse_dt(info.get("updated_at")) or _parse_dt(data.get("last_refresh"))
            source = str(info.get("source")) if info.get("source") else None
            return RateLookup(rate=rate, updated_at=updated, source=source, stale=stale)

        return RateLookup(rate=None, updated_at=_parse_dt(data.get("last_refresh")), source=None, stale=stale)
