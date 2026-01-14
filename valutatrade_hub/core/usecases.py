from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from valutatrade_hub.core.currencies import get_currency
from valutatrade_hub.core.models import Portfolio, User
from valutatrade_hub.core.utils import normalize_currency_code, validate_amount
from valutatrade_hub.decorators import log_action
from valutatrade_hub.exceptions import ApiRequestError, CurrencyNotFoundError
from valutatrade_hub.infra.rate_cache import RateCache, RateLookup
from valutatrade_hub.infra.settings import SettingsLoader
from valutatrade_hub.infra.storage import JsonStorage


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class Session:
    user_id: int
    username: str
    logged_in_at: str


@dataclass(frozen=True)
class WalletLine:
    code: str
    balance: float
    value_in_base: float | None


@dataclass(frozen=True)
class PortfolioView:
    username: str
    base: str
    lines: list[WalletLine]
    total: float


@dataclass(frozen=True)
class TradeResult:
    currency_code: str
    amount: float
    base: str
    rate: float | None
    cost_in_base: float | None
    before_balance: float
    after_balance: float
    base_before: float | None
    base_after: float | None
    stale_rate: bool


class CoreService:
    """Core business logic. CLI must only orchestrate calls here."""

    def __init__(self, settings: SettingsLoader, storage: JsonStorage, rate_cache: RateCache) -> None:
        self._settings = settings
        self._storage = storage
        self._rate_cache = rate_cache
        self._users_path = settings.users_path
        self._portfolios_path = settings.portfolios_path
        self._session_path = settings.session_path
        self._storage.ensure_json(self._users_path, default=[])
        self._storage.ensure_json(self._portfolios_path, default=[])
        self._storage.ensure_json(self._session_path, default={})

    def _load_users(self) -> list[dict[str, Any]]:
        return list(self._storage.load_json(self._users_path, default=[]))

    def _save_users(self, users: list[dict[str, Any]]) -> None:
        self._storage.save_json(self._users_path, users)

    def _load_portfolios(self) -> list[dict[str, Any]]:
        return list(self._storage.load_json(self._portfolios_path, default=[]))

    def _save_portfolios(self, portfolios: list[dict[str, Any]]) -> None:
        self._storage.save_json(self._portfolios_path, portfolios)

    def _write_session(self, session: Session) -> None:
        self._storage.save_json(self._session_path, session.__dict__)

    def _read_session(self) -> Session | None:
        data = self._storage.load_json(self._session_path, default={})
        if not isinstance(data, dict) or not data.get("user_id") or not data.get("username"):
            return None
        return Session(user_id=int(data["user_id"]), username=str(data["username"]), logged_in_at=str(data["logged_in_at"]))

    def _require_session(self) -> Session:
        session = self._read_session()
        if session is None:
            raise PermissionError("Сначала выполните login")
        return session

    def _get_user_by_username(self, username: str) -> User | None:
        for row in self._load_users():
            if str(row.get("username")) == username:
                return User.from_dict(row)
        return None

    def _get_user_by_id(self, user_id: int) -> User | None:
        for row in self._load_users():
            if int(row.get("user_id", -1)) == int(user_id):
                return User.from_dict(row)
        return None

    def _get_portfolio_by_user_id(self, user_id: int) -> Portfolio:
        portfolios = self._load_portfolios()
        for row in portfolios:
            if int(row.get("user_id", -1)) == int(user_id):
                return Portfolio.from_dict(row)
        # Create if missing
        return Portfolio(user_id=user_id, wallets={})

    def _upsert_portfolio(self, portfolio: Portfolio) -> None:
        portfolios = self._load_portfolios()
        updated = False
        for i, row in enumerate(portfolios):
            if int(row.get("user_id", -1)) == int(portfolio.user_id):
                portfolios[i] = portfolio.to_dict()
                updated = True
                break
        if not updated:
            portfolios.append(portfolio.to_dict())
        self._save_portfolios(portfolios)

    @log_action("REGISTER")
    def register(self, username: str, password: str) -> str:
        username = username.strip()
        if self._get_user_by_username(username) is not None:
            return f"Имя пользователя '{username}' уже занято"
        users = self._load_users()
        next_id = (max((int(u["user_id"]) for u in users), default=0) + 1) if users else 1
        user = User.create_new(user_id=next_id, username=username, password=password)
        users.append(user.to_dict())
        self._save_users(users)
        # Create empty portfolio with initial base wallet
        portfolio = Portfolio(user_id=user.user_id, wallets={})
        base = self._settings.base_currency
        portfolio.add_currency(base).deposit(self._settings.initial_usd_balance if base == "USD" else 0.0)
        self._upsert_portfolio(portfolio)
        return (
            f"Пользователь '{username}' зарегистрирован (id={user.user_id}). "
            f"Войдите: login --username {username} --password {password}"
        )

    @log_action("LOGIN")
    def login(self, username: str, password: str) -> str:
        username = username.strip()
        user = self._get_user_by_username(username)
        if user is None:
            return f"Пользователь '{username}' не найден"
        if not user.verify_password(password):
            return "Неверный пароль"
        self._write_session(Session(user_id=user.user_id, username=user.username, logged_in_at=_utc_now_iso()))
        return f"Вы вошли как '{user.username}'"

    def logout(self) -> str:
        self._storage.save_json(self._session_path, {})
        return "Вы вышли из системы"

    def show_portfolio(self, base: str | None = None) -> PortfolioView:
        session = self._require_session()
        base_code = normalize_currency_code(base or self._settings.base_currency)
        get_currency(base_code)
        portfolio = self._get_portfolio_by_user_id(session.user_id)
        if portfolio.get_wallet(base_code) is None:
            portfolio.add_currency(base_code)
        self._upsert_portfolio(portfolio)

        lines: list[WalletLine] = []
        total = 0.0
        for code, wallet in sorted(portfolio.wallets.items(), key=lambda kv: kv[0]):
            if code == base_code:
                value = wallet.balance
            else:
                lookup = self._safe_rate_lookup(code, base_code)
                value = None if lookup.rate is None else wallet.balance * lookup.rate
            lines.append(WalletLine(code=code, balance=wallet.balance, value_in_base=value))
            if value is not None:
                total += value

        return PortfolioView(username=session.username, base=base_code, lines=lines, total=total)

    def _safe_rate_lookup(self, from_code: str, to_code: str) -> RateLookup:
        try:
            return self._rate_cache.get_rate(from_code, to_code)
        except CurrencyNotFoundError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ApiRequestError(str(exc)) from exc

    @log_action("BUY")
    def buy(self, currency_code: str, amount: float, base: str | None = None) -> TradeResult:
        session = self._require_session()
        amount_f = float(amount)
        validate_amount(amount_f)
        cur_code = normalize_currency_code(currency_code)
        base_code = normalize_currency_code(base or self._settings.base_currency)
        get_currency(cur_code)
        get_currency(base_code)

        portfolio = self._get_portfolio_by_user_id(session.user_id)
        base_wallet = portfolio.add_currency(base_code)
        target_wallet = portfolio.add_currency(cur_code)
        before = target_wallet.balance
        base_before = base_wallet.balance

        lookup = self._rate_cache.get_rate(cur_code, base_code)
        stale = lookup.stale
        if lookup.rate is None:
            raise ApiRequestError(f"Не удалось получить курс для {cur_code}→{base_code}")
        cost = amount_f * lookup.rate
        base_wallet.withdraw(cost)
        target_wallet.deposit(amount_f)
        self._upsert_portfolio(portfolio)

        return TradeResult(
            currency_code=cur_code,
            amount=amount_f,
            base=base_code,
            rate=lookup.rate,
            cost_in_base=cost,
            before_balance=before,
            after_balance=target_wallet.balance,
            base_before=base_before,
            base_after=base_wallet.balance,
            stale_rate=stale,
        )

    @log_action("SELL")
    def sell(self, currency_code: str, amount: float, base: str | None = None, mode: str = "strict") -> TradeResult:
        session = self._require_session()
        amount_f = float(amount)
        validate_amount(amount_f)
        cur_code = normalize_currency_code(currency_code)
        base_code = normalize_currency_code(base or self._settings.base_currency)
        mode = (mode or "strict").strip().lower()
        get_currency(cur_code)
        get_currency(base_code)

        portfolio = self._get_portfolio_by_user_id(session.user_id)
        base_wallet = portfolio.add_currency(base_code)
        target_wallet = portfolio.add_currency(cur_code)
        before = target_wallet.balance
        base_before = base_wallet.balance

        lookup = self._rate_cache.get_rate(cur_code, base_code)
        stale = lookup.stale
        if lookup.rate is None:
            raise ApiRequestError(f"Не удалось получить курс для {cur_code}→{base_code}")

        if mode == "compat":
            # amount is interpreted as revenue in base currency
            units = amount_f / lookup.rate
            revenue = amount_f
            target_wallet.withdraw(units)
        else:
            units = amount_f
            revenue = units * lookup.rate
            target_wallet.withdraw(units)

        base_wallet.deposit(revenue)
        self._upsert_portfolio(portfolio)

        return TradeResult(
            currency_code=cur_code,
            amount=units,
            base=base_code,
            rate=lookup.rate,
            cost_in_base=revenue,
            before_balance=before,
            after_balance=target_wallet.balance,
            base_before=base_before,
            base_after=base_wallet.balance,
            stale_rate=stale,
        )

    def get_rate(self, from_code: str, to_code: str) -> RateLookup:
        from_code = normalize_currency_code(from_code)
        to_code = normalize_currency_code(to_code)
        get_currency(from_code)
        get_currency(to_code)
        return self._rate_cache.get_rate(from_code, to_code)
