from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv


class SettingsLoader:
    """Singleton settings loader: TTL, paths, lists, timeouts. Reads from env + defaults."""

    _instance: "SettingsLoader | None" = None

    def __new__(cls) -> "SettingsLoader":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init_once()
        return cls._instance

    def _init_once(self) -> None:
        load_dotenv(override=False)
        self.reload()

    def reload(self) -> None:
        self._data_dir = Path(os.getenv("VALUTATRADE_DATA_DIR", "./data")).resolve()
        self._log_dir = Path(os.getenv("VALUTATRADE_LOG_DIR", "./logs")).resolve()
        self._rates_ttl_seconds = int(os.getenv("RATES_TTL_SECONDS", "300"))
        self._base_currency = os.getenv("BASE_CURRENCY", "USD").strip().upper()
        self._request_timeout = int(os.getenv("REQUEST_TIMEOUT", "10"))
        self._initial_usd_balance = float(os.getenv("INITIAL_USD_BALANCE", "1000.0"))
        self._fiat_currencies = _split_list(os.getenv("FIAT_CURRENCIES", "USD,EUR,GBP,RUB"))
        self._crypto_currencies = _split_list(os.getenv("CRYPTO_CURRENCIES", "BTC,ETH,SOL"))
        # Ensure dirs exist
        self._data_dir.mkdir(parents=True, exist_ok=True)
        self._log_dir.mkdir(parents=True, exist_ok=True)
        self._log_level = os.getenv("LOG_LEVEL", "INFO").strip().upper()

    def get(self, key: str, default: object | None = None) -> object | None:
        return getattr(self, key, default)

    @property
    def data_dir(self) -> Path:
        return self._data_dir

    @property
    def log_dir(self) -> Path:
        return self._log_dir

    @property
    def log_level(self) -> int:
        return getattr(logging, self._log_level, logging.INFO)

    @property
    def rates_ttl_seconds(self) -> int:
        return self._rates_ttl_seconds

    @property
    def base_currency(self) -> str:
        return self._base_currency

    @property
    def request_timeout(self) -> int:
        return self._request_timeout

    @property
    def fiat_currencies(self) -> tuple[str, ...]:
        return tuple(self._fiat_currencies)

    @property
    def crypto_currencies(self) -> tuple[str, ...]:
        return tuple(self._crypto_currencies)

    @property
    def initial_usd_balance(self) -> float:
        return self._initial_usd_balance

    @property
    def users_path(self) -> Path:
        return self._data_dir / "users.json"

    @property
    def portfolios_path(self) -> Path:
        return self._data_dir / "portfolios.json"

    @property
    def rates_path(self) -> Path:
        return self._data_dir / "rates.json"

    @property
    def exchange_rates_path(self) -> Path:
        return self._data_dir / "exchange_rates.json"

    @property
    def session_path(self) -> Path:
        return self._data_dir / "session.json"


def _split_list(raw: str) -> list[str]:
    out: list[str] = []
    for item in raw.split(","):
        v = item.strip().upper()
        if v:
            out.append(v)
    return out
