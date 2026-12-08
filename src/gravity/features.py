"""Exploratory causal features from completed hourly candles only."""
import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter

from gravity.collector import sha256_file

HOUR = 3600000
WINDOWS = (1, 4, 24, 168, 720)
FIELDS = ["symbol", "as_of_ms", "close", "quote_volume", "taker_buy_quote_share"]
for h in WINDOWS:
    FIELDS += [f"return_{h}h", f"realized_vol_{h}h", f"high_{h}h",
               f"low_{h}h", f"quote_volume_{h}h", f"taker_buy_share_{h}h"]
FIELDS += ["volume_z_24h", "rsi_simple_14h", "drawdown_from_high_168h"]


def iso(ms):
    return datetime.fromtimestamp(ms/1000, timezone.utc).isoformat()


def feature_rows(symbol, bars):
    """Bars: event_ms, available_ms, close, high, low, quote_volume, taker_buy_quote_volume.

    Windows require exact contiguous completed hourly bars. Return and realized
    volatility additionally require the preceding close. No forward fill.
    """
    previous = None
    segment = []
    for bar in bars:
        t, available, close, high, low, volume, buy = bar
        if available != t + HOUR:
            raise ValueError("Unexpected theoretical candle availability")
        if previous is not None and t <= previous:
            raise ValueError("Duplicate or unordered candle")
        if previous is not None and t != previous + HOUR:
            segment.clear()
        previous = t
        segment.append(bar)
        if len(segment) > 721:
            segment.pop(0)
        row = [symbol, available, close, volume, buy/volume if volume else None]
        for h in WINDOWS:
            ret = rv = hi = lo = vol = share = None
            if len(segment) >= h:
                w = segment[-h:]
                hi = max(b[3] for b in w)
                lo = min(b[4] for b in w)
                vol = sum(b[5] for b in w)
                share = sum(b[6] for b in w)/vol if vol else None
            if len(segment) >= h+1:
                w = segment[-h-1:]
                ret = close/w[0][2]-1
                logs = [math.log(b[2]/a[2]) for a,b in zip(w,w[1:])]
                rv = math.sqrt(sum(x*x for x in logs))  # nonannualized
            row.extend([ret,rv,hi,lo,vol,share])
        z = rsi = drawdown = None
        if len(segment) >= 25:
            prior = [b[5] for b in segment[-25:-1]]
            sd = statistics.pstdev(prior)
            if sd:
                z = (volume-statistics.mean(prior))/sd
        if len(segment) >= 15:
            w = segment[-15:]
            changes = [b[2]-a[2] for a,b in zip(w,w[1:])]
            gains = sum(max(x,0) for x in changes)
            losses = sum(max(-x,0) for x in changes)
            rsi = 100*gains/(gains+losses) if gains+losses else 50
        if len(segment) >= 168:
            drawdown = close/max(b[3] for b in segment[-168:])-1
        row.extend([z,rsi,drawdown])
        yield tuple(row)


def cadence(con, table, expected=None):
    """Describe observed timestamp spacing; never infer publication availability."""
    if table not in {"metrics","fundingRate"}:
        raise ValueError("Unknown cadence table")
    groups = {}
    for symbol, ts in con.execute(f'SELECT symbol,event_ms FROM "{table}" ORDER BY symbol,event_ms').fetchall():
        groups.setdefault(symbol, []).append(ts)
    output = {}
    for symbol, times in groups.items():
        deltas = [b-a for a,b in zip(times,times[1:])]
        counts = Counter(deltas)
        info = {"rows":len(times),"first_utc":iso(times[0]),"last_utc":iso(times[-1]),
                "most_common_spacing_ms":counts.most_common(10),"duplicates":counts[0]}
        if expected:
            info.update(expected_spacing_ms=expected,
                        nonstandard_positive_steps=sum(d>0 and d!=expected for d in deltas),
                        off_grid_timestamps=sum(t%expected!=0 for t in times),
                        internal_missing_grid_steps=sum(d//expected-1 for d in deltas if d>expected and d%expected==0))
        output[symbol]=info
    return output


def build_features(database: Path, output: Path):
    import duckdb
    if not database.is_file():
        raise ValueError("Source database not found")
    output.mkdir(parents=True, exist_ok=False)
    source_hash = sha256_file(database)
    src = duckdb.connect(str(database),read_only=True)
    dest = duckdb.connect(str(output/"features.duckdb"))
    try:
        columns = ["symbol VARCHAR","as_of_ms BIGINT"]+[f'"{c}" DOUBLE' for c in FIELDS[2:]]
        dest.execute("CREATE TABLE features ("+",".join(columns)+")")
        symbols = src.execute("SELECT DISTINCT symbol FROM klines WHERE bar_interval='1h' ORDER BY symbol").fetchall()
        if not symbols:
            raise ValueError("No hourly candles")
        by_symbol = {}
        for (symbol,) in symbols:
            bars = src.execute("""SELECT event_ms,available_ms,close,high,low,quote_volume,taker_buy_quote_volume
                FROM klines WHERE bar_interval='1h' AND symbol=? ORDER BY event_ms""",[symbol]).fetchall()
            rows = list(feature_rows(symbol,bars))
            dest.executemany("INSERT INTO features VALUES ("+",".join("?" for _ in FIELDS)+")",rows)
            by_symbol[symbol] = {"rows":len(rows),"first_as_of_utc":iso(rows[0][1]),"last_as_of_utc":iso(rows[-1][1]),
                                  "non_null_return_30d":sum(r[FIELDS.index("return_720h")] is not None for r in rows)}
        target = str((output/"features.parquet").resolve()).replace("'","''")
        dest.execute(f"COPY features TO '{target}' (FORMAT PARQUET, COMPRESSION ZSTD)")
        report = {"database_sha256":source_hash,"feature_rows":sum(v["rows"] for v in by_symbol.values()),
                  "feature_columns":len(FIELDS)-2,"symbols":by_symbol,
                  "metrics_cadence":cadence(src,"metrics",300000),
                  "funding_cadence":cadence(src,"fundingRate"),
                  "availability_policy":"theoretical candle completion; actual dissemination unknown",
                  "excluded_from_features":["metrics","fundingRate","BTC relative strength","tokenomics","news"],
                  "research_ready":False}
        (output/"features-quality.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        return report
    finally:
        dest.close()
        src.close()


def snapshot(database: Path, symbol: str, as_of: str):
    import duckdb
    if not database.is_file():
        raise ValueError("Feature database not found")
    moment = datetime.fromisoformat(as_of)
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("Explicit UTC offset required; no trader timezone assumption")
    ms = int(moment.timestamp()*1000)
    with duckdb.connect(str(database),read_only=True) as con:
        cursor = con.execute("SELECT * FROM features WHERE symbol=? AND as_of_ms < ? ORDER BY as_of_ms DESC LIMIT 1",[symbol,ms])
        row = cursor.fetchone()
        if not row:
            raise ValueError("No strictly prior completed candle")
        result = dict(zip([c[0] for c in cursor.description],row))
    result["requested_as_of_utc"]=moment.astimezone(timezone.utc).isoformat()
    result["feature_as_of_utc"]=iso(result["as_of_ms"])
    result["age_ms"]=ms-result["as_of_ms"]
    result["stale"]=result["age_ms"]>HOUR
    result["research_ready"]=False
    result["note"]="Hypothetical market snapshot; not verified trader decision time"
    return result
