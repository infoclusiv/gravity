import csv
import tempfile
import unittest
from pathlib import Path
from datetime import date
from urllib.parse import parse_qs,urlparse
from gravity.batch import initialize,status,run
from gravity.coverage import write_audit
from gravity.index_audit import group_specs,listed_keys,run_index,index_status
from gravity.universe_plan import daily_jobs


def page(prefix,keys,truncated=False,token=None):
    return (f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
            f'<Prefix>{prefix}</Prefix><IsTruncated>{str(truncated).lower()}</IsTruncated>'
            + (f'<NextContinuationToken>{token}</NextContinuationToken>' if token else "")
            + "".join(f"<Contents><Key>{k}</Key></Contents>" for k in keys)
            + "</ListBucketResult>").encode()


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.state=self.root/"batch.sqlite3"
        self.plan=self.root/"plan.csv"
        jobs=daily_jobs(["BTCUSDT","AUSDT"],{date(2026,10,1),date(2026,11,1),date(2026,12,1)},date(2026,12,8))
        write_audit(jobs,self.plan)
        initialize(self.plan,self.state,self.root/"raw")

    def get(self,url):
        p=parse_qs(urlparse(url).query)["prefix"][0]
        symbol=p.split("/")[-3]
        period="2026-11" if "/monthly/" in p else "2026-12-01"
        return page(p,[p+symbol+"-1d-"+period+".zip"])

    def test_positive_only_and_resume(self):
        first=run_index(self.state,limit=1,delay=0,get=self.get)
        self.assertEqual(first["groups_attempted_this_run"],1)
        self.assertEqual(first["positive_audits_this_run"],1)
        second=run_index(self.state,delay=0,get=self.get)
        self.assertEqual(second["groups_attempted_this_run"],3)
        self.assertEqual(second["positive_index_audits"],4)
        self.assertEqual(second["pending_individual_audits"],2)
        self.assertEqual(second["listing_pages_saved"],4)
        self.assertEqual(run_index(self.state,delay=0,get=self.get)["groups_attempted_this_run"],0)

    def test_index_then_individual(self):
        run_index(self.state,delay=0,get=self.get)
        result=run(self.state,"audit",delay=0,audit_fn=lambda job:{
            "status":"not_found","http_code":404,"detail":"missing","checked_at":"test"})
        self.assertEqual(result["attempted_this_run"],2)
        self.assertEqual(result["audit"],{"available":4,"not_found":2})

    def test_error_keeps_pending(self):
        def fail(url):
            raise OSError("offline")
        result=run_index(self.state,limit=1,delay=0,get=fail)
        self.assertEqual(result["pending_individual_audits"],6)
        self.assertEqual(result["groups"],{"error":1})
        result=run_index(self.state,delay=0,get=self.get,retry=True)
        self.assertEqual(result["groups"],{"complete":4})

    def test_partial_page_never_seeds(self):
        p="data/futures/um/monthly/klines/BTCUSDT/1d/"
        key=p+"BTCUSDT-1d-2026-11.zip"
        def get(url):
            q=parse_qs(urlparse(url).query)
            if "continuation-token" in q:
                raise OSError("second page failed")
            return page(p,[key],True,"next")
        with self.assertRaises(OSError):
            listed_keys(p,[key],lambda *a:None,get)

    def test_zip_not_checksum(self):
        p="data/futures/um/monthly/klines/BTCUSDT/1d/"
        key=p+"BTCUSDT-1d-2026-11.zip"
        self.assertEqual(listed_keys(p,[key],lambda *a:None,
            lambda url:page(p,[key+".CHECKSUM"])),set())


if __name__=="__main__":
    unittest.main()
