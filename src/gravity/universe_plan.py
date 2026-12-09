"""Offline, deduplicated daily-candle plan using monthly archives when possible."""
import csv
from datetime import datetime, timezone, timedelta
from urllib.parse import quote
from gravity.catalog import read_catalog
from gravity.coverage import Archive, BASE, write_audit
from gravity.profiler import scenario_ms
from gravity.symbols import valid_usdt_symbol


def needed_days(trades,offsets,as_of,lookback=30):
    if not offsets or lookback<30:
        raise ValueError("Explicit offsets and at least 30 days required")
    days=set()
    for trade in trades:
        for offset in offsets:
            cutoff=datetime.fromtimestamp(scenario_ms(trade["opened_local"],offset)/1000,timezone.utc)
            # Strictly earlier completion: at midnight the preceding daily bar is not yet admissible.
            last=(cutoff-timedelta(microseconds=1)).date()-timedelta(days=1)
            for i in range(lookback+1):
                day=last-timedelta(days=i)
                if day<as_of:
                    days.add(day)
    return days


def daily_jobs(symbols,days,as_of):
    partitions={("monthly",d.strftime("%Y-%m")) if d.replace(day=1)<as_of.replace(day=1)
                else ("daily",d.isoformat()) for d in days if d<as_of}
    jobs=set()
    for symbol in symbols:
        if not valid_usdt_symbol(symbol):
            raise ValueError("Unsupported candidate symbol")
        for partition,period in partitions:
            rel=f"{partition}/klines/{symbol}/1d/{symbol}-1d-{period}.zip"
            jobs.add(Archive(symbol,"klines",partition,period,f"{BASE}/{quote(rel,safe='/')}"))
    return sorted(jobs)


def universe_plan(catalog,candidates,output,as_of,offsets,symbols=None):
    trades=read_catalog(catalog)
    with candidates.open(encoding="utf-8-sig",newline="") as handle:
        reader=csv.DictReader(handle)
        if not reader.fieldnames or "symbol" not in reader.fieldnames:
            raise ValueError("Expected inventory candidates CSV")
        all_symbols={r["symbol"] for r in reader}
    selected=set(symbols) if symbols else all_symbols
    if not selected or not selected<=all_symbols:
        raise ValueError("Selected symbols must exist in inventory")
    if output.exists() or output.resolve() in {catalog.resolve(),candidates.resolve()}:
        raise ValueError("Output must be a new file")
    days=needed_days(trades,offsets,as_of)
    jobs=daily_jobs(selected,days,as_of)
    if not jobs:
        raise ValueError("No planned archives")
    statuses=write_audit(jobs,output)
    monthly=sum(j.partition=="monthly" for j in jobs)
    return {"symbols":len(selected),"candidate_inventory_symbols":len(all_symbols),
            "required_utc_days":len(days),"monthly_archives":monthly,
            "daily_archives":len(jobs)-monthly,"planned_total":len(jobs),
            "statuses":statuses,"pilot_subset":bool(symbols),"research_ready":False}
