from __future__ import annotations

import argparse
from datetime import datetime
from typing import Any, Callable

from prettytable import PrettyTable

from valutatrade_hub.cli.repl import run_repl
from valutatrade_hub.core.usecases import CoreService
from valutatrade_hub.core.utils import format_money
from valutatrade_hub.exceptions import ApiRequestError, CurrencyNotFoundError, InsufficientFundsError
from valutatrade_hub.infra.rate_cache import RateCache
from valutatrade_hub.infra.settings import SettingsLoader
from valutatrade_hub.infra.storage import JsonStorage
from valutatrade_hub.logging_config import configure_logging
from valutatrade_hub.parser_service.api_clients import CoinGeckoClient, ExchangeRateApiClient
from valutatrade_hub.parser_service.config import ParserConfig
from valutatrade_hub.parser_service.storage import ParserStorage
from valutatrade_hub.parser_service.updater import RatesUpdater


def _fmt_dt(dt: datetime | None) -> str:
    if dt is None:
        return "N/A"
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="project", description="ValutaTrade Hub")
    sub = p.add_subparsers(dest="cmd", required=False)

    # Optional explicit REPL entrypoint
    sub.add_parser("shell", help="Запустить интерактивный режим (REPL)")

    r = sub.add_parser("register", help="Register new user")
    r.add_argument("username", nargs="?", help="Username (positional)")
    r.add_argument("password", nargs="?", help="Password (positional)")
    r.add_argument("--username", "-u", dest="username_opt", help="Username (flag)")
    r.add_argument("--password", "-p", dest="password_opt", help="Password (flag)")

    l = sub.add_parser("login", help="Login user")
    l.add_argument("username", nargs="?", help="Username (positional)")
    l.add_argument("password", nargs="?", help="Password (positional)")
    l.add_argument("--username", "-u", dest="username_opt", help="Username (flag)")
    l.add_argument("--password", "-p", dest="password_opt", help="Password (flag)")

    sub.add_parser("logout", help="Logout user")

    sp = sub.add_parser("show-portfolio", help="Show portfolio")
    sp.add_argument("--base", default=None)

    b = sub.add_parser("buy", help="Buy currency")
    b.add_argument("--currency", required=True)
    b.add_argument("--amount", required=True, type=float)

    s = sub.add_parser("sell", help="Sell currency")
    s.add_argument("--currency", required=True)
    s.add_argument("--amount", required=True, type=float)
    s.add_argument("--mode", choices=["strict", "compat"], default="strict")

    gr = sub.add_parser("get-rate", help="Get rate from->to")
    gr.add_argument("--from", dest="from_code", required=True)
    gr.add_argument("--to", dest="to_code", required=True)

    ur = sub.add_parser("update-rates", help="Update rates cache using Parser Service")
    ur.add_argument("--source", choices=["coingecko", "exchangerate"], default=None)

    sr = sub.add_parser("show-rates", help="Show cached rates with filters")
    sr.add_argument("--currency", default=None)
    sr.add_argument("--top", type=int, default=None)
    sr.add_argument("--base", default=None)
    return p


def _print_portfolio(view: Any) -> None:
    print(f"Портфель пользователя '{view.username}' (база: {view.base}):")
    if not view.lines:
        print("Портфель пуст.")
        return
    for line in view.lines:
        if line.value_in_base is None:
            print(f"- {line.code}: {line.balance:.4f} → N/A")
        else:
            digits = 4 if line.code in ("BTC", "ETH", "SOL") else 2
            print(f"- {line.code}: {line.balance:.{digits}f} → {format_money(line.value_in_base)} {view.base}")
    print("---------------------------------")
    print(f"ИТОГО: {format_money(view.total)} {view.base}")


