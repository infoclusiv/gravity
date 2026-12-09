"""Historical archive candidate inventory; never equate discovery with eligibility."""
import csv
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from gravity.catalog import read_catalog
from gravity.collector import sha256_file
from gravity.symbols import valid_usdt_symbol

BUCKET = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
EXCHANGE = "https://fapi.binance.com/fapi/v1/exchangeInfo"
PREFIXES = {
    "daily": "data/futures/um/daily/klines/",
    "monthly": "data/futures/um/monthly/klines/",
}
MAX_RESPONSE = 32 * 1024 * 1024
NS = {"s":"http://s3.amazonaws.com/doc/2006-03-01/"}


def fetch(url):
    """Public read-only HTTPS; bounded attempts, no authentication or bypass."""
    from urllib.error import HTTPError, URLError
    for attempt in range(3):
        try:
            with urlopen(Request(url,headers={"User-Agent":"GravityResearch/0.4"}),timeout=30) as response:
                data=response.read(MAX_RESPONSE+1)
            if len(data)>MAX_RESPONSE:
                raise ValueError("Response exceeds limit")
            return data
        except (HTTPError,URLError,TimeoutError,OSError) as exc:
            if attempt==2 or (isinstance(exc,HTTPError) and exc.code not in {408,429,500,502,503,504}):
                raise
            time.sleep(2**attempt)


def listing_pages(prefix, save, get=fetch, delimiter=None, start_after=None):
    """S3 ListObjectsV2. Never accept an incomplete pagination chain as complete."""
    params={"list-type":"2","prefix":prefix,"max-keys":"1000"}
    if delimiter is not None:
        params["delimiter"]=delimiter
    if start_after is not None:
        params["start-after"]=start_after
    tokens=set()
    for page in range(1,10001):
        url=BUCKET+"?"+urlencode(params)
        raw=get(url)
        save(page,url,raw)
        root=ET.fromstring(raw)
        if root.tag!="{"+NS["s"]+"}ListBucketResult":
            raise ValueError("Expected S3 ListBucketResult")
        if root.findtext("s:Prefix",namespaces=NS)!=prefix:
            raise ValueError("Unexpected S3 prefix")
        truncated=root.findtext("s:IsTruncated",namespaces=NS)
        if truncated not in {"true","false"}:
            raise ValueError("Missing S3 truncation flag")
        yield root
        if truncated=="false":
            return
        token=root.findtext("s:NextContinuationToken",namespaces=NS)
        if not token or token in tokens:
            raise ValueError("Missing or repeated S3 continuation token")
        tokens.add(token)
        params["continuation-token"]=token
        params.pop("start-after",None)
    raise ValueError("S3 page limit reached")


def archive_symbols(prefix, save, get=fetch):
    symbols=set()
    for root in listing_pages(prefix,save,get,delimiter="/"):
        for node in root.findall("s:CommonPrefixes/s:Prefix",NS):
            value=node.text or ""
            if not value.startswith(prefix) or not value.endswith("/"):
                raise ValueError("Unexpected archive directory")
            symbol=value[len(prefix):-1]
            if not symbol or "/" in symbol:
                raise ValueError("Unexpected archive directory depth")
            symbols.add(symbol)
    if not symbols:
        raise ValueError("Archive index returned no symbols")
    return symbols


def freshness(as_of, save, get=fetch):
    prefix=PREFIXES["daily"]+"BTCUSDT/1d/"
    start=as_of-timedelta(days=60)
    keys=[]
    for root in listing_pages(prefix,save,get,start_after=prefix+"BTCUSDT-1d-"+start.isoformat()):
        for node in root.findall("s:Contents/s:Key",NS):
            m=re.fullmatch(re.escape(prefix)+r"BTCUSDT-1d-(\d{4}-\d{2}-\d{2})\.zip",node.text or "")
            if m:
                day=date.fromisoformat(m.group(1))
                if day<as_of:
                    keys.append(day)
    latest=max(keys) if keys else None
    return {"latest_indexed_btc_daily_1d_before_as_of":latest.isoformat() if latest else None,
            "days_from_latest_to_as_of":(as_of-latest).days if latest else None,
            "recent_index_evidence":bool(latest and (as_of-latest).days<=3),
            "note":"BTC sentinel only; not a proof of index completeness for all symbols. Three days is a diagnostic tolerance."}


def exchange_symbols(raw):
    obj=json.loads(raw)
    if not isinstance(obj,dict) or not isinstance(obj.get("symbols"),list) or not obj["symbols"]:
        raise ValueError("Unexpected exchangeInfo response")
    result={}
    for row in obj["symbols"]:
        if not isinstance(row,dict) or not isinstance(row.get("symbol"),str):
            raise ValueError("Malformed exchangeInfo symbol")
        if row["symbol"] in result:
            raise ValueError("Duplicate exchangeInfo symbol")
        result[row["symbol"]]=row
    return result


