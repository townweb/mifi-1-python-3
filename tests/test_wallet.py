import pytest

from valutatrade_hub.core.models import Wallet
from valutatrade_hub.exceptions import InsufficientFundsError


def test_withdraw_insufficient() -> None:
    w = Wallet(currency_code="BTC", balance=0.01)
    with pytest.raises(InsufficientFundsError):
        w.withdraw(0.02)
