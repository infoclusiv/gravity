"""Retrospective derivatives diagnostics, not point-in-time predictors or actual PnL."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import re
from gravity.catalog import read_catalog
from gravity.collector import sha256_file
from gravity.features import iso

HOUR = 3600000
METRIC_STEP = 300000
FUNDING_JITTER_MS = 1000
WINDOWS = (1, 4, 24, 168)
METRIC_FIELDS = ("sum_open_interest", "sum_open_interest_value",
                 "count_toptrader_long_short_ratio", "sum_toptrader_long_short_ratio",
                 "count_long_short_ratio", "sum_taker_long_short_vol_ratio")


def utc_ms(value):
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("Explicit UTC offset required")
    return int(moment.timestamp()*1000)


def funding_summary(rows, start, end, side):
    """Rows are (reported event_ms, interval hours, fractional rate).

    Strict interior only. Rates are realized settlements, not estimated funding.
    Coverage is a diagnostic, not a proof of exchange settlement completeness.
    """
    if start >= end or side not in {"short", "long"}:
        raise ValueError("Invalid funding window or side")
    if any(b[0] <= a[0] for a,b in zip(rows,rows[1:])):
        raise ValueError("Duplicate or unordered funding timestamps")
    if any(h <= 0 for _,h,_ in rows):
        raise ValueError("Non-positive funding interval")
    inside = [(t,h,r) for t,h,r in rows if start < t < end]
    # A few ms of timestamp jitter can straddle an assumed fill boundary.
    # Exclude ambiguous near-boundary events from all hypothetical cash flows.
    near = [(t,h,r) for t,h,r in rows
            if abs(t-start)<=FUNDING_JITTER_MS or abs(t-end)<=FUNDING_JITTER_MS]
    selected = [(t,h,r) for t,h,r in inside
                if t-start>FUNDING_JITTER_MS and end-t>FUNDING_JITTER_MS]
    signed = [r if side=="short" else -r for _,_,r in selected]
    gaps = []
    for a,b in zip(selected,selected[1:]):
        spacing = b[0]-a[0]
        if min(abs(spacing-a[1]*HOUR),abs(spacing-b[1]*HOUR)) > FUNDING_JITTER_MS:
            gaps.append({"previous_utc":iso(a[0]),"next_utc":iso(b[0]),"spacing_ms":spacing,
                         "previous_interval_hours":a[1],"next_interval_hours":b[1]})
    first,last = (selected[0],selected[-1]) if selected else (None,None)
    before = next((r for r in reversed(rows) if r[0]<start-FUNDING_JITTER_MS),None)
    after = next((r for r in rows if r[0]>end+FUNDING_JITTER_MS),None)
    return {
        "observed_interior_settlements":len(selected),
        "near_boundary_settlements_excluded":len(near),
        "positive_rates":sum(r>0 for _,_,r in selected),
        "negative_rates":sum(r<0 for _,_,r in selected),
        "zero_rates":sum(r==0 for _,_,r in selected),
        "reported_interval_hours_counts":dict(sorted(Counter(h for _,h,_ in selected).items())),
        "sum_market_rates":sum(r for _,_,r in selected) if selected else None,
        "hypothetical_constant_notional_net_fraction":sum(signed) if signed else None,
        "hypothetical_constant_notional_received_fraction":sum(max(r,0) for r in signed) if signed else None,
        "hypothetical_constant_notional_paid_fraction":sum(max(-r,0) for r in signed) if signed else None,
        "first_settlement_utc":iso(first[0]) if first else None,
        "last_settlement_utc":iso(last[0]) if last else None,
        "prior_observed_settlement_utc":iso(before[0]) if before else None,
        "next_observed_settlement_utc":iso(after[0]) if after else None,
        "start_to_first_hours":(first[0]-start)/HOUR if first else None,
        "last_to_end_hours":(end-last[0])/HOUR if last else None,
        "unexpected_internal_spacing_count":len(gaps),
        "unexpected_internal_spacing_examples":gaps[:20],
        "boundary_coverage_uncertain":True,
        "actual_funding_pnl_known":False,
        "predictive_use_allowed":False,
        "note":"Positive market funding is received by shorts under the standard sign convention. Fixed notional, not actual position size or PnL."
    }


def metric_window(rows, start, end):
    """Reported labels only; reject gaps and stale endpoints for changes."""
    selected = [r for r in rows if start <= r[0] < end]
    if not selected:
        return {"rows":0,"complete_grid":False,"values":None}
    times = [r[0] for r in selected]
    expected = (end-1)//METRIC_STEP-(start-1)//METRIC_STEP
    complete = (len(times)==expected and all(t%METRIC_STEP==0 for t in times)
                and all(b-a==METRIC_STEP for a,b in zip(times,times[1:])))
    first,last = selected[0],selected[-1]
    values = {}
    for i,name in enumerate(METRIC_FIELDS,1):
        a,b=first[i],last[i]
        values[name]={"first":a,"last":b,
                      "change_fraction":b/a-1 if complete and a is not None and a!=0 and b is not None else None,
                      "null_count":sum(r[i] is None for r in selected)}
    return {"rows":len(selected),"expected_grid_rows":expected,"complete_grid":complete,
            "first_label_utc":iso(first[0]),"last_label_utc":iso(last[0]),"values":values,
            "predictive_use_allowed":False}


def derivatives_report(database: Path, catalog: Path, trade_id: str, offset: str):
    import duckdb
    if not database.is_file():
        raise ValueError("Normalized database not found")
    if not re.fullmatch(r"[+-](?:0[0-9]|1[0-4]):[0-5][0-9]",offset) or (offset[1:3]=="14" and offset[4:]!="00"):
        raise ValueError("Explicit fixed offset required, e.g. +00:00")
    trade = next((r for r in read_catalog(catalog) if r["trade_id"]==trade_id),None)
    if not trade:
        raise ValueError("Trade not found")
    if trade["status"]!="closed" or trade["side"] not in {"short","long"}:
        raise ValueError("This diagnostic requires a closed trade with known side")
    start,end = (utc_ms(trade[k]+offset) for k in ("opened_local","closed_local"))
    if start>=end:
        raise ValueError("Invalid scenario duration")
    symbol=trade["symbol"]
    with duckdb.connect(str(database),read_only=True) as con:
        funding=con.execute("""SELECT event_ms,funding_interval_hours,funding_rate
           FROM fundingRate WHERE symbol=? ORDER BY event_ms""",[symbol]).fetchall()
        metrics=con.execute("SELECT event_ms,"+",".join(METRIC_FIELDS)+
            " FROM metrics WHERE symbol=? AND event_ms>=? AND event_ms<? ORDER BY event_ms",
            [symbol,start-max(WINDOWS)*HOUR,start]).fetchall()
    return {"trade_id":trade_id,"symbol":symbol,"side":trade["side"],
            "assumed_offset":offset,"catalog_timezone":trade["timezone"] or None,
            "start_scenario_utc":iso(start),"end_scenario_utc":iso(end),
            "database_sha256":sha256_file(database),
            "funding_during_position":funding_summary(funding,start,end,trade["side"]),
            "pre_entry_metrics_by_reported_label":{f"{h}h":metric_window(metrics,start-h*HOUR,start) for h in WINDOWS},
            "research_ready":False,"note":"Retrospective label diagnostics only. Exchange, timezone, fills and actual publication times remain unverified."}
