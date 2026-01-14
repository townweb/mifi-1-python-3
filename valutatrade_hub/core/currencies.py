from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from valutatrade_hub.exceptions import CurrencyNotFoundError
from valutatrade_hub.infra.settings import SettingsLoader


class Currency(ABC):
    """Base currency class."""

    def __init__(self, name: str, code: str) -> None:
        if not name or not name.strip():
            raise ValueError("name must be non-empty")
        code = code.strip().upper()
        if not (2 <= len(code) <= 5) or " " in code:
            raise ValueError("code must be 2-5 uppercase chars without spaces")
        self.name = name.strip()
        self.code = code

    @abstractmethod
    def get_display_info(self) -> str:
        raise NotImplementedError


class FiatCurrency(Currency):
    def __init__(self, name: str, code: str, issuing_country: str) -> None:
        super().__init__(name=name, code=code)
        self.issuing_country = issuing_country

    def get_display_info(self) -> str:
        return f"[FIAT] {self.code} — {self.name} (Issuing: {self.issuing_country})"


class CryptoCurrency(Currency):
    def __init__(self, name: str, code: str, algorithm: str, market_cap: float) -> None:
        super().__init__(name=name, code=code)
        self.algorithm = algorithm
        self.market_cap = float(market_cap)

    def get_display_info(self) -> str:
        return f"[CRYPTO] {self.code} — {self.name} (Algo: {self.algorithm}, MCAP: {self.market_cap:.2e})"


@dataclass(frozen=True)
class _CurrencySpec:
    kind: str
    name: str
    extra1: str
    extra2: float | None = None


def _build_registry() -> dict[str, Currency]:
    settings = SettingsLoader()
    # Minimal meaningful registry. Extend freely via env lists.
    fiat = {
        "USD": _CurrencySpec("fiat", "US Dollar", "United States"),
        "EUR": _CurrencySpec("fiat", "Euro", "Eurozone"),
        "GBP": _CurrencySpec("fiat", "Pound Sterling", "United Kingdom"),
        "RUB": _CurrencySpec("fiat", "Russian Ruble", "Russia"),
    }
    crypto = {
        "BTC": _CurrencySpec("crypto", "Bitcoin", "SHA-256", 1.12e12),
        "ETH": _CurrencySpec("crypto", "Ethereum", "Ethash", 4.50e11),
        "SOL": _CurrencySpec("crypto", "Solana", "PoH", 6.00e10),
    }
    allowed = set(settings.fiat_currencies) | set(settings.crypto_currencies) | {settings.base_currency}
    reg: dict[str, Currency] = {}
    for code, spec in {**fiat, **crypto}.items():
        if code not in allowed:
            continue
        if spec.kind == "fiat":
            reg[code] = FiatCurrency(name=spec.name, code=code, issuing_country=spec.extra1)
        else:
            reg[code] = CryptoCurrency(
                name=spec.name,
                code=code,
                algorithm=spec.extra1,
                market_cap=float(spec.extra2 or 0.0),
            )
    return reg


_REGISTRY: dict[str, Currency] | None = None


def get_currency(code: str) -> Currency:
    global _REGISTRY  # noqa: PLW0603
    if _REGISTRY is None:
        _REGISTRY = _build_registry()
    code_norm = str(code).strip().upper()
    cur = _REGISTRY.get(code_norm)
    if cur is None:
        raise CurrencyNotFoundError(code_norm)
    return cur
