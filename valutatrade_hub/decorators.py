from __future__ import annotations

import functools
import logging
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def log_action(action: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Log actions like BUY/SELL/REGISTER/LOGIN. Keeps exception behavior."""

    logger = logging.getLogger("valutatrade.actions")

    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            ctx: dict[str, Any] = {
                "timestamp": _iso_now(),
                "action": action,
            }

            # Best-effort context
            for key in ("username", "user_id", "currency_code", "amount", "rate", "base", "mode"):
                if key in kwargs:
                    ctx[key] = kwargs[key]

            try:
                result = func(*args, **kwargs)
                ctx["result"] = "OK"
                logger.info(_format_log(ctx))
                return result
            except Exception as exc:  # noqa: BLE001
                ctx["result"] = "ERROR"
                ctx["error_type"] = type(exc).__name__
                ctx["error_message"] = str(exc)
                logger.info(_format_log(ctx))
                raise

        return wrapper

    return decorator


def _format_log(ctx: dict[str, Any]) -> str:
    parts: list[str] = [f"{ctx.get('timestamp')} {ctx.get('action')} result={ctx.get('result')}"]
    if "username" in ctx:
        parts.append(f"user='{ctx['username']}'")
    if "user_id" in ctx:
        parts.append(f"user_id={ctx['user_id']}")
    if "currency_code" in ctx:
        parts.append(f"currency='{ctx['currency_code']}'")
    if "amount" in ctx:
        parts.append(f"amount={ctx['amount']}")
    if "rate" in ctx:
        parts.append(f"rate={ctx['rate']}")
    if "base" in ctx:
        parts.append(f"base='{ctx['base']}'")
    if "mode" in ctx:
        parts.append(f"mode='{ctx['mode']}'")
    if ctx.get("result") == "ERROR":
        parts.append(f"error_type={ctx.get('error_type')}")
        parts.append(f"error_message={ctx.get('error_message')}")
    return " ".join(parts)
