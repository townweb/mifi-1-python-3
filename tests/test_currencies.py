import pytest

from valutatrade_hub.core.currencies import get_currency
from valutatrade_hub.exceptions import CurrencyNotFoundError


def test_unknown_currency_raises() -> None:
    with pytest.raises(CurrencyNotFoundError):
        _ = get_currency("ABC")
