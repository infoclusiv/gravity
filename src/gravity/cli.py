"""Command-line entry points; online probing requires explicit opt-in."""
import argparse
import json
from datetime import date
from pathlib import Path
from gravity.catalog import read_catalog, summarize
from gravity.coverage import INTERVALS, plan, write_audit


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
    args = parser.parse_args()
    try:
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
    main()
