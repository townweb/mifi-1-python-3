from __future__ import annotations

import os
from dataclasses import dataclass

from valutatrade_hub.infra.settings import SettingsLoader


@dataclass(frozen=True)
class ParserConfig:
    base_fiat_currency: str
    fiat_currencies: tuple[str, ...]
    crypto_currencies: tuple[str, ...]
    crypto_id_map: dict[str, str]
    request_timeout: int
    exchangerate_api_key: str | None
    coingecko_api_key: str | None

    @classmethod
    def from_env(cls) -> "ParserConfig":
        s = SettingsLoader()
        return cls(
            base_fiat_currency=s.base_currency,
            fiat_currencies=s.fiat_currencies,
            crypto_currencies=s.crypto_currencies,
            crypto_id_map={
                "BTC": "bitcoin",
                "ETH": "ethereum",
                "SOL": "solana",
            },
            request_timeout=s.request_timeout,
            exchangerate_api_key=os.getenv("EXCHANGERATE_API_KEY"),
            coingecko_api_key=os.getenv("COINGECKO_API_KEY"),
        )
