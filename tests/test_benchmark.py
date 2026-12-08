import csv
import tempfile
import unittest
from pathlib import Path

from gravity.benchmark import benchmark_plan, compare, timezone_scenarios
from gravity.coverage import plan, write_audit
from gravity.features import FIELDS, HOUR
from datetime import date

FIXTURE = Path(__file__).resolve().parents[1]/"examples/trades.synthetic.csv"


def make_db(path, symbol, timestamps, value):
    import duckdb
    with duckdb.connect(str(path)) as c:
        c.execute("CREATE TABLE features (symbol VARCHAR, as_of_ms BIGINT,"+
                  ",".join(f'"{f}" DOUBLE' for f in FIELDS[2:])+")")
        for t in timestamps:
            row = [symbol,t]+[value]*(len(FIELDS)-2)
            c.execute("INSERT INTO features VALUES ("+",".join("?" for _ in row)+")",row)


class BenchmarkTests(unittest.TestCase):
    def test_matched_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"audit.csv"
            jobs=plan([dict(symbol="BLURUSDT",opened_local="2024-01-15T10:00",
                            closed_local="2024-01-16T10:00")],0,0,"1h",date(2024,2,1))
            write_audit(jobs,path)
            btc=benchmark_plan(path)
            self.assertEqual(len(btc),4)
            self.assertTrue(all(j.symbol=="BTCUSDT" and j.dataset=="klines" for j in btc))
            self.assertEqual({j.period for j in btc},{j.period for j in jobs if j.dataset=="klines"})

    def test_matched_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a.db",Path(tmp)/"b.db"
            make_db(a,"TESTUSDT",[HOUR,2*HOUR],.2)
            make_db(b,"BTCUSDT",[HOUR,2*HOUR,3*HOUR],.1)
            r=compare(a,b,"TESTUSDT","BTCUSDT","1970-01-01T03:00:00+00:00")
            self.assertAlmostEqual(r["windows"]["24h"]["difference_pp"],10)
            self.assertAlmostEqual(r["windows"]["24h"]["relative_return"],1.2/1.1-1)
            self.assertEqual(r["matched_close_utc"],"1970-01-01T02:00:00+00:00")

    def test_missing_exact_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a.db",Path(tmp)/"b.db"
            make_db(a,"TESTUSDT",[2*HOUR],.2)
            make_db(b,"BTCUSDT",[HOUR],.1)
            with self.assertRaisesRegex(ValueError,"exactly one"):
                compare(a,b,"TESTUSDT","BTCUSDT","1970-01-01T03:00:00+00:00")

    def test_scenarios_no_timezone_inference(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"a.db"
            from gravity.normalize import utc_ms
            times=[utc_ms("2024-01-15T09:00:00"),utc_ms("2024-01-15T14:00:00")]
            make_db(db,"BTCUSDT",times,100)
            r=timezone_scenarios(FIXTURE,db,"BTCUSDT",["+00:00","-05:00"])
            scenarios=r["trades"][0]["scenarios"]
            self.assertEqual(len(scenarios),2)
            self.assertIsNone(r["trades"][0]["catalog_timezone"])
            self.assertNotEqual(scenarios[0]["matched_close_utc"],scenarios[1]["matched_close_utc"])


if __name__=="__main__":
    unittest.main()
