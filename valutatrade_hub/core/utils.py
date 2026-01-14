from __future__ import annotations

import re

from valutatrade_hub.exceptions import CurrencyNotFoundError

_CURRENCY_RE = re.compile(r"^[A-Z0-9]{2,5}$")


def validate_amount(amount: float) -> None:
    if not isinstance(amount, (int, float)) or amount <= 0:
        raise ValueError("'amount' должен быть положительным числом")


def normalize_currency_code(code: str) -> str:
    if not isinstance(code, str):
        raise CurrencyNotFoundError(str(code))
    code = code.strip().upper()
    if not code or " " in code or not _CURRENCY_RE.match(code):
        raise CurrencyNotFoundError(code)
    return code


def format_money(value: float, digits: int = 2) -> str:
    return f"{value:,.{digits}f}"