def inventory_rows(daily,monthly,current,observed):
    rows=[]
    unsupported=[]
    for symbol in sorted(daily|monthly|set(current)|observed):
        meta=current.get(symbol,{})
        if not (symbol.endswith("USDT") or meta.get("quoteAsset")=="USDT" or symbol in observed):
            continue
        if not valid_usdt_symbol(symbol):
            unsupported.append(symbol)
            continue
        sources=[name for name,group in (("daily_archive",daily),("monthly_archive",monthly),
                    ("current_exchange_info",current),("observed_catalog",observed)) if symbol in group]
        rows.append({"symbol":symbol,"sources":";".join(sources),
                     "daily_archive_index":symbol in daily,"monthly_archive_index":symbol in monthly,
                     "current_exchange_info":symbol in current,"observed_catalog":symbol in observed,
                     "current_contract_type":meta.get("contractType"),
                     "current_status":meta.get("status"),
                     "current_quote_asset":meta.get("quoteAsset"),
                     "current_margin_asset":meta.get("marginAsset"),
                     "current_onboard_ms":meta.get("onboardDate"),
                     "current_delivery_ms":meta.get("deliveryDate"),
                     "current_underlying_type":meta.get("underlyingType"),
                     "historical_eligibility":"unverified"})
    return rows,unsupported


def build_inventory(catalog:Path,output:Path,as_of:date,get=fetch,progress=None):
    trades=read_catalog(catalog)
    if output.exists():
        raise ValueError("Output must be a new directory")
    output.mkdir(parents=True)
    raw_dir=output/"raw"
    raw_dir.mkdir()
    evidence=[]
    states={}
    groups={"daily":set(),"monthly":set()}
    errors={}
    def save(name):
        def write(page,url,data):
            suffix="json" if name=="exchange" else "xml"
            path=raw_dir/f"{name}-{page:04d}.{suffix}"
            path.write_bytes(data)
            evidence.append({"source":name,"url":url,"file":str(path.relative_to(output).as_posix()),
                             "sha256":sha256_file(path),
                             "retrieved_at":datetime.now(timezone.utc).isoformat()})
        return write
    for name,prefix in PREFIXES.items():
        try:
            groups[name]=archive_symbols(prefix,save(name),get)
            states[name]="complete_pagination"
        except (OSError,ValueError,ET.ParseError) as exc:
            states[name]="error"
            errors[name]=str(exc)
        if progress:
            progress(f"{name}: {states[name]} ({len(groups[name])} symbols)")
    current={}
    try:
        raw=get(EXCHANGE)
        save("exchange")(1,EXCHANGE,raw)
        current=exchange_symbols(raw)
        states["exchange"]="retrieved"
    except (OSError,ValueError) as exc:
        states["exchange"]="error"
        errors["exchange"]=str(exc)
    check=None
    try:
        check=freshness(as_of,save("freshness"),get)
        states["freshness"]="retrieved"
    except (OSError,ValueError,ET.ParseError) as exc:
        states["freshness"]="error"
        errors["freshness"]=str(exc)
    observed={t["symbol"] for t in trades}
    rows,unsupported=inventory_rows(groups["daily"],groups["monthly"],current,observed)
    with (output/"candidates.csv").open("x",encoding="utf-8",newline="") as handle:
        writer=csv.DictWriter(handle,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    listed=groups["daily"]|groups["monthly"]
    summary={"as_of_date":as_of.isoformat(),"retrieved_at":datetime.now(timezone.utc).isoformat(),
             "source_status":states,"source_errors":errors,
             "archive_daily_symbols_all_quotes":len(groups["daily"]),
             "archive_monthly_symbols_all_quotes":len(groups["monthly"]),
             "exchange_symbols_all_quotes":len(current),"usdt_candidates":len(rows),
             "archive_usdt_candidates":sum(r["daily_archive_index"] or r["monthly_archive_index"] for r in rows),
             "archive_usdt_not_in_current_exchange_info":sum((r["daily_archive_index"] or r["monthly_archive_index"]) and not r["current_exchange_info"] for r in rows) if states["exchange"]=="retrieved" else None,
             "observed_symbols":len(observed),"observed_not_in_archive_index":sorted(observed-listed),
             "unsupported_usdt_symbol_names":unsupported,
             "dated_contract_names":sorted(s for s in unsupported if re.fullmatch(r".+USDT_\d{6}",s)),
             "freshness":check,"catalog_sha256":sha256_file(catalog),"evidence":evidence,
             "historical_eligibility_verified":False,"research_ready":False,
             "note":"Candidate discovery at retrieval time, not point-in-time membership. Current metadata is never backdated. No candidate excluded for current status/type."}
    (output/"inventory-summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    return {k:v for k,v in summary.items() if k!="evidence"}
