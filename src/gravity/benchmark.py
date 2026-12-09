"""Matched-calendar BTC reference and strictly aligned exploratory comparisons."""
import csv
import re
from datetime import datetime, timezone
from pathlib import Path

from gravity.coverage import Archive, BASE, write_audit
from gravity.collector import FIELDS, archive_path
from gravity.features import WINDOWS, HOUR, iso, snapshot
from gravity.catalog import read_catalog


def benchmark_plan(audit, symbol="BTCUSDT"):
    """Mirror planned candle partitions, including unavailable source objects."""
    if not re.fullmatch(r"[A-Z0-9]{2,30}USDT", symbol):
        raise ValueError("Invalid benchmark symbol")
    jobs = set()
    with Path(audit).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != FIELDS:
            raise ValueError("Unexpected audit header")
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("Malformed audit row")
            path = archive_path(row)
            if row["dataset"] != "klines":
                continue
            interval = path.parent.name
            if interval != "1h" or row["partition"] != "daily":
                continue
            period = row["period"]
            url = f"{BASE}/daily/klines/{symbol}/{interval}/{symbol}-{interval}-{period}.zip"
            jobs.add(Archive(symbol, "klines", "daily", period, url))
    if not jobs:
        raise ValueError("No hourly partitions in input audit")
    return sorted(jobs)


def audit_benchmark(audit, output, symbol="BTCUSDT", online=False):
    if output.exists() or output.resolve() == audit.resolve():
        raise ValueError("Output must be a new file")
    jobs = benchmark_plan(audit, symbol)
    return {"planned_total":len(jobs),"statuses":write_audit(jobs,output,online)}


def compare(database, benchmark_db, symbol, benchmark_symbol, as_of):
    import duckdb
    if not benchmark_db.is_file():
        raise ValueError("Benchmark feature database not found")
    target = snapshot(database,symbol,as_of)
    # Exact match, not independent nearest timestamps: avoid different horizons.
    with duckdb.connect(str(benchmark_db),read_only=True) as con:
        cursor = con.execute("SELECT * FROM features WHERE symbol=? AND as_of_ms=?",
                             [benchmark_symbol,target["as_of_ms"]])
        rows = cursor.fetchall()
        if len(rows) != 1:
            raise ValueError("Expected exactly one benchmark row at matched candle close")
        ref = dict(zip([c[0] for c in cursor.description],rows[0]))
    windows = {}
    for h in WINDOWS:
        field = f"return_{h}h"
        a,b = target[field],ref[field]
        windows[f"{h}h"] = {
            "asset_return":a,"benchmark_return":b,
            "difference_pp":(a-b)*100 if a is not None and b is not None else None,
            "relative_return":(1+a)/(1+b)-1 if a is not None and b is not None and b>-1 else None,
        }
    return {"symbol":symbol,"benchmark_symbol":benchmark_symbol,
            "requested_as_of_utc":target["requested_as_of_utc"],
            "matched_close_utc":target["feature_as_of_utc"],
            "age_ms":target["age_ms"],"stale":target["stale"],
            "windows":windows,"research_ready":False,
            "note":"Matched theoretical candle completion; not a verified decision time or beta-adjusted alpha"}


def timezone_scenarios(catalog, database, symbol, offsets):
    """Explicit fixed-offset sensitivity only; never fit or infer timezone."""
    trades = [r for r in read_catalog(catalog) if r["symbol"] == symbol]
    if not trades:
        raise ValueError("No matching catalog observations")
    if not offsets or any(not re.fullmatch(r"[+-](?:0[0-9]|1[0-4]):[0-5][0-9]",x) for x in offsets):
        raise ValueError("Supply explicit fixed offsets, e.g. +00:00 or -05:00")
    if any(x[1:3]=="14" and x[4:]!="00" for x in offsets):
        raise ValueError("Offsets cannot exceed 14 hours")
    result=[]
    for trade in trades:
        scenarios=[]
        for offset in dict.fromkeys(offsets):
            local = trade["opened_local"]+offset
            record={"assumed_offset":offset,
                    "scenario_utc":datetime.fromisoformat(local).astimezone(timezone.utc).isoformat()}
            try:
                s=snapshot(database,symbol,local)
                price=float(trade["entry_price"]) if trade["entry_price"] else None
                record.update(last_close=s["close"],matched_close_utc=s["feature_as_of_utc"],
                              reported_price=price,
                              reported_price_vs_close=(price/s["close"]-1) if price is not None else None,
                              return_24h=s["return_24h"],return_168h=s["return_168h"],
                              return_720h=s["return_720h"],rsi_simple_14h=s["rsi_simple_14h"],
                              stale=s["stale"])
            except ValueError as exc:
                record["error"]=str(exc)
            scenarios.append(record)
        result.append({"trade_id":trade["trade_id"],"opened_local":trade["opened_local"],
                       "catalog_timezone":trade["timezone"] or None,"scenarios":scenarios})
    return {"symbol":symbol,"trades":result,"research_ready":False,
            "note":"Sensitivity only; price may be aggregate average, not a fill. Never choose timezone by closest price."}
