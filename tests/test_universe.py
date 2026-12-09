import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs,urlparse

from gravity.universe import (PREFIXES,EXCHANGE,archive_symbols,inventory_rows,
                              freshness,build_inventory)

FIXTURE=Path(__file__).resolve().parents[1]/"examples/trades.synthetic.csv"


def page(prefix,body,truncated=False,token=""):
    return (f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
            f'<Prefix>{prefix}</Prefix><IsTruncated>{str(truncated).lower()}</IsTruncated>'
            + (f'<NextContinuationToken>{token}</NextContinuationToken>' if token else "")
            +body+'</ListBucketResult>').encode()


def directory(prefix,symbol):
    return f"<CommonPrefixes><Prefix>{prefix}{symbol}/</Prefix></CommonPrefixes>"


def discard(*args):
    pass


class UniverseTests(unittest.TestCase):
    def test_pagination(self):
        p=PREFIXES["daily"]
        def get(url):
            query=parse_qs(urlparse(url).query)
            if "continuation-token" in query:
                self.assertEqual(query["continuation-token"],["second"])
                return page(p,directory(p,"OLDUSDT"))
            return page(p,directory(p,"BTCUSDT"),True,"second")
        self.assertEqual(archive_symbols(p,discard,get),{"BTCUSDT","OLDUSDT"})

    def test_repeated_token_rejected(self):
        p=PREFIXES["daily"]
        with self.assertRaisesRegex(ValueError,"repeated"):
            archive_symbols(p,discard,lambda url:page(p,directory(p,"BTCUSDT"),True,"same"))

    def test_current_status_does_not_exclude(self):
        rows,unsupported=inventory_rows({"OLDUSDT","BTCUSDT"},{"OLDUSDT","测试USDT"},
            {"BTCUSDT":{"status":"TRADING"},"NEWUSDT":{"status":"PENDING_TRADING"}},{"OBSUSDT"})
        self.assertEqual({r["symbol"] for r in rows},{"OLDUSDT","BTCUSDT","NEWUSDT","OBSUSDT","测试USDT"})
        self.assertTrue(all(r["historical_eligibility"]=="unverified" for r in rows))
        self.assertEqual(unsupported,[])

    def test_stale_sentinel(self):
        p=PREFIXES["daily"]+"BTCUSDT/1d/"
        body=f"<Contents><Key>{p}BTCUSDT-1d-2026-10-20.zip</Key></Contents>"
        r=freshness(date(2026,12,8),discard,lambda u:page(p,body))
        self.assertFalse(r["recent_index_evidence"])
        self.assertEqual(r["days_from_latest_to_as_of"],49)

    def test_inventory_partial_source(self):
        def get(url):
            if url==EXCHANGE:
                raise OSError("mock blocked")
            p=parse_qs(urlparse(url).query)["prefix"][0]
            if p.endswith("/1d/"):
                return page(p,"")
            return page(p,directory(p,"OLDUSDT"))
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"inventory"
            r=build_inventory(FIXTURE,out,date(2026,12,8),get)
            self.assertEqual(r["source_status"]["exchange"],"error")
            self.assertEqual(r["usdt_candidates"],3)
            self.assertIsNone(r["archive_usdt_not_in_current_exchange_info"])
            self.assertFalse(r["research_ready"])
            with (out/"candidates.csv").open(encoding="utf-8") as h:
                self.assertEqual(len(list(csv.DictReader(h))),3)
            data=json.loads((out/"inventory-summary.json").read_text())
            self.assertEqual(len(data["evidence"]),3)


if __name__=="__main__":
    unittest.main()
