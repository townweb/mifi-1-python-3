# ValutaTrade Hub

Консольное приложение для управления виртуальным валютным портфелем и обновления курсов через внешний парсер.

## Стек
- Python 3.11+
- Poetry для зависимостей и сборки
- Requests, PrettyTable, python-dotenv

## Структура
- `valutatrade_hub/` — пакет с ядром, CLI, парсером и инфраструктурой.
- `data/` — JSON-файлы пользователей, портфелей и курсов.
- `logs/` — логи ядра и парсера (создаются автоматически).
- `demo/demo.cast` — пример работы CLI (asciinema формат).

## Установка и запуск
```bash
make install           # установить зависимости
make project           # интерактивный режим (REPL)
make lint              # ruff check
make test              # pytest
make build             # сборка wheel/sdist
make publish           # dry-run публикации
```

## Режимы работы CLI

### Интерактивный (REPL)
Запуск: `poetry run project` (или `make project`).  
Далее вводите команды без префикса `project`, например:
- `register alice 1234` (или `register --username alice --password 1234`)
- `login alice 1234`
- `show-portfolio`
- `buy --currency BTC --amount 0.01`
- `sell --currency BTC --amount 0.01`
- `get-rate --from BTC --to USD`
- `update-rates [--source coingecko|exchangerate]`
- `show-rates [--currency BTC] [--top 3] [--base EUR]`

Демо (asciinema): https://asciinema.org/a/QczVWfmBJRpHNJeC

Служебные команды в REPL:  
- `help` — показать справку  
- `exit` / `quit` или Ctrl+D — выйти

### One-shot (для скриптов/CI)
`poetry run project register --username alice --password 1234`

Все команды доступны в обоих режимах.

## Переменные окружения
- `BASE_CURRENCY` (по умолчанию `USD`)
- `FIAT_CURRENCIES` (`USD,EUR,GBP,RUB`)
- `CRYPTO_CURRENCIES` (`BTC,ETH,SOL`)
- `RATES_TTL_SECONDS` (`300`)
- `REQUEST_TIMEOUT` (`10`)
- `INITIAL_USD_BALANCE` (`1000.0`)
- `VALUTATRADE_DATA_DIR`/`VALUTATRADE_LOG_DIR` — пути к данным и логам
- `EXCHANGERATE_API_KEY`, `COINGECKO_API_KEY` — ключи для парсера

Создайте `.env` рядом с проектом или экспортируйте переменные для работы парсера.
