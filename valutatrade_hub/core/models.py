from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from valutatrade_hub.exceptions import InsufficientFundsError


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_password(password: str, salt: str) -> str:
    payload = (password + salt).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True)
class UserInfo:
    user_id: int
    username: str
    registration_date: str


class User:
    """System user with salted SHA-256 password hash. All fields are private."""

    def __init__(
        self,
        user_id: int,
        username: str,
        hashed_password: str,
        salt: str,
        registration_date: datetime,
    ) -> None:
        if not username or not username.strip():
            raise ValueError("Имя не может быть пустым")
        self._user_id = int(user_id)
        self._username = username.strip()
        self._hashed_password = hashed_password
        self._salt = salt
        self._registration_date = registration_date

    @property
    def user_id(self) -> int:
        return self._user_id

    @property
    def username(self) -> str:
        return self._username

    def get_user_info(self) -> UserInfo:
        return UserInfo(
            user_id=self._user_id,
            username=self._username,
            registration_date=self._registration_date.replace(microsecond=0).isoformat(),
        )

    def verify_password(self, password: str) -> bool:
        return _hash_password(password, self._salt) == self._hashed_password

    def change_password(self, new_password: str) -> None:
        if not isinstance(new_password, str) or len(new_password) < 4:
            raise ValueError("Пароль должен быть не короче 4 символов")
        self._salt = secrets.token_hex(8)
        self._hashed_password = _hash_password(new_password, self._salt)

    @classmethod
    def create_new(cls, user_id: int, username: str, password: str) -> "User":
        if not isinstance(password, str) or len(password) < 4:
            raise ValueError("Пароль должен быть не короче 4 символов")
        salt = secrets.token_hex(8)
        hashed = _hash_password(password, salt)
        return cls(
            user_id=user_id,
            username=username,
            hashed_password=hashed,
            salt=salt,
            registration_date=_utc_now(),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self._user_id,
            "username": self._username,
            "hashed_password": self._hashed_password,
            "salt": self._salt,
            "registration_date": self._registration_date.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "User":
        return cls(
            user_id=int(data["user_id"]),
            username=str(data["username"]),
            hashed_password=str(data["hashed_password"]),
            salt=str(data["salt"]),
            registration_date=datetime.fromisoformat(str(data["registration_date"])),
        )


class Wallet:
    """Wallet for a single currency."""

    def __init__(self, currency_code: str, balance: float = 0.0) -> None:
        self._currency_code = currency_code
        self._balance = 0.0
        self.balance = balance

    @property
    def currency_code(self) -> str:
        return self._currency_code

    @property
    def balance(self) -> float:
        return self._balance

    @balance.setter
    def balance(self, value: float) -> None:
        if not isinstance(value, (int, float)):
            raise ValueError("Баланс должен быть числом")
        if value < 0:
            raise ValueError("Баланс не может быть отрицательным")
        self._balance = float(value)

    def deposit(self, amount: float) -> None:
        if not isinstance(amount, (int, float)) or amount <= 0:
            raise ValueError("'amount' должен быть положительным числом")
        self._balance += float(amount)

    def withdraw(self, amount: float) -> None:
        if not isinstance(amount, (int, float)) or amount <= 0:
            raise ValueError("'amount' должен быть положительным числом")
        amount_f = float(amount)
        if self._balance < amount_f:
            raise InsufficientFundsError(self._balance, amount_f, self._currency_code)
        self._balance -= amount_f

    def get_balance_info(self) -> str:
        return f"{self._currency_code}: {self._balance:.4f}"


class Portfolio:
    """Portfolio: a set of wallets for a user. Wallet keys are unique currency codes."""

    def __init__(self, user_id: int, wallets: dict[str, Wallet] | None = None) -> None:
        self._user_id = int(user_id)
        self._wallets: dict[str, Wallet] = wallets or {}

    @property
    def user_id(self) -> int:
        return self._user_id

    @property
    def wallets(self) -> dict[str, Wallet]:
        return dict(self._wallets)

    def add_currency(self, currency_code: str) -> Wallet:
        if currency_code in self._wallets:
            return self._wallets[currency_code]
        wallet = Wallet(currency_code=currency_code, balance=0.0)
        self._wallets[currency_code] = wallet
        return wallet

    def get_wallet(self, currency_code: str) -> Wallet | None:
        return self._wallets.get(currency_code)

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self._user_id,
            "wallets": {code: {"balance": w.balance} for code, w in self._wallets.items()},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Portfolio":
        wallets_raw: dict[str, Any] = dict(data.get("wallets") or {})
        wallets: dict[str, Wallet] = {}
        for code, info in wallets_raw.items():
            wallets[str(code)] = Wallet(currency_code=str(code), balance=float(info.get("balance", 0.0)))
        return cls(user_id=int(data["user_id"]), wallets=wallets)
