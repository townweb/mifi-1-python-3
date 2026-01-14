from __future__ import annotations

import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import requests

from valutatrade_hub.exceptions import ApiRequestError
from valutatrade_hub.parser_service.config import ParserConfig


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class BaseApiClient(ABC):
    @abstractmethod
    def fetch_rates(self) -> tuple[dict[str, float], str, dict[str, Any]]:
        """Return: (rates_map, updated_at_iso, meta) rates_map unified format: {'BTC_USD': 59337.21, ...}"""

    @property
    @abstractmethod
    def source_name(self) -> str:
        raise NotImplementedError


class CoinGeckoClient(BaseApiClient):
    def __init__(self, config: ParserConfig) -> None:
        self._config = config
        self._url = "https://api.coingecko.com/api/v3/simple/price"

    @property
    def source_name(self) -> str:
        return "CoinGecko"

    def fetch_rates(self) -> tuple[dict[str, float], str, dict[str, Any]]:
        ids = []
        for code in self._config.crypto_currencies:
            cg_id = self._config.crypto_id_map.get(code)
            if cg_id:
                ids.append(cg_id)
        if not ids:
            return {}, _iso(datetime.now(timezone.utc)), {"status_code": None}
        params = {"ids": ",".join(ids), "vs_currencies": self._config.base_fiat_currency.lower()}
        headers: dict[str, str] = {}
        if self._config.coingecko_api_key:
            headers["x-cg-pro-api-key"] = self._config.coingecko_api_key
        start = time.perf_counter()
        try:
            resp = requests.get(self._url, params=params, headers=headers, timeout=self._config.request_timeout)
        except requests.RequestException as exc:
            raise ApiRequestError(f"{self.source_name}: network error: {exc}") from exc
        ms = int((time.perf_counter() - start) * 1000)
        if resp.status_code != 200:
            raise ApiRequestError(f"{self.source_name}: HTTP {resp.status_code}")
        data = resp.json()
        rates: dict[str, float] = {}
        vs = self._config.base_fiat_currency.upper()
        for code, cg_id in self._config.crypto_id_map.items():
            if cg_id not in data:
                continue
            val = data[cg_id].get(vs.lower())
            if isinstance(val, (int, float)):
                rates[f"{code}_{vs}"] = float(val)
        updated_at = _iso(datetime.now(timezone.utc))
        meta = {"request_ms": ms, "status_code": resp.status_code, "etag": resp.headers.get("ETag")}
        return rates, updated_at, meta


class ExchangeRateApiClient(BaseApiClient):
    def __init__(self, config: ParserConfig) -> None:
        self._config = config
        self._base_url = "https://v6.exchangerate-api.com/v6"

    @property
    def source_name(self) -> str:
        return "ExchangeRate-API"

    def fetch_rates(self) -> tuple[dict[str, float], str, dict[str, Any]]:
        if not self._config.exchangerate_api_key:
            raise ApiRequestError("ExchangeRate API: missing EXCHANGERATE_API_KEY")
        base = self._config.base_fiat_currency.upper()
        url = f"{self._base_url}/{self._config.exchangerate_api_key}/latest/{base}"
        start = time.perf_counter()
        try:
            resp = requests.get(url, timeout=self._config.request_timeout)
        except requests.RequestException as exc:
            raise ApiRequestError(f"{self.source_name}: network error: {exc}") from exc
        ms = int((time.perf_counter() - start) * 1000)
        if resp.status_code != 200:
            raise ApiRequestError(f"{self.source_name}: HTTP {resp.status_code}")
        payload = resp.json()
        if payload.get("result") != "success":
            raise ApiRequestError(f"{self.source_name}: bad response")
        rates_raw = payload.get("conversion_rates") or payload.get("rates") or {}
        # API gives: 1 USD = 0.927 EUR; we store EUR_USD (1 EUR in USD) => invert
        out: dict[str, float] = {}
        for code in self._config.fiat_currencies:
            if code.upper() == base:
                continue
            val = rates_raw.get(code.upper())
            if isinstance(val, (int, float)) and float(val) != 0.0:
                out[f"{code.upper()}_{base}"] = 1.0 / float(val)
        dt_str = payload.get("time_last_update_utc")
        dt = parsedate_to_datetime(dt_str) if isinstance(dt_str, str) else datetime.now(timezone.utc)
        updated_at = _iso(dt)
        meta = {"request_ms": ms, "status_code": resp.status_code, "etag": resp.headers.get("ETag")}
        return out, updated_at, meta
