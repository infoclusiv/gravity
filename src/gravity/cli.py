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
    bench = sub.add_parser("benchmark-audit")
    bench.add_argument("--audit", type=Path, required=True)
    bench.add_argument("--output", type=Path, required=True)
    bench.add_argument("--symbol", default="BTCUSDT")
    bench.add_argument("--online", action="store_true")
    comp = sub.add_parser("compare")
    comp.add_argument("--database", type=Path, required=True)
    comp.add_argument("--benchmark-db", type=Path, required=True)
    comp.add_argument("--symbol", required=True)
    comp.add_argument("--benchmark-symbol", default="BTCUSDT")
    comp.add_argument("--as-of", required=True)
    sens = sub.add_parser("timezone-scenarios")
    sens.add_argument("--catalog", type=Path, required=True)
    sens.add_argument("--database", type=Path, required=True)
    sens.add_argument("--symbol", required=True)
    sens.add_argument("--offset", action="append", required=True)
    deriv = sub.add_parser("derivatives")
    deriv.add_argument("--database", type=Path, required=True)
    deriv.add_argument("--catalog", type=Path, required=True)
    deriv.add_argument("--trade-id", required=True)
    deriv.add_argument("--offset", required=True)
    deriv.add_argument("--output", type=Path)
    init = sub.add_parser("batch-init")
    init.add_argument("--plan", type=Path, required=True)
    init.add_argument("--state", type=Path, required=True)
    init.add_argument("--root", type=Path, default=Path("data/raw/binance/um"))
    for command in ("batch-audit","batch-collect"):
        batch = sub.add_parser(command)
        batch.add_argument("--state", type=Path, required=True)
        batch.add_argument("--limit", type=int)
        batch.add_argument("--retry-errors", action="store_true")
    stat = sub.add_parser("batch-status")
    stat.add_argument("--state", type=Path, required=True)
    exp = sub.add_parser("batch-export")
    exp.add_argument("--state", type=Path, required=True)
    exp.add_argument("--audit", type=Path, required=True)
    exp.add_argument("--manifest", type=Path, required=True)
    rec = sub.add_parser("reconcile")
    for name in ("plan","audit","manifest","database","output"):
        rec.add_argument("--"+name,type=Path,required=True)
    prof = sub.add_parser("profiles")
    for name in ("database","catalog","output"):
        prof.add_argument("--"+name,type=Path,required=True)
    prof.add_argument("--offset",action="append",required=True)
    prof.add_argument("--benchmark-db",type=Path)
    uni = sub.add_parser("universe-inventory")
    uni.add_argument("--catalog",type=Path,required=True)
    uni.add_argument("--output",type=Path,required=True)
    uni.add_argument("--as-of",type=date.fromisoformat,required=True)
    up = sub.add_parser("universe-plan")
    for name in ("catalog","candidates","output"):
        up.add_argument("--"+name,type=Path,required=True)
    up.add_argument("--as-of",type=date.fromisoformat,required=True)
    up.add_argument("--offset",action="append",required=True)
    up.add_argument("--symbol",action="append")
    idx = sub.add_parser("batch-index-audit")
    idx.add_argument("--state",type=Path,required=True)
    idx.add_argument("--limit",type=int)
    idx.add_argument("--retry-errors",action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "universe-plan":
            from gravity.universe_plan import universe_plan
            print(json.dumps(universe_plan(args.catalog,args.candidates,args.output,args.as_of,
                                           args.offset,args.symbol),indent=2))
            return 0
        if args.command == "universe-inventory":
            import sys
            from gravity.universe import build_inventory
            result = build_inventory(args.catalog,args.output,args.as_of,
                                     progress=lambda line: print(line,file=sys.stderr,flush=True))
            print(json.dumps(result,indent=2))
            return 1 if result["source_errors"] else 0
        if args.command == "profiles":
            import sys
            from gravity.profiler import profiles
            print(json.dumps(profiles(args.database,args.catalog,args.output,args.offset,args.benchmark_db,
                                      progress=lambda line: print(line,file=sys.stderr,flush=True)),indent=2))
            return 0
        if args.command == "reconcile":
            from gravity.reconcile import reconcile
            print(json.dumps(reconcile(args.plan,args.audit,args.manifest,args.database,args.output),indent=2))
            return 0
        if args.command == "batch-index-audit":
            import sys
            from gravity.index_audit import run_index
            print(json.dumps(run_index(args.state,args.limit,args.retry_errors,
                                      progress=lambda line: print(line,file=sys.stderr,flush=True)),indent=2))
            return 0
        if args.command.startswith("batch-"):
            import sys
            from gravity import batch
            if args.command == "batch-init":
                result = batch.initialize(args.plan,args.state,args.root)
            elif args.command == "batch-status":
                result = batch.status(args.state)
            elif args.command == "batch-export":
                result = batch.export(args.state,args.audit,args.manifest)
            else:
                result = batch.run(args.state,args.command.removeprefix("batch-"),
                                   args.limit,args.retry_errors,
                                   progress=lambda line: print(line,file=sys.stderr,flush=True))
            print(json.dumps(result,indent=2))
            return 0
        if args.command == "derivatives":
            from gravity.derivatives import derivatives_report
            result = derivatives_report(args.database,args.catalog,args.trade_id,args.offset)
            payload = json.dumps(result,indent=2)
            if args.output:
                args.output.parent.mkdir(parents=True,exist_ok=True)
                with args.output.open("x",encoding="utf-8") as handle:
                    handle.write(payload+"\n")
            print(payload)
            return 0
        if args.command in {"benchmark-audit","compare","timezone-scenarios"}:
            from gravity.benchmark import audit_benchmark, compare, timezone_scenarios
            if args.command == "benchmark-audit":
                result = audit_benchmark(args.audit,args.output,args.symbol,args.online)
            elif args.command == "compare":
                result = compare(args.database,args.benchmark_db,args.symbol,args.benchmark_symbol,args.as_of)
            else:
                result = timezone_scenarios(args.catalog,args.database,args.symbol,args.offset)
            print(json.dumps(result,indent=2))
            return 0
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
