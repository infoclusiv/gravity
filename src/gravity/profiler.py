"""Build scenario-based trade dossiers from existing normalized data, without refitting."""
import csv
import json
import re
from collections import Counter
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path

from gravity.catalog import read_catalog
from gravity.collector import sha256_file
from gravity.features import FIELDS, HOUR, WINDOWS, feature_rows, iso
from gravity.derivatives import METRIC_FIELDS, metric_window, funding_summary

METRIC_WINDOWS=(1,4,24,168)


def scenario_ms(local, offset):
    if not re.fullmatch(r"[+-](?:0[0-9]|1[0-4]):[0-5][0-9]",offset) or (offset[1:3]=="14" and offset[4:]!="00"):
        raise ValueError("Explicit fixed offset required")
    return int(datetime.fromisoformat(local+offset).timestamp()*1000)


def prior_features(con, symbol, cutoff):
    """Compute only the final prefix snapshot, with all 721 required bars at most."""
    bars=con.execute("""SELECT event_ms,available_ms,close,high,low,quote_volume,taker_buy_quote_volume
        FROM klines WHERE symbol=? AND bar_interval='1h' AND available_ms<?
        ORDER BY event_ms DESC LIMIT 721""",[symbol,cutoff]).fetchall()
    if not bars:
        return "missing", None, None
    # The source guarantees theoretical availability; feature_rows verifies continuity.
    result=None
    for row in feature_rows(symbol,reversed(bars)):
        result=dict(zip(FIELDS,row))
    age=cutoff-result["as_of_ms"]
    return ("stale" if age>HOUR else "fresh"),result,age


def profile_one(con, ref, trade, offset):
    start=scenario_ms(trade["opened_local"],offset)
    end=scenario_ms(trade["closed_local"],offset) if trade["closed_local"] else None
    symbol=trade["symbol"]
    key={"trade_id":trade["trade_id"],"assumed_offset":offset}
    state,asset,age=prior_features(con,symbol,start)
    row={**key,"symbol":symbol,"side":trade["side"],"scenario_utc":iso(start),
         "catalog_timezone":trade["timezone"] or None,"catalog_exchange":trade["exchange"] or None,
         "source_flags":trade["flags"],"snapshot_status":state,
         "feature_as_of_utc":iso(asset["as_of_ms"]) if asset else None,"age_ms":age}
    # Stale snapshots are explicitly excluded rather than reused.
    for name in FIELDS[2:]:
        row[name]=asset[name] if state=="fresh" else None
    benchmark_status="asset_unavailable"
    bench=None
    if state=="fresh":
        benchmark_status,bench,_=prior_features(ref,"BTCUSDT",start)
        if benchmark_status=="fresh" and bench["as_of_ms"]!=asset["as_of_ms"]:
            benchmark_status="timestamp_mismatch"
    row["btc_status"]=benchmark_status
    for h in WINDOWS:
        field=f"return_{h}h"
        b=bench[field] if benchmark_status=="fresh" else None
        a=row[field]
        row[f"btc_{field}"]=b
        row[f"btc_difference_{h}h_pp"]=(a-b)*100 if a is not None and b is not None else None
    metrics=con.execute("SELECT event_ms,"+",".join(METRIC_FIELDS)+
        " FROM metrics WHERE symbol=? AND event_ms>=? AND event_ms<? ORDER BY event_ms",
        [symbol,start-168*HOUR,start]).fetchall()
    diagnostic={**key,"symbol":symbol,"scenario_utc":iso(start),
                "predictive_use_allowed":False}
    for h in METRIC_WINDOWS:
        w=metric_window(metrics,start-h*HOUR,start)
        diagnostic[f"metrics_grid_complete_{h}h"]=w["complete_grid"]
        diagnostic[f"metrics_rows_{h}h"]=w["rows"]
        for name in METRIC_FIELDS:
            v=(w["values"] or {}).get(name,{})
            diagnostic[f"{name}_last_{h}h"]=v.get("last")
            diagnostic[f"{name}_change_{h}h"]=v.get("change_fraction")
    outcome={**key,"symbol":symbol,"side":trade["side"],"status":trade["status"],
             "reported_entry_price":trade["entry_price"] or None,
             "reported_size_kind":trade["size_kind"],
             "reported_notional_usd":trade["notional_usd_reported"] or None,
             "reported_realized_pnl_usd":trade["realized_pnl_usd"] or None,
             "reported_unrealized_pnl_usd":trade["unrealized_pnl_usd"] or None,
             "entry_price_vs_prior_close":float(trade["entry_price"])/row["close"]-1
                 if trade["entry_price"] and row["close"] else None,
             "scenario_end_utc":iso(end) if end is not None else None,
             "scenario_duration_hours":(end-start)/HOUR if end is not None else None,
             "funding_status":"not_applicable","funding_settlements":None,
             "funding_net_constant_notional_fraction":None,"funding_unexpected_spacing":None,
             "funding_boundary_coverage_uncertain":True}
    if end is not None and end>start and trade["side"] in {"short","long"}:
        funding=con.execute('SELECT event_ms,funding_interval_hours,funding_rate FROM "fundingRate" WHERE symbol=? ORDER BY event_ms',[symbol]).fetchall()
        try:
            f=funding_summary(funding,start,end,trade["side"])
            outcome.update(funding_status="observed" if f["observed_interior_settlements"] else "missing",
                           funding_settlements=f["observed_interior_settlements"],
                           funding_net_constant_notional_fraction=f["hypothetical_constant_notional_net_fraction"],
                           funding_unexpected_spacing=f["unexpected_internal_spacing_count"])
        except ValueError:
            outcome["funding_status"]="invalid_series"
    return row,diagnostic,outcome


