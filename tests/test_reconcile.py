import unittest
from datetime import date
from gravity.coverage import plan
from gravity.reconcile import summarize_file
from gravity.normalize import bounds

JOB=next(j for j in plan([dict(symbol="BTCUSDT",opened_local="2024-01-15T10:00",
                  closed_local="2024-01-15T11:00")],0,0,"1h",date(2024,2,1)) if j.dataset=="klines")
SPEC=dict(symbol=JOB.symbol,dataset=JOB.dataset,period=JOB.period,partition=JOB.partition,url=JOB.url)
DAY=bounds(SPEC)[0]//86400000
A={"status":"available"}
C={"result":"downloaded","sha256":"test"}


class ReconcileTests(unittest.TestCase):
    def test_complete(self):
        r=summarize_file(SPEC,A,C,[("test","BTCUSDT","1h",DAY,24,24,0)])
        self.assertEqual(r["status"],"grid_complete")
        self.assertEqual(r["missing_grid_rows"],0)

    def test_missing_at_boundary(self):
        r=summarize_file(SPEC,A,C,[("test","BTCUSDT","1h",DAY,23,23,0)])
        self.assertEqual(r["status"],"grid_anomaly")
        self.assertEqual(r["missing_grid_rows"],1)

    def test_offgrid_and_duplicate(self):
        r=summarize_file(SPEC,A,C,[("test","BTCUSDT","1h",DAY,25,24,1)])
        self.assertEqual(r["duplicate_rows"],1)
        self.assertEqual(r["missing_grid_rows"],1)

    def test_unavailable(self):
        r=summarize_file(SPEC,{"status":"not_found"},None,[])
        self.assertEqual(r["status"],"audit_not_found")
        self.assertEqual(r["missing_grid_rows"],24)

    def test_wrong_hash(self):
        r=summarize_file(SPEC,A,C,[("bad","BTCUSDT","1h",DAY,24,24,0)])
        self.assertEqual(r["status"],"provenance_mismatch")

    def test_missing_normalization(self):
        self.assertEqual(summarize_file(SPEC,A,C,[])["status"],"normalization_missing")


if __name__=="__main__":
    unittest.main()
