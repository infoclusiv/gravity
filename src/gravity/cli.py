"""Command-line entry points; online probing requires explicit opt-in."""
import argparse
import json
from datetime import date
from pathlib import Path
from gravity.catalog import read_catalog, summarize
from gravity.coverage import INTERVALS, plan, write_audit
from gravity.collector import read_audit, collect


def main():
    parser = argparse.ArgumentParser(prog="gravity")
    sub = parser.add_subparsers(dest="command", required=True)
    catalog = sub.add_parser("catalog")
    catalog.add_argument("--input", type=Path, required=True)
    audit = sub.add_parser("audit")
    audit.add_argument("--input", type=Path, required=True)
    audit.add_argument("--output", type=Path, required=True)
    audit.add_argument("--symbol", action="append", default=[])
    audit.add_argument("--lookback", type=int, default=30)
    audit.add_argument("--after", type=int, default=0)
    audit.add_argument("--interval", choices=sorted(INTERVALS), default="1h")
    audit.add_argument("--as-of", type=date.fromisoformat)
    audit.add_argument("--limit", type=int)
    audit.add_argument("--online", action="store_true")
    download = sub.add_parser("collect")
    download.add_argument("--audit", type=Path, required=True)
    download.add_argument("--root", type=Path, default=Path("data/raw/binance/um"))
    download.add_argument("--manifest", type=Path, required=True)
    download.add_argument("--limit", type=int)
    norm = sub.add_parser("normalize")
    norm.add_argument("--manifest", type=Path, required=True)
    norm.add_argument("--root", type=Path, default=Path("data/raw/binance/um"))
    norm.add_argument("--output", type=Path, required=True)
    feat = sub.add_parser("features")
    feat.add_argument("--database", type=Path, required=True)
    feat.add_argument("--output", type=Path, required=True)
    snap = sub.add_parser("snapshot")
    snap.add_argument("--database", type=Path, required=True)
    snap.add_argument("--symbol", required=True)
    snap.add_argument("--as-of", required=True)
    args = parser.parse_args()
    try:
        if args.command == "features":
            from gravity.features import build_features
            print(json.dumps(build_features(args.database,args.output),indent=2))
            return 0
        if args.command == "snapshot":
            from gravity.features import snapshot
            print(json.dumps(snapshot(args.database,args.symbol,args.as_of),indent=2))
            return 0
        if args.command == "normalize":
            from gravity.normalize import normalize
            report = normalize(args.manifest, args.root, args.output)
            print(json.dumps({k:v for k,v in report.items() if k!="files"},indent=2))
            return 1 if report["errors"] or report["skipped_failed_manifest_rows"] else 0
        if args.command == "collect":
            rows = read_audit(args.audit)
            if args.limit is not None and args.limit <= 0:
                raise ValueError("Limit must be positive")
            selected = rows[:args.limit] if args.limit is not None else rows
            if not selected:
                raise ValueError("No available archives in audit")
            counts = collect(selected, args.root, args.manifest)
            print(json.dumps({"available_total": len(rows), "attempted": len(selected), "statuses": counts}, indent=2))
            return 1 if counts.get("error") else 0
        rows = read_catalog(args.input)
        if args.command == "catalog":
            result = summarize(rows)
        else:
            if args.symbol:
                rows = [r for r in rows if r["symbol"] in args.symbol]
            if not rows:
                raise ValueError("No matching observations")
            if args.limit is not None and args.limit <= 0:
                raise ValueError("Limit must be positive")
            jobs = plan(rows, args.lookback, args.after, args.interval, args.as_of)
            total = len(jobs)
            if args.limit is not None:
                jobs = jobs[:args.limit]
            if args.output.resolve() == args.input.resolve() or args.output.exists():
                raise ValueError("Output must be a new file, distinct from input")
            result = {"planned_total": total, "written": len(jobs),
                      "statuses": write_audit(jobs, args.output, args.online)}
        print(json.dumps(result, indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
