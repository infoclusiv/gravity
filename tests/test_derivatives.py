import unittest
import tempfile
from pathlib import Path
from gravity.derivatives import funding_summary, metric_window, HOUR, METRIC_STEP, derivatives_report, utc_ms
from gravity.normalize import SCHEMAS

FIXTURE=Path(__file__).resolve().parents[1]/"examples/trades.synthetic.csv"


class DerivativeTests(unittest.TestCase):
    def test_funding_sign_and_bounds(self):
        rows=[(0,1,.1),(HOUR,1,.01),(2*HOUR,1,-.02),(3*HOUR,1,.005),(4*HOUR,1,.1)]
        s=funding_summary(rows,0,4*HOUR,"short")
        self.assertEqual(s["observed_interior_settlements"],3)
        self.assertEqual(s["near_boundary_settlements_excluded"],2)
        self.assertAlmostEqual(s["hypothetical_constant_notional_net_fraction"],-.005)
        self.assertAlmostEqual(s["hypothetical_constant_notional_received_fraction"],.015)
        self.assertAlmostEqual(s["hypothetical_constant_notional_paid_fraction"],.02)
        self.assertAlmostEqual(funding_summary(rows,0,4*HOUR,"long")["hypothetical_constant_notional_net_fraction"],.005)

    def test_funding_jitter_and_interval_changes(self):
        rows=[(HOUR+4,1,.01),(2*HOUR+5,1,.02),(6*HOUR+7,4,.01),(14*HOUR,4,.01)]
        result=funding_summary(rows,0,15*HOUR,"short")
        self.assertEqual(result["unexpected_internal_spacing_count"],1)
        self.assertFalse(result["actual_funding_pnl_known"])

    def test_empty_not_zero(self):
        self.assertIsNone(funding_summary([],0,HOUR,"short")["sum_market_rates"])

    def test_funding_duplicate_rejected(self):
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            funding_summary([(1,1,.1),(1,1,.2)],0,HOUR,"short")

    def test_metrics_complete_and_no_future(self):
        rows=[(t,*([float(i+1)]*6)) for i,t in enumerate(range(0,4*METRIC_STEP,METRIC_STEP))]
        result=metric_window(rows,0,3*METRIC_STEP)
        self.assertTrue(result["complete_grid"])
        self.assertEqual(result["rows"],3)
        self.assertEqual(result["values"]["sum_open_interest"]["change_fraction"],2)
        self.assertFalse(result["predictive_use_allowed"])

    def test_metric_gap(self):
        rows=[(0,*([1.]*6)),(2*METRIC_STEP,*([2.]*6))]
        result=metric_window(rows,0,3*METRIC_STEP)
        self.assertFalse(result["complete_grid"])
        self.assertIsNone(result["values"]["sum_open_interest"]["change_fraction"])

    def test_integration(self):
        import duckdb
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"market.db"
            t=utc_ms("2024-01-15T10:00:00+00:00")
            with duckdb.connect(str(db)) as c:
                for name,schema in SCHEMAS.items():
                    c.execute(f'CREATE TABLE "{name}" ({schema})')
                c.execute('INSERT INTO "fundingRate" VALUES (?,?,?,?,?,?,?,?)',
                          ["BTCUSDT",t+HOUR,None,"test","hash",1,1,.001])
                c.execute("INSERT INTO metrics VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                          ["BTCUSDT",t-METRIC_STEP,None,"test","hash",1,10,20,1,1,1,1])
            result=derivatives_report(db,FIXTURE,"synthetic-01","+00:00")
            self.assertEqual(result["funding_during_position"]["observed_interior_settlements"],1)
            self.assertEqual(result["pre_entry_metrics_by_reported_label"]["1h"]["rows"],1)
            self.assertFalse(result["research_ready"])


if __name__=="__main__":
    unittest.main()