def _show_rates_filtered(settings: SettingsLoader, currency: str | None, top: int | None, base: str | None) -> int:
    store = JsonStorage()
    data = store.load_json(settings.rates_path, default={"pairs": {}, "last_refresh": None})
    if not isinstance(data, dict) or not isinstance(data.get("pairs"), dict) or not data["pairs"]:
        print("Локальный кеш курсов пуст. Выполните 'update-rates', чтобы загрузить данные.")
        return 0
    pairs: dict[str, dict[str, Any]] = data["pairs"]
    last_refresh = data.get("last_refresh")
    base = (base or "USD").strip().upper()

    rows: list[tuple[str, float]] = []
    for pair, info in pairs.items():
        rate = info.get("rate")
        if not isinstance(rate, (int, float)):
            continue
        rows.append((pair, float(rate)))

    if currency:
        c = currency.strip().upper()
        rows = [r for r in rows if r[0].startswith(f"{c}_") or r[0].endswith(f"_{c}")]
        if not rows:
            print(f"Курс для '{currency}' не найден в кеше.")
            return 0

    if top is not None:
        crypto_set = set(settings.crypto_currencies)
        rows = [r for r in rows if r[0].endswith("_USD") and r[0].split("_", 1)[0] in crypto_set]
        rows.sort(key=lambda x: x[1], reverse=True)
        rows = rows[: max(0, top)]

    print(f"Rates from cache (updated at {last_refresh}):")
    tbl = PrettyTable()
    tbl.field_names = ["PAIR", f"RATE (base={base})"]
    for pair, rate in rows:
        shown = rate
        if base != "USD" and pair.endswith("_USD"):
            from_cur = pair.split("_", 1)[0]
            base_pair = f"{base}_USD"
            base_info = pairs.get(base_pair)
            if base_info and isinstance(base_info.get("rate"), (int, float)) and float(base_info["rate"]) != 0.0:
                shown = rate / float(base_info["rate"])
                pair = f"{from_cur}_{base}"
        tbl.add_row([pair, shown])
    print(tbl)

    cache = RateCache(rates_path=settings.rates_path, ttl_seconds=settings.rates_ttl_seconds)
    if not cache.is_fresh():
        print("Внимание: кеш устарел. Обновите курсы: update-rates")
    return 0