def profiles(database: Path, catalog: Path, output: Path, offsets, benchmark_db=None, progress=None):
    import duckdb
    if not database.is_file() or (benchmark_db is not None and not benchmark_db.is_file()):
        raise ValueError("Normalized database not found")
    trades=read_catalog(catalog)
    offsets=list(dict.fromkeys(offsets))
    if not offsets:
        raise ValueError("At least one explicit offset required")
    for offset in offsets:
        scenario_ms(trades[0]["opened_local"],offset)
    if output.exists():
        raise ValueError("Output must be a new directory")
    rows,diagnostics,outcomes=[],[],[]
    with ExitStack() as stack:
        con=stack.enter_context(duckdb.connect(str(database),read_only=True))
        ref=stack.enter_context(duckdb.connect(str(benchmark_db),read_only=True)) if benchmark_db else con
        for trade in trades:
            for offset in offsets:
                a,b,c=profile_one(con,ref,trade,offset)
                rows.append(a); diagnostics.append(b); outcomes.append(c)
            if progress:
                progress(f"profiles: {len(rows)} scenarios computed")
    summary={"observations":len(trades),"scenario_rows":len(rows),"offsets":offsets,
             "snapshot_status":dict(Counter(r["snapshot_status"] for r in rows)),
             "btc_status":dict(Counter(r["btc_status"] for r in rows)),
             "non_null_returns":{f"{h}h":sum(r[f"return_{h}h"] is not None for r in rows) for h in WINDOWS},
             "funding_status":dict(Counter(r["funding_status"] for r in outcomes)),
             "tracking_start_flagged_observations":sum("possible_tracking_start" in t["flags"] for t in trades),
             "inputs":{"database_sha256":sha256_file(database),"catalog_sha256":sha256_file(catalog),
                       "benchmark_sha256":sha256_file(benchmark_db) if benchmark_db else sha256_file(database)},
             "research_ready":False,
             "note":"Offsets are sensitivity scenarios, not independent trades or confirmed decision times. No actual fills, causal derivatives availability or historical eligible universe established."}
    output.mkdir(parents=True,exist_ok=False)
    for name,data in (("entry-features.csv",rows),("derivatives-diagnostics.csv",diagnostics),("observed-outcomes.csv",outcomes)):
        with (output/name).open("x",encoding="utf-8",newline="") as handle:
            writer=csv.DictWriter(handle,fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    (output/"profiles-summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    return summary
