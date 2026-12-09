"""Seed a batch journal from positive S3 listing evidence; absence requires HEAD."""
import gzip
import hashlib
import json
import time
import xml.etree.ElementTree as ET
from collections import defaultdict, Counter
from contextlib import closing
from datetime import datetime, timezone

from gravity.batch import connect, status
from gravity.collector import archive_path
from gravity.universe import NS, listing_pages, fetch


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def group_specs(specs):
    groups=defaultdict(list)
    for spec in specs:
        path=archive_path(spec)
        if spec["dataset"]!="klines" or path.parent.name!="1d":
            raise ValueError("Index audit currently supports only 1d kline plans")
        prefix="data/futures/um/"+path.parent.as_posix()+"/"
        key="data/futures/um/"+path.as_posix()
        groups[prefix].append((key,spec["url"]))
    return groups


def listed_keys(prefix, keys, save, get=fetch):
    wanted=set(keys)
    if not wanted:
        return set()
    found=set()
    # Lexical start just before the earliest desired ZIP, including that ZIP.
    start=min(wanted).removesuffix(".zip")
    for root in listing_pages(prefix,save,get,start_after=start):
        for node in root.findall("s:Contents/s:Key",NS):
            key=node.text or ""
            if not key.startswith(prefix):
                raise ValueError("Unexpected object outside listing prefix")
            if key in wanted:
                found.add(key)
    return found


def initialize_tables(con):
    with con:
        con.execute("""CREATE TABLE IF NOT EXISTS index_groups(
            prefix TEXT PRIMARY KEY, status TEXT NOT NULL, attempts INTEGER NOT NULL,
            detail TEXT NOT NULL, checked_at TEXT NOT NULL, found INTEGER NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS index_pages(
            prefix TEXT NOT NULL, attempt INTEGER NOT NULL, page INTEGER NOT NULL,
            url TEXT NOT NULL, sha256 TEXT NOT NULL, raw_gzip BLOB NOT NULL,
            retrieved_at TEXT NOT NULL, PRIMARY KEY(prefix,attempt,page))""")


def index_status(state):
    with closing(connect(state)) as con:
        exists=con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='index_groups'").fetchone()
        groups=Counter()
        errors=[]
        pages=0
        if exists:
            for row in con.execute("SELECT * FROM index_groups ORDER BY prefix"):
                groups[row["status"]]+=1
                if row["status"]=="error":
                    errors.append({"prefix":row["prefix"],"detail":row["detail"]})
            pages=con.execute("SELECT count(*) FROM index_pages").fetchone()[0]
        seeded=0
        pending=0
        for row in con.execute("SELECT audit FROM jobs"):
            if row["audit"] is None:
                pending+=1
            elif json.loads(row["audit"]).get("detail","").startswith("S3 index positive:"):
                seeded+=1
        return {"groups":dict(groups),"listing_pages_saved":pages,
                "positive_index_audits":seeded,"pending_individual_audits":pending,
                "index_errors":errors}


def run_index(state,limit=None,retry=False,delay=.35,get=fetch,progress=None):
    if (limit is not None and limit<=0) or delay<0:
        raise ValueError("Invalid limit or delay")
    attempted=0
    seeded=0
    with closing(connect(state)) as con:
        specs=[json.loads(r[0]) for r in con.execute("SELECT spec FROM jobs")]
        groups=group_specs(specs)
        initialize_tables(con)
        for prefix,items in sorted(groups.items()):
            if limit is not None and attempted>=limit:
                break
            with con:
                con.execute("BEGIN IMMEDIATE")
                previous=con.execute("SELECT * FROM index_groups WHERE prefix=?",[prefix]).fetchone()
                if previous and (previous["status"]=="complete" or not retry):
                    continue
                pending=[(k,u) for k,u in items if con.execute(
                    "SELECT audit FROM jobs WHERE url=?",[u]).fetchone()[0] is None]
                if not pending:
                    continue
                attempt=(previous["attempts"] if previous else 0)+1
                def save(page,url,raw):
                    con.execute("INSERT INTO index_pages VALUES (?,?,?,?,?,?,?)",
                        [prefix,attempt,page,url,hashlib.sha256(raw).hexdigest(),gzip.compress(raw),utc_now()])
                try:
                    found=listed_keys(prefix,[k for k,u in pending],save,get)
                    outcome="complete"
                    detail=""
                except (OSError,ValueError,ET.ParseError) as exc:
                    found=set()
                    outcome="error"
                    detail=str(exc)
                checked=utc_now()
                for key,url in pending:
                    if key in found:
                        result={"status":"available","http_code":"",
                                "detail":"S3 index positive: "+prefix+"; download/checksum pending",
                                "checked_at":checked}
                        con.execute("UPDATE jobs SET audit=?,audit_attempts=audit_attempts+1 WHERE url=? AND audit IS NULL",
                                    [json.dumps(result),url])
                        seeded+=1
                con.execute("""INSERT OR REPLACE INTO index_groups
                    (prefix,status,attempts,detail,checked_at,found) VALUES (?,?,?,?,?,?)""",
                    [prefix,outcome,attempt,detail,checked,len(found)])
            attempted+=1
            if progress and attempted%10==0:
                progress(f"index: {attempted}/{len(groups)} groups attempted; {seeded} positive audits saved this run")
            if delay:
                time.sleep(delay)
    overall=status(state)
    return {"groups_total":len(groups),"groups_attempted_this_run":attempted,
            "positive_audits_this_run":seeded,**index_status(state),
            "total":overall["total"],"audit":overall["audit"],
            "note":"Only positive listing evidence seeds available; missing or failed index checks stay pending for individual HEAD. No eligibility inference."}
