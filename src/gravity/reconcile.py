"""Reconcile planned archives, download outcomes and normalized row coverage."""
import csv
import json
from collections import defaultdict, Counter
from pathlib import Path

from gravity.batch import load_plan
from gravity.collector import FIELDS, RESULT_FIELDS, archive_path, sha256_file
from gravity.normalize import STEPS, bounds


def indexed_csv(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != fields:
            raise ValueError(f"Unexpected CSV header: {path}")
        rows = {}
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("Malformed CSV row")
            archive_path(row)
            if row["url"] in rows:
                raise ValueError("Duplicate URL in report")
            rows[row["url"]] = row
    return rows


def summarize_file(spec, audit, collection, groups):
    dataset=spec["dataset"]
    interval=archive_path(spec).parent.name if dataset=="klines" else None
    step=STEPS[interval] if interval else (300000 if dataset=="metrics" else None)
    start,end=bounds(spec)
    expected=(end-start)//step if step else None
    result={"symbol":spec["symbol"],"dataset":dataset,"period":spec["period"],
            "url":spec["url"],"interval":interval,"audit":audit["status"] if audit else "unreported",
            "collection":collection["result"] if collection else "unreported",
            "expected_grid_rows":expected,"normalized_rows":0,"distinct_in_grid":0 if step else None,
            "missing_grid_rows":expected,"extra_or_off_grid_rows":0,"duplicate_rows":0,
            "provenance_mismatch_rows":0}
    for g in groups:
        digest,symbol,bar_interval,day,n,unique,off_grid=g
        result["normalized_rows"]+=n
        result["duplicate_rows"]+=n-unique
        if (not collection or collection["result"] not in {"cached","downloaded"}
            or digest!=collection["sha256"] or symbol!=spec["symbol"]
            or bar_interval!=interval):
            result["provenance_mismatch_rows"]+=n
            continue
        if step:
            if start<=day*86400000<end:
                result["distinct_in_grid"]+=unique-off_grid
                result["extra_or_off_grid_rows"]+=off_grid
            else:
                result["extra_or_off_grid_rows"]+=n
    if step:
        result["missing_grid_rows"]=max(0,expected-result["distinct_in_grid"])
    if result["provenance_mismatch_rows"]:
        state="provenance_mismatch"
    elif not audit:
        state="audit_unreported"
    elif audit["status"]!="available":
        state="audit_"+audit["status"]
    elif not collection:
        state="collection_unreported"
    elif collection["result"] not in {"cached","downloaded"}:
        state="collection_"+collection["result"]
    elif not result["normalized_rows"]:
        state="normalization_missing"
    elif result["duplicate_rows"] or result["extra_or_off_grid_rows"] or result["missing_grid_rows"]:
        state="grid_anomaly"
    else:
        state="grid_complete" if step else "funding_observed_unverified_cadence"
    result["status"]=state
    return result


def reconcile(plan, audit, manifest, database, output):
    import duckdb
    planned={r["url"]:r for r in load_plan(plan)}
    audits=indexed_csv(audit,FIELDS)
    collections=indexed_csv(manifest,RESULT_FIELDS)
    if not set(audits)<=set(planned) or not set(collections)<=set(planned):
        raise ValueError("Report contains URLs outside plan")
    if not database.is_file():
        raise ValueError("Normalized database not found")
    groups=defaultdict(list)
    unexpected=Counter()
    with duckdb.connect(str(database),read_only=True) as con:
        for dataset in ("klines","metrics","fundingRate"):
            interval="bar_interval" if dataset=="klines" else "NULL::VARCHAR"
            step=("CASE bar_interval "+" ".join(f"WHEN '{k}' THEN {v}" for k,v in STEPS.items())+" END"
                  if dataset=="klines" else "300000" if dataset=="metrics" else "1")
            q=f"""SELECT source_url, source_sha256, symbol, {interval} AS iv,
                event_ms // 86400000 AS day, count(*) AS n, count(DISTINCT event_ms) AS u,
                count(DISTINCT CASE WHEN event_ms % ({step}) != 0 THEN event_ms END) AS off_grid
                FROM "{dataset}" GROUP BY 1,2,3,4,5"""
            for url,*g in con.execute(q).fetchall():
                if url not in planned or planned[url]["dataset"]!=dataset:
                    unexpected[dataset]+=g[4]
                else:
                    groups[url].append(g)
    results=[summarize_file(spec,audits.get(url),collections.get(url),groups[url])
             for url,spec in planned.items()]
    summary=defaultdict(lambda: {"files":0,"statuses":Counter(),"expected_grid_rows":0,
                                 "distinct_in_grid":0,"normalized_rows":0,"missing_grid_rows":0})
    for row in results:
        key=(row["symbol"],row["dataset"],row["interval"] or "-")
        item=summary[key]
        item["files"]+=1
        item["statuses"][row["status"]]+=1
        item["normalized_rows"]+=row["normalized_rows"]
        if row["expected_grid_rows"] is not None:
            for field in ("expected_grid_rows","distinct_in_grid","missing_grid_rows"):
                item[field]+=row[field]
    by_symbol_dataset=[]
    for (symbol,dataset,interval),item in sorted(summary.items()):
        expected=item["expected_grid_rows"]
        by_symbol_dataset.append({"symbol":symbol,"dataset":dataset,"interval":interval,**item,
                                  "grid_coverage_fraction":item["distinct_in_grid"]/expected if expected else None})
    report={"planned":len(planned),"statuses":dict(Counter(r["status"] for r in results)),
            "unexpected_database_rows":dict(unexpected),
            "by_symbol_dataset":by_symbol_dataset,
            "input_sha256":{k:sha256_file(p) for k,p in (("plan",plan),("audit",audit),("manifest",manifest),("database",database))},
            "research_ready":False,
            "note":"Calendar grid coverage, not proof of venue eligibility or point-in-time availability. Funding completeness is not inferred."}
    output.mkdir(parents=True,exist_ok=False)
    with (output/"coverage-files.csv").open("x",encoding="utf-8",newline="") as handle:
        writer=csv.DictWriter(handle,fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    (output/"coverage-summary.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return {k:v for k,v in report.items() if k!="by_symbol_dataset"}
