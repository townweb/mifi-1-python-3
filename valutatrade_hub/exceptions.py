from __future__ import annotations


class ValutaTradeError(Exception):
    """Base domain exception."""


class InsufficientFundsError(ValutaTradeError):
    """Raised when a wallet does not have enough funds."""

    def __init__(self, available: float, required: float, code: str) -> None:
        msg = (
            f"Недостаточно средств: доступно {available:.4f} {code}, "
            f"требуется {required:.4f} {code}"
        )
        super().__init__(msg)
        self.available = available
        self.required = required
        self.code = code


class CurrencyNotFoundError(ValutaTradeError):
    """Raised when currency code is unknown / unsupported."""

    def __init__(self, code: str) -> None:
        super().__init__(f"Неизвестная валюта '{code}'")
        self.code = code


class ApiRequestError(ValutaTradeError):
    """Raised when external API call fails or rates cannot be obtained."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"Ошибка при обращении к внешнему API: {reason}")
        self.reason = reason
