from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from valutatrade_hub.exceptions import ApiRequestError
from valutatrade_hub.parser_service.api_clients import BaseApiClient
from valutatrade_hub.parser_service.storage import HistoryRecord, ParserStorage


def _utc_iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class UpdateReport:
    total_rates: int
    last_refresh: str
    errors: list[str]


class RatesUpdater:
    def __init__(self, storage: ParserStorage, clients: list[BaseApiClient]) -> None:
        self._storage = storage
        self._clients = clients
        self._logger = logging.getLogger("valutatrade.parser")

    def run_update(self, source: str | None = None) -> UpdateReport:
        self._logger.info("Starting rates update...")
        src_filter = source.strip().lower() if source else None
        merged_pairs: dict[str, dict[str, Any]] = {}
        history: list[HistoryRecord] = []
        errors: list[str] = []

        for client in self._clients:
            name = client.source_name
            if src_filter and src_filter not in name.lower():
                continue
            self._logger.info("Fetching from %s...", name)
            try:
                rates, updated_at, meta = client.fetch_rates()
            except ApiRequestError as exc:
                msg = f"Failed to fetch from {name}: {exc}"
                self._logger.error(msg)
                errors.append(msg)
                continue
            self._logger.info("OK (%s rates)", len(rates))
            for pair, rate in rates.items():
                cur = merged_pairs.get(pair)
                # Update wins if updated_at is newer
                if cur is None or str(cur.get("updated_at", "")) < updated_at:
                    merged_pairs[pair] = {"rate": float(rate), "updated_at": updated_at, "source": name}
                from_cur, to_cur = pair.split("_", 1)
                history.append(
                    HistoryRecord(
                        pair=pair,
                        from_currency=from_cur,
                        to_currency=to_cur,
                        rate=float(rate),
                        timestamp=updated_at,
                        source=name,
                        meta=dict(meta),
                    )
                )

        last_refresh = _utc_iso_now()
        if merged_pairs:
            self._logger.info("Writing %s rates to rates.json...", len(merged_pairs))
            self._storage.write_snapshot(pairs=merged_pairs, last_refresh=last_refresh)
            self._storage.append_history(history)

        if errors and merged_pairs:
            self._logger.info("Update completed with errors.")
        elif errors and not merged_pairs:
            raise ApiRequestError("All sources failed. Check logs/parser.log")
        else:
            self._logger.info("Update successful.")

        return UpdateReport(total_rates=len(merged_pairs), last_refresh=last_refresh, errors=errors)