def dispatch(args: argparse.Namespace, core: CoreService, settings: SettingsLoader, storage: JsonStorage) -> None:
    if args.cmd == "register":
        username = args.username or args.username_opt
        password = args.password or args.password_opt
        if not username or not password:
            raise SystemExit("Укажите username и password (позиционно или через флаги --username/--password).")
        print(core.register(username=username, password=password))
        return
    if args.cmd == "login":
        username = args.username or args.username_opt
        password = args.password or args.password_opt
        if not username or not password:
            raise SystemExit("Укажите username и password (позиционно или через флаги --username/--password).")
        print(core.login(username=username, password=password))
        return
    if args.cmd == "logout":
        print(core.logout())
        return
    if args.cmd == "show-portfolio":
        view = core.show_portfolio(base=args.base)
        _print_portfolio(view)
        return
    if args.cmd == "buy":
        res = core.buy(currency_code=args.currency, amount=args.amount, base=settings.base_currency)
        if res.stale_rate:
            print("Внимание: курс устарел. Рекомендуется выполнить update-rates.")
        print(
            f"Покупка выполнена: {res.amount:.4f} {res.currency_code} "
            f"по курсу {res.rate:.2f} {res.base}/{res.currency_code}"
        )
        print(f"Списано: {format_money(res.cost_in_base or 0.0)} {res.base}")
        print("Изменения в портфеле:")
        print(f"- {res.currency_code}: было {res.before_balance:.4f} → стало {res.after_balance:.4f}")
        if res.base_before is not None and res.base_after is not None:
            print(f"- {res.base}: было {format_money(res.base_before)} → стало {format_money(res.base_after)}")
        return
    if args.cmd == "sell":
        res = core.sell(currency_code=args.currency, amount=args.amount, base=settings.base_currency, mode=args.mode)
        if res.stale_rate:
            print("Внимание: курс устарел. Рекомендуется выполнить update-rates.")
        print(
            f"Продажа выполнена: {res.amount:.4f} {res.currency_code} "
            f"по курсу {res.rate:.2f} {res.base}/{res.currency_code}"
        )
        print(f"Зачислено: {format_money(res.cost_in_base or 0.0)} {res.base}")
        print("Изменения в портфеле:")
        print(f"- {res.currency_code}: было {res.before_balance:.4f} → стало {res.after_balance:.4f}")
        if res.base_before is not None and res.base_after is not None:
            print(f"- {res.base}: было {format_money(res.base_before)} → стало {format_money(res.base_after)}")
        return
    if args.cmd == "get-rate":
        lookup = core.get_rate(from_code=args.from_code, to_code=args.to_code)
        if lookup.rate is None:
            print(f"Курс {args.from_code.upper()}→{args.to_code.upper()} недоступен. Обновите курсы: update-rates")
            return
        st = " (устарел)" if lookup.stale else ""
        print(
            f"Курс {args.from_code.upper()}→{args.to_code.upper()}: {lookup.rate:.8f} "
            f"(обновлено: {_fmt_dt(lookup.updated_at)}){st}"
        )
        if lookup.rate != 0:
            inv = 1.0 / lookup.rate
            print(f"Обратный курс {args.to_code.upper()}→{args.from_code.upper()}: {inv:.8f}")
        return
    if args.cmd == "update-rates":
        cfg = ParserConfig.from_env()
        ps = ParserStorage(rates_path=settings.rates_path, history_path=settings.exchange_rates_path, storage=storage)
        clients = [CoinGeckoClient(cfg), ExchangeRateApiClient(cfg)]
        updater = RatesUpdater(storage=ps, clients=clients)
        report = updater.run_update(source=args.source)
        if report.errors:
            print("Update completed with errors. Check logs/parser.log for details.")
        else:
            print(f"Update successful. Total rates updated: {report.total_rates}. Last refresh: {report.last_refresh}")
        return
    if args.cmd == "show-rates":
        return_code = _show_rates_filtered(settings, args.currency, args.top, args.base)
        if return_code != 0:
            raise SystemExit(return_code)
        return
    if args.cmd == "shell":
        # handled in main
        return
    raise SystemExit(2)


def _make_runner(core: CoreService, settings: SettingsLoader, storage: JsonStorage, parser: argparse.ArgumentParser) -> Callable[[list[str]], None]:
    def run_one(argv_tokens: list[str]) -> None:
        args = parser.parse_args(argv_tokens)
        dispatch(args, core, settings, storage)

    return run_one


def main(argv: list[str] | None = None) -> None:
    configure_logging()
    settings = SettingsLoader()
    storage = JsonStorage()
    rate_cache = RateCache(rates_path=settings.rates_path, ttl_seconds=settings.rates_ttl_seconds, storage=storage)
    core = CoreService(settings=settings, storage=storage, rate_cache=rate_cache)

    parser = build_parser()
    parsed = parser.parse_args(argv)

    runner = _make_runner(core=core, settings=settings, storage=storage, parser=parser)

    if parsed.cmd is None or parsed.cmd == "shell":
        print("ValutaTrade Hub REPL. Введите команды (help, exit/quit для выхода).")
        run_repl(parser=parser, run_one=runner)
        return

    try:
        dispatch(parsed, core, settings, storage)
    except InsufficientFundsError as exc:
        print(str(exc))
    except CurrencyNotFoundError as exc:
        print(str(exc))
        print("Подсказка: используйте поддерживаемые коды (USD/EUR/GBP/RUB/BTC/ETH/SOL).")
    except ApiRequestError as exc:
        print(str(exc))
        print("Подсказка: проверьте сеть/ключи и повторите позже.")
    except PermissionError as exc:
        print(str(exc))
    except ValueError as exc:
        print(str(exc))


if __name__ == "__main__":
    main()
