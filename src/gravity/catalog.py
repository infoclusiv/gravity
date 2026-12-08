"""Validate observations without silently inferring timezones or venues."""
import csv
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

FIELDS = ("trade_id symbol side status opened_local closed_local timezone exchange "
          "entry_price quantity_reported notional_usd_reported size_kind "
          "realized_pnl_usd unrealized_pnl_usd source source_row flags").split()


def read_catalog(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != FIELDS:
            raise ValueError("Catalog header must match the documented schema")
        rows = list(reader)
    if not rows:
        raise ValueError("Empty catalog")
    seen = set()
    for n, row in enumerate(rows, 2):
        try:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("Invalid column count")
            key = row["trade_id"]
            if not key or key in seen:
                raise ValueError("Missing or duplicate trade_id")
            seen.add(key)
            if not re.fullmatch(r"[A-Z0-9]{2,30}USDT", row["symbol"]):
                raise ValueError("Invalid USD-M candidate symbol")
            if row["side"] not in {"long", "short", "unknown"}:
                raise ValueError("Invalid side")
            if row["status"] not in {"open", "closed"}:
                raise ValueError("Invalid status")
            opened = datetime.fromisoformat(row["opened_local"])
            closed = datetime.fromisoformat(row["closed_local"]) if row["closed_local"] else None
            if opened.tzinfo or (closed and closed.tzinfo):
                raise ValueError("Local timestamps must be naive; use timezone field")
            if (row["status"] == "closed") != (closed is not None):
                raise ValueError("Status and closing date disagree")
            if closed and closed < opened:
                raise ValueError("Closing date precedes opening")
            if row["timezone"]:
                ZoneInfo(row["timezone"])
            if row["size_kind"] not in {"max", "current", "unknown"}:
                raise ValueError("Invalid size_kind")
            for field in ("entry_price", "quantity_reported", "notional_usd_reported",
                          "realized_pnl_usd", "unrealized_pnl_usd"):
                if row[field]:
                    value = Decimal(row[field])
                    if not value.is_finite():
                        raise ValueError("Non-finite numeric value")
                    if field in {"entry_price", "quantity_reported", "notional_usd_reported"} and value <= 0:
                        raise ValueError("Non-positive price or size")
            if not row["source"] or not row["source_row"]:
                raise ValueError("Missing provenance")
        except (ValueError, InvalidOperation, ZoneInfoNotFoundError) as exc:
            raise ValueError(f"Catalog line {n}: {exc}") from exc
    return rows


def summarize(rows: list[dict[str, str]]) -> dict:
    return {
        "observations": len(rows),
        "closed": sum(r["status"] == "closed" for r in rows),
        "open": sum(r["status"] == "open" for r in rows),
        "symbols": sorted({r["symbol"] for r in rows}),
        "timezone_unknown": sum(not r["timezone"] for r in rows),
        "exchange_unknown": sum(not r["exchange"] for r in rows),
        "possible_tracking_start": sum("possible_tracking_start" in r["flags"] for r in rows),
    }
