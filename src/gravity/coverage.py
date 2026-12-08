"""Plan and probe Binance Vision archive objects; never infer row coverage from HTTP."""
import csv
import time
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = "https://data.binance.vision/data/futures/um"
INTERVALS = {"1m", "5m", "15m", "1h", "4h", "1d"}


@dataclass(frozen=True, order=True)
class Archive:
    symbol: str
    dataset: str
    partition: str
    period: str
    url: str


def day_range(start: date, end: date):
    while start <= end:
        yield start
        start += timedelta(days=1)


def plan(rows, lookback=30, after=0, interval="1h", as_of=None):
    """Calendar-day exploratory audit, padded one day for unknown timezone.

    No decision-time conversion is attempted. Dates are archive partition labels,
    not verified UTC trade timestamps. Never plan dates on or after as_of.
    """
    if lookback < 0 or after < 0 or interval not in INTERVALS:
        raise ValueError("Invalid lookback, after or interval")
    as_of = as_of or datetime.now(timezone.utc).date()
    jobs = set()
    for row in rows:
        symbol = row["symbol"]
        # Always pad: local dates may differ from UTC even with a known timezone.
        start = date.fromisoformat(row["opened_local"][:10]) - timedelta(days=lookback+1)
        end = (date.fromisoformat(row["closed_local"][:10]) + timedelta(days=after+1)
               if row["closed_local"] else as_of - timedelta(days=1))
        for day in day_range(start, min(end, as_of-timedelta(days=1))):
            d, m = day.isoformat(), day.strftime("%Y-%m")
            for dataset, subpath, filename in (
                ("klines", f"klines/{symbol}/{interval}", f"{symbol}-{interval}-{d}.zip"),
                ("metrics", f"metrics/{symbol}", f"{symbol}-metrics-{d}.zip"),
            ):
                jobs.add(Archive(symbol, dataset, "daily", d, f"{BASE}/daily/{subpath}/{filename}"))
            # Monthly funding is published after the month; the current month is not yet complete.
            if day.replace(day=1) < as_of.replace(day=1):
                jobs.add(Archive(symbol, "fundingRate", "monthly", m,
                                 f"{BASE}/monthly/fundingRate/{symbol}/{symbol}-fundingRate-{m}.zip"))
    return sorted(jobs)


def probe(job, timeout=15, retries=2, opener=urlopen, sleeper=time.sleep):
    """HEAD only, bounded retry; ambiguous failures are not classified as missing."""
    for attempt in range(retries+1):
        status, code, detail = "error", "", ""
        try:
            with opener(Request(job.url, method="HEAD"), timeout=timeout) as response:
                code = response.status
                status = "available" if 200 <= code < 300 else "error"
        except HTTPError as exc:
            code, detail = exc.code, str(exc.reason)
            status = "not_found" if code == 404 else "forbidden" if code == 403 else "error"
        except (URLError, TimeoutError, OSError) as exc:
            detail = str(exc)
        if status != "error" or attempt == retries or (code and code not in {408, 429, 500, 502, 503, 504}):
            return {"status": status, "http_code": code, "detail": detail,
                    "checked_at": datetime.now(timezone.utc).isoformat()}
        sleeper(2 ** attempt)


def write_audit(jobs, path: Path, online=False, delay=0.25):
    if delay < 0:
        raise ValueError("Negative delay")
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["symbol", "dataset", "partition", "period", "url", "status",
              "http_code", "detail", "checked_at"]
    counts = {}
    # Stream and flush each row so interrupted scans preserve completed probes.
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for job in jobs:
            result = probe(job) if online else {"status": "planned", "http_code": "", "detail": "", "checked_at": ""}
            writer.writerow(asdict(job) | result)
            handle.flush()
            status = result["status"]
            counts[status] = counts.get(status, 0) + 1
            if online:
                time.sleep(delay)
    return counts
