"""Durable, serial batch audit and collection with a local SQLite journal."""
import csv
import json
import sqlite3
import time
import zipfile
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from gravity.collector import FIELDS, RESULT_FIELDS, archive_path, collect_one, sha256_file
from gravity.coverage import Archive, probe


def load_plan(path):
    jobs = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != FIELDS:
            raise ValueError("Unexpected plan header")
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("Malformed plan row")
            archive_path(row)
            if row["status"] != "planned":
                raise ValueError("Batch requires an offline planned CSV")
            jobs[row["url"]] = {k:row[k] for k in FIELDS[:5]}
    if not jobs:
        raise ValueError("Empty plan")
    return list(jobs.values())


def initialize(plan, state, root):
    digest = sha256_file(plan)
    jobs = load_plan(plan)
    if sha256_file(plan) != digest:
        raise ValueError("Plan changed while reading")
    state.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(state, timeout=60)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        con.execute("""CREATE TABLE IF NOT EXISTS jobs (
            url TEXT PRIMARY KEY, spec TEXT NOT NULL,
            audit TEXT, collection TEXT,
            audit_attempts INTEGER NOT NULL DEFAULT 0,
            collect_attempts INTEGER NOT NULL DEFAULT 0)""")
        existing = dict(con.execute("SELECT key,value FROM metadata"))
        expected = {"version":"1","plan_sha256":digest,"root":str(root.resolve())}
        if existing:
            if existing != expected:
                raise ValueError("Journal plan/root/version mismatch; use another state file")
        else:
            con.executemany("INSERT INTO metadata VALUES (?,?)",expected.items())
            con.executemany("INSERT INTO jobs(url,spec) VALUES (?,?)",
                            [(r["url"],json.dumps(r)) for r in jobs])
    return status(state)


def connect(state):
    if not state.is_file():
        raise ValueError("Batch state not found; run batch-init first")
    con = sqlite3.connect(state, timeout=60)
    con.row_factory = sqlite3.Row
    return con


def status(state):
    with closing(connect(state)) as con:
        rows = con.execute("SELECT spec,audit,collection FROM jobs").fetchall()
        audits, collections, datasets, symbols = Counter(),Counter(),Counter(),Counter()
        for row in rows:
            spec=json.loads(row["spec"])
            datasets[spec["dataset"]]+=1
            symbols[spec["symbol"]]+=1
            a=json.loads(row["audit"])["status"] if row["audit"] else "pending"
            audits[a]+=1
            if a=="available":
                c=json.loads(row["collection"])["result"] if row["collection"] else "pending"
                collections[c]+=1
        return {"total":len(rows),"audit":dict(audits),"collection_of_available":dict(collections),
                "by_dataset":dict(sorted(datasets.items())),
                "by_symbol":dict(sorted(symbols.items())),
                "audit_pass_finished":not audits["pending"],
                "collection_pass_finished":not audits["pending"] and not collections["pending"],
                "unresolved_audit":audits["error"]+audits["forbidden"],
                "collection_errors":collections["error"]}


def run(state, stage, limit=None, retry=False, delay=.35, audit_fn=probe,
        collect_fn=collect_one, progress=None):
    """Each attempted job commits independently. One invocation tries each URL once.

    The write lock spans one network operation so concurrent processes cannot
    perform the same job simultaneously. Ctrl+C rolls back only the current job.
    """
    if stage not in {"audit","collect"} or (limit is not None and limit<=0) or delay<0:
        raise ValueError("Invalid stage, limit or delay")
    attempted=0
    with closing(connect(state)) as con:
        root=Path(con.execute("SELECT value FROM metadata WHERE key='root'").fetchone()[0])
        candidates=[]
        for row in con.execute("SELECT url,audit,collection FROM jobs ORDER BY url"):
            a=json.loads(row["audit"])["status"] if row["audit"] else None
            c=json.loads(row["collection"])["result"] if row["collection"] else None
            if stage=="audit" and (a is None or (retry and a in {"error","forbidden"})):
                candidates.append(row["url"])
            if stage=="collect" and a=="available" and (c is None or (retry and c=="error")):
                candidates.append(row["url"])
        for url in candidates:
            if limit is not None and attempted>=limit:
                break
            with con:
                con.execute("BEGIN IMMEDIATE")
                row=con.execute("SELECT * FROM jobs WHERE url=?",[url]).fetchone()
                a=json.loads(row["audit"])["status"] if row["audit"] else None
                c=json.loads(row["collection"])["result"] if row["collection"] else None
                spec=json.loads(row["spec"])
                if stage=="audit":
                    if not (a is None or (retry and a in {"error","forbidden"})):
                        continue
                    result=audit_fn(Archive(**spec))
                    con.execute("UPDATE jobs SET audit=?, audit_attempts=audit_attempts+1 WHERE url=?",
                                [json.dumps(result),url])
                else:
                    if a!="available" or not (c is None or (retry and c=="error")):
                        continue
                    try:
                        result=collect_fn(spec,root)
                    except (OSError,ValueError,UnicodeError,zipfile.BadZipFile,RuntimeError,csv.Error) as exc:
                        result={"result":"error","detail":str(exc)}
                    result["collected_at"]=datetime.now(timezone.utc).isoformat()
                    con.execute("UPDATE jobs SET collection=?, collect_attempts=collect_attempts+1 WHERE url=?",
                                [json.dumps(result),url])
            attempted+=1
            if progress and attempted%25==0:
                progress(f"{stage}: {attempted} attempts saved")
            if delay:
                time.sleep(delay)
    return {"stage":stage,"attempted_this_run":attempted,**status(state)}


def export(state, audit_path, manifest_path):
    """Export complete passes only; preserve missing and failed outcomes.

    New file names are required. Nonavailable archives remain in audit CSV.
    """
    if audit_path.resolve()==manifest_path.resolve() or audit_path.exists() or manifest_path.exists():
        raise ValueError("Export requires distinct new output files")
    with closing(connect(state)) as con:
        rows=con.execute("SELECT spec,audit,collection FROM jobs ORDER BY url").fetchall()
    audits, manifests=[],[]
    for row in rows:
        spec=json.loads(row["spec"])
        if not row["audit"]:
            raise ValueError("Audit pass incomplete")
        a=json.loads(row["audit"])
        audits.append(spec|a)
        if a["status"]=="available":
            if not row["collection"]:
                raise ValueError("Collection pass incomplete")
            manifests.append(spec|json.loads(row["collection"]))
    if not manifests:
        raise ValueError("No available archives to export")
    for path,fields,data in ((audit_path,FIELDS,audits),(manifest_path,RESULT_FIELDS,manifests)):
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("x",encoding="utf-8",newline="") as handle:
            writer=csv.DictWriter(handle,fieldnames=fields)
            writer.writeheader()
            writer.writerows(data)
    return {"audit_rows":len(audits),"manifest_rows":len(manifests),
            "audit_statuses":dict(Counter(r["status"] for r in audits)),
            "collection_statuses":dict(Counter(r["result"] for r in manifests))}
