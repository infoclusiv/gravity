"""Normalize verified archives into a new, isolated DuckDB/Parquet research run."""
import csv
import io
import json
import math
import re
import zipfile
from datetime import date, datetime, timezone, timedelta
from itertools import chain
from pathlib import Path

from gravity.collector import archive_path, sha256_file, RESULT_FIELDS

KLINES = "open_time open high low close volume close_time quote_volume count taker_buy_volume taker_buy_quote_volume ignore".split()
METRICS = "create_time symbol sum_open_interest sum_open_interest_value count_toptrader_long_short_ratio sum_toptrader_long_short_ratio count_long_short_ratio sum_taker_long_short_vol_ratio".split()
FUNDING = "calc_time funding_interval_hours last_funding_rate".split()
STEPS = {"1m":60000,"5m":300000,"15m":900000,"1h":3600000,"4h":14400000,"1d":86400000}
COMMON = "symbol VARCHAR, event_ms BIGINT, available_ms BIGINT, source_url VARCHAR, source_sha256 VARCHAR, source_row BIGINT"
SCHEMAS = {
    "klines": COMMON + ", bar_interval VARCHAR, close_ms BIGINT, open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE, volume DOUBLE, quote_volume DOUBLE, trade_count BIGINT, taker_buy_volume DOUBLE, taker_buy_quote_volume DOUBLE",
    "metrics": COMMON + ", " + ", ".join(f"{c} DOUBLE" for c in METRICS[2:]),
    "fundingRate": COMMON + ", funding_interval_hours BIGINT, funding_rate DOUBLE",
}
ALIASES = {"quote_asset_volume":"quote_volume", "trades":"count", "number_of_trades":"count",
           "taker_buy_base_volume":"taker_buy_volume", "taker_buy_base_asset_volume":"taker_buy_volume",
           "taker_buy_quote_asset_volume":"taker_buy_quote_volume"}


def epoch_ms(value):
    if not re.fullmatch(r"\d{13}", value):
        raise ValueError("Expected 13-digit epoch milliseconds")
    return int(value)


def utc_ms(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp()*1000)


def numeric(value, nullable=False):
    if nullable and value.strip().lower() in {"", "nan", "null", "none"}:
        return None
    n = float(value)
    if not math.isfinite(n):
        raise ValueError("Non-finite numeric value")
    return n


def bounds(row):
    start = date.fromisoformat(row["period"] + ("-01" if row["partition"] == "monthly" else ""))
    if row["partition"] == "monthly":
        end = (start.replace(day=28)+timedelta(days=4)).replace(day=1)
    else:
        end = start + timedelta(days=1)
    return utc_ms(start.isoformat()), utc_ms(end.isoformat())


def parse_record(row, values, line, interval):
    dataset = row["dataset"]
    start, end = bounds(row)
    if dataset == "klines":
        event, close_ms = epoch_ms(values[0]), epoch_ms(values[6])
        o,h,l,c,v = map(numeric, values[1:6])
        q, n, tb, tq = numeric(values[7]), int(values[8]), numeric(values[9]), numeric(values[10])
        if min(o,h,l,c) <= 0 or h < max(o,l,c) or l > min(o,h,c):
            raise ValueError("Invalid OHLC")
        if min(v,q,n,tb,tq) < 0 or tb > v+max(1e-9,v*1e-9) or tq > q+max(1e-9,q*1e-9):
            raise ValueError("Invalid volume or trade count")
        if event % STEPS[interval] or close_ms != event + STEPS[interval]-1:
            raise ValueError("Unexpected candle boundaries")
        available = close_ms+1  # earliest theoretical completion, not observed dissemination
        tail = (interval,close_ms,o,h,l,c,v,q,n,tb,tq)
    elif dataset == "metrics":
        event = utc_ms(values[0])
        if values[1] != row["symbol"]:
            raise ValueError("Metrics symbol mismatch")
        available = None  # label convention/publication delay not verified
        tail = tuple(numeric(v, nullable=True) for v in values[2:])
        if any(v is not None and v < 0 for v in tail):
            raise ValueError("Negative metric")
    else:
        event = epoch_ms(values[0])
        hours = int(values[1])
        if hours <= 0:
            raise ValueError("Invalid funding interval")
        available = None  # actual publication time unknown; never use future settlement
        tail = (hours,numeric(values[2]))
    # Metrics may contain midnight from the adjacent partition. Preserve for QA.
    if not (start <= event < end) and not (dataset == "metrics" and event == end):
        raise ValueError("Timestamp outside archive partition")
    return (row["symbol"],event,available,row["url"],row["sha256"],line,*tail)


def records(row, path):
    dataset = row["dataset"]
    expected = {"klines":KLINES,"metrics":METRICS,"fundingRate":FUNDING}[dataset]
    interval = archive_path(row).parent.name if dataset == "klines" else None
    with zipfile.ZipFile(path) as archive:
        members = archive.namelist()
        if members != [row["csv_member"]] or members != [path.with_suffix(".csv").name]:
            raise ValueError("Unexpected archive member")
        with archive.open(members[0]) as binary, io.TextIOWrapper(binary, encoding="utf-8-sig", newline="") as text:
            reader = csv.reader(text, strict=True)
            first = next(reader, None)
            if first is None:
                raise ValueError("Empty CSV")
            header = [ALIASES.get(v.strip().lower(),v.strip().lower()) for v in first]
            if header == expected:
                stream = enumerate(reader, 2)
            elif dataset == "klines" and re.fullmatch(r"\d{13}",first[0] if first else ""):
                stream = enumerate(chain([first], reader), 1)
            else:
                raise ValueError(f"Unrecognized {dataset} CSV header: {first!r}")
            for line, values in stream:
                if not values:
                    continue
                if len(values) != len(expected):
                    raise ValueError(f"Wrong column count at record {line}")
                try:
                    yield parse_record(row, values, line, interval)
                except (ValueError, OverflowError) as exc:
                    raise ValueError(f"Record {line}: {exc}") from exc


