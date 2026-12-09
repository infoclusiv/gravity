"""Verified raw archive collection. No extraction or trading decisions."""
import csv
import hashlib
import io
import re
import time
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen
from urllib.parse import quote
from gravity.symbols import valid_usdt_symbol

from gravity.coverage import BASE, INTERVALS

MAX_BYTES = 1024 * 1024 * 1024
CHUNK = 1024 * 1024
FIELDS = ["symbol", "dataset", "partition", "period", "url", "status",
          "http_code", "detail", "checked_at"]
RESULT_FIELDS = ["symbol", "dataset", "partition", "period", "url", "result",
                 "sha256", "bytes", "csv_member", "csv_records", "local_path",
                 "collected_at", "detail"]


def archive_path(row):
    """Reconstruct allowed paths, never trust arbitrary audit URLs."""
    symbol, dataset, period, partition = (row[k] for k in
        ("symbol", "dataset", "period", "partition"))
    if not valid_usdt_symbol(symbol):
        raise ValueError("Invalid symbol")
    if partition == "monthly":
        if not re.fullmatch(r"\d{4}-\d{2}", period):
            raise ValueError("Invalid monthly period")
        date.fromisoformat(period+"-01")
    elif partition == "daily":
        if date.fromisoformat(period).isoformat()!=period:
            raise ValueError("Invalid daily period")
    else:
        raise ValueError("Unsupported partition")
    if dataset == "fundingRate" and partition == "monthly":
        rel = f"monthly/fundingRate/{symbol}/{symbol}-fundingRate-{period}.zip"
    elif dataset == "metrics" and partition == "daily":
        rel = f"daily/metrics/{symbol}/{symbol}-metrics-{period}.zip"
    elif dataset == "klines":
        matches = [f"{partition}/klines/{symbol}/{i}/{symbol}-{i}-{period}.zip"
                   for i in INTERVALS]
        rel = next((p for p in matches if row["url"] == f"{BASE}/{quote(p,safe='/')}"),None)
        if rel is None:
            raise ValueError("Invalid kline path")
    else:
        raise ValueError("Unsupported dataset or partition")
    if row["url"] != f"{BASE}/{quote(rel,safe='/')}":
        raise ValueError("Unexpected archive URL")
    return Path(rel)


def read_audit(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != FIELDS:
            raise ValueError("Unexpected audit header")
        rows = []
        seen = set()
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("Malformed audit row")
            archive_path(row)
            if row["status"] == "available" and row["url"] not in seen:
                rows.append(row)
                seen.add(row["url"])
    return rows


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def request(url, opener, timeout):
    return opener(Request(url, headers={"User-Agent": "GravityResearch/0.2"}), timeout=timeout)


def expected_checksum(url, filename, opener, timeout):
    with request(url + ".CHECKSUM", opener, timeout) as response:
        payload = response.read(4097)
    if len(payload) > 4096:
        raise ValueError("Oversized checksum")
    parts = payload.decode("utf-8").strip().split()
    if len(parts) != 2 or not re.fullmatch(r"[a-fA-F0-9]{64}", parts[0]):
        raise ValueError("Invalid checksum format")
    if parts[1].lstrip("*") != filename:
        raise ValueError("Checksum refers to another file")
    return parts[0].lower()


def inspect_zip(path, expected_member):
    """Read the whole CSV (CRC checked by zipfile); do not extract any files."""
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) != 1 or entries[0].filename != expected_member:
            raise ValueError("Unexpected ZIP layout")
        member = entries[0]
        if member.file_size > MAX_BYTES:
            raise ValueError("Uncompressed size exceeds limit")
        with archive.open(member) as binary, io.TextIOWrapper(binary, encoding="utf-8-sig", newline="") as text:
            count = sum(1 for row in csv.reader(text, strict=True) if row)
        if not count:
            raise ValueError("Empty CSV")
    return member.filename, count


def collect_one(row, root, opener=urlopen, timeout=45):
    rel = archive_path(row)
    destination = root / rel
    destination.parent.mkdir(parents=True, exist_ok=True)
    digest = expected_checksum(row["url"], destination.name, opener, timeout)
    if destination.exists():
        if sha256_file(destination) != digest:
            raise ValueError("Cached file checksum mismatch; move it aside before retry")
        member, records = inspect_zip(destination, destination.with_suffix(".csv").name)
        result = "cached"
    else:
        temporary = None
        try:
            with NamedTemporaryFile(dir=destination.parent, suffix=".part", delete=False) as handle:
                temporary = Path(handle.name)
                downloaded = 0
                with request(row["url"], opener, timeout) as response:
                    while chunk := response.read(CHUNK):
                        downloaded += len(chunk)
                        if downloaded > MAX_BYTES:
                            raise ValueError("Archive exceeds size limit")
                        handle.write(chunk)
            if sha256_file(temporary) != digest:
                raise ValueError("Downloaded file checksum mismatch")
            member, records = inspect_zip(temporary, destination.with_suffix(".csv").name)
            temporary.replace(destination)
            result = "downloaded"
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return {"result": result, "sha256": digest, "bytes": destination.stat().st_size,
            "csv_member": member, "csv_records": records, "local_path": rel.as_posix(),
            "detail": ""}


def collect(rows, root, manifest, delay=0.3, opener=urlopen):
    if delay < 0:
        raise ValueError("Negative delay")
    manifest.parent.mkdir(parents=True, exist_ok=True)
    counts = {}
    with manifest.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        for row in rows:
            result = {key: row[key] for key in RESULT_FIELDS[:5]}
            try:
                result.update(collect_one(row, root, opener))
            except (OSError, ValueError, UnicodeError, zipfile.BadZipFile, RuntimeError, csv.Error) as exc:
                result.update(result="error", detail=str(exc))
            result["collected_at"] = datetime.now(timezone.utc).isoformat()
            writer.writerow(result)
            handle.flush()
            status = result["result"]
            counts[status] = counts.get(status, 0) + 1
            if delay:
                time.sleep(delay)
    return counts
