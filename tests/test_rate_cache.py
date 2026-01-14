from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from valutatrade_hub.infra.rate_cache import RateCache
from valutatrade_hub.infra.storage import JsonStorage


def test_rate_cache_stale(tmp_path: Path) -> None:
    rates_path = tmp_path / "rates.json"
    lr = (datetime.now(timezone.utc) - timedelta(seconds=10)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    payload = {
        "pairs": {
            "BTC_USD": {"rate": 60000.0, "updated_at": lr, "source": "CoinGecko"},
        },
        "last_refresh": lr,
    }
    rates_path.write_text(json.dumps(payload), encoding="utf-8")
    cache = RateCache(rates_path=rates_path, ttl_seconds=1, storage=JsonStorage())
    assert cache.is_fresh() is False
