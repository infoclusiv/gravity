import tempfile
import unittest
from pathlib import Path
from datetime import date
from gravity.coverage import plan,write_audit
from gravity.batch import initialize,run,status,export


def available(job):
    return {"status":"available","http_code":200,"detail":"","checked_at":"test"}


def downloaded(row,root):
    return {"result":"downloaded","detail":""}


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.plan=self.root/"plan.csv"
        self.state=self.root/"state.sqlite3"
        self.raw=self.root/"raw"
        jobs=plan([dict(symbol="BTCUSDT",opened_local="2024-01-15T10:00",
                        closed_local="2024-01-16T10:00")],0,0,"1h",date(2024,2,1))
        write_audit(jobs,self.plan)
        initialize(self.plan,self.state,self.raw)

    def test_resume_and_idempotence(self):
        first=run(self.state,"audit",2,delay=0,audit_fn=available)
        self.assertEqual(first["audit"]["pending"],7)
        initialize(self.plan,self.state,self.raw)
        second=run(self.state,"audit",delay=0,audit_fn=available)
        self.assertEqual(second["attempted_this_run"],7)
        self.assertEqual(run(self.state,"audit",delay=0,audit_fn=available)["attempted_this_run"],0)

    def test_interrupt_keeps_committed(self):
        calls=[]
        def interrupt(job):
            calls.append(job)
            if len(calls)==2:
                raise KeyboardInterrupt
            return available(job)
        with self.assertRaises(KeyboardInterrupt):
            run(self.state,"audit",delay=0,audit_fn=interrupt)
        self.assertEqual(status(self.state)["audit"]["available"],1)
        self.assertEqual(run(self.state,"audit",delay=0,audit_fn=available)["attempted_this_run"],8)

    def test_retry_errors(self):
        def fail(job):
            return {"status":"error","http_code":503,"detail":"mock","checked_at":"test"}
        run(self.state,"audit",1,delay=0,audit_fn=fail)
        run(self.state,"audit",delay=0,audit_fn=available)
        self.assertEqual(status(self.state)["unresolved_audit"],1)
        run(self.state,"audit",retry=True,delay=0,audit_fn=available)
        self.assertEqual(status(self.state)["unresolved_audit"],0)

    def test_plan_mismatch(self):
        with self.assertRaisesRegex(ValueError,"mismatch"):
            initialize(self.plan,self.state,self.root/"other")

    def test_collection_resume_export(self):
        run(self.state,"audit",delay=0,audit_fn=available)
        run(self.state,"collect",2,delay=0,collect_fn=downloaded)
        a,m=self.root/"audit.csv",self.root/"manifest.csv"
        with self.assertRaisesRegex(ValueError,"incomplete"):
            export(self.state,a,m)
        self.assertEqual(run(self.state,"collect",delay=0,collect_fn=downloaded)["attempted_this_run"],7)
        result=export(self.state,a,m)
        self.assertEqual(result["manifest_rows"],9)
        self.assertEqual(result["audit_rows"],9)

    def test_collect_retry(self):
        run(self.state,"audit",delay=0,audit_fn=available)
        def fail(row,root):
            raise OSError("mock")
        run(self.state,"collect",1,delay=0,collect_fn=fail)
        run(self.state,"collect",delay=0,collect_fn=downloaded)
        self.assertEqual(status(self.state)["collection_errors"],1)
        run(self.state,"collect",retry=True,delay=0,collect_fn=downloaded)
        self.assertEqual(status(self.state)["collection_errors"],0)


if __name__=="__main__":
    unittest.main()
