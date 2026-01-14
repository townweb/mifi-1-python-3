from __future__ import annotations

import shlex
import sys
from typing import Callable


def run_repl(parser, run_one: Callable[[list[str]], None]) -> None:
    """Interactive shell: parses each line as argv tokens and dispatches, keeping process alive."""
    while True:
        try:
            line = input("> ")
        except EOFError:
            print()
            return

        line = line.strip()
        if not line:
            continue

        if line.lower() in {"exit", "quit"}:
            return

        if line.lower() == "help":
            parser.print_help()
            continue

        try:
            argv = shlex.split(line)
        except ValueError as exc:
            print(f"Ошибка парсинга: {exc}")
            continue

        try:
            run_one(argv)
        except SystemExit as exc:
            # argparse raises SystemExit on errors; keep REPL alive
            if exc.code not in (0, None):
                print(f"(argparse) exit code: {exc.code}")
            continue
        except Exception:  # noqa: BLE001
            # Let higher-level handlers print errors; if none, echo and continue.
            print("Необработанная ошибка. См. логи для деталей.")
            continue