def manifest_rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != RESULT_FIELDS:
            raise ValueError("Unexpected collector manifest")
        rows = list(reader)
    seen = {}
    for row in rows:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("Malformed manifest row")
        rel = archive_path(row)
        if row["result"] in {"downloaded","cached"}:
            if row["local_path"] != rel.as_posix() or not re.fullmatch(r"[0-9a-f]{64}",row["sha256"]):
                raise ValueError("Invalid manifest provenance")
            old = seen.get(row["url"])
            if old and old["sha256"] != row["sha256"]:
                raise ValueError("Conflicting hashes for same URL")
            seen[row["url"]] = row
    if not seen:
        raise ValueError("No verified archives in manifest")
    return list(seen.values()), sum(r["result"] not in {"downloaded","cached"} for r in rows)


def sql_literal(path):
    return "'" + str(path.resolve()).replace("'","''") + "'"


def quality(con):
    summary = {}
    for table in SCHEMAS:
        keys = "symbol, event_ms" + (", bar_interval" if table=="klines" else "")
        count, null_avail, minimum, maximum = con.execute(
            f'SELECT count(*), count(*) FILTER (WHERE available_ms IS NULL), min(event_ms), max(event_ms) FROM "{table}"'
        ).fetchone()
        duplicates = con.execute(
            f'SELECT coalesce(sum(n-1),0) FROM (SELECT count(*) n FROM "{table}" GROUP BY {keys} HAVING count(*)>1)'
        ).fetchone()[0]
        missing = None
        if table=="klines":
            missing = con.execute("""
                WITH x AS (SELECT DISTINCT symbol,bar_interval,event_ms FROM klines),
                y AS (SELECT *, lag(event_ms) OVER(PARTITION BY symbol,bar_interval ORDER BY event_ms) prev FROM x),
                z AS (SELECT *, CASE bar_interval WHEN '1m' THEN 60000 WHEN '5m' THEN 300000
                    WHEN '15m' THEN 900000 WHEN '1h' THEN 3600000 WHEN '4h' THEN 14400000
                    WHEN '1d' THEN 86400000 END step FROM y)
                SELECT coalesce(sum(greatest(0, (event_ms-prev)//step-1)),0) FROM z WHERE prev IS NOT NULL
            """).fetchone()[0]
        summary[table] = dict(rows=count, duplicate_keys_extra_rows=int(duplicates),
                              unknown_availability=null_avail, min_event_ms=minimum,
                              max_event_ms=maximum, internal_missing_candles=int(missing) if missing is not None else None)
    summary["metrics"]["null_counts"] = dict(zip(METRICS[2:],con.execute(
        "SELECT "+",".join(f"count(*) FILTER (WHERE {c} IS NULL)" for c in METRICS[2:])+" FROM metrics"
    ).fetchone()))
    return summary


def normalize(manifest: Path, root: Path, out: Path):
    import duckdb
    rows, skipped = manifest_rows(manifest)
    out.mkdir(parents=True, exist_ok=False)
    con = duckdb.connect(str(out/"gravity.duckdb"))
    results = []
    try:
        for name, schema in SCHEMAS.items():
            con.execute(f'CREATE TABLE "{name}" ({schema})')
        for row in rows:
            path = root / archive_path(row)
            result = {"url":row["url"],"dataset":row["dataset"],"sha256":row["sha256"],"status":"error","rows":0}
            con.execute("BEGIN")
            try:
                if sha256_file(path) != row["sha256"]:
                    raise ValueError("Local archive hash mismatch")
                batch = []
                count = 0
                for item in records(row,path):
                    batch.append(item)
                    count += 1
                    if len(batch)>=1000:
                        con.executemany(f'INSERT INTO "{row["dataset"]}" VALUES ('+','.join('?' for _ in item)+')',batch)
                        batch.clear()
                if batch:
                    con.executemany(f'INSERT INTO "{row["dataset"]}" VALUES ('+','.join('?' for _ in batch[0])+')',batch)
                if not count:
                    raise ValueError("No data records")
                con.execute("COMMIT")
                result.update(status="normalized",rows=count)
            except (ValueError,OSError,zipfile.BadZipFile,RuntimeError,csv.Error,duckdb.Error) as exc:
                con.execute("ROLLBACK")
                result["detail"]=str(exc)
            results.append(result)
        report = {"manifest_sha256":sha256_file(manifest),"created_at":datetime.now(timezone.utc).isoformat(),
                  "archives":len(rows),"skipped_failed_manifest_rows":skipped,
                  "normalized":sum(r["status"]=="normalized" for r in results),
                  "errors":sum(r["status"]=="error" for r in results),
                  "quality":quality(con),"files":results,
                  "research_ready":False}
        for name in SCHEMAS:
            con.execute(f'COPY "{name}" TO {sql_literal(out/(name+".parquet"))} (FORMAT PARQUET, COMPRESSION ZSTD)')
        (out/"quality.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        return report
    finally:
        con.close()
