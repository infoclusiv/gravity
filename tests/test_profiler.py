import csv
import tempfile
import unittest
from pathlib import Path
from gravity.profiler import prior_features, scenario_ms, profiles
from gravity.normalize import SCHEMAS
from gravity.features import HOUR

FIXTURE=Path(__file__).resolve().parents[1]/"examples/trades.synthetic.csv"


def make_data(con, symbol, end, count):
    for i in range(count):
        t=end-(count-i)*HOUR
        close=100+i
        con.execute("INSERT INTO klines VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [symbol,t,t+HOUR,"test","hash",i+1,"1h",t+HOUR-1,close,close,close,close,1,close,1,.5,close/2])


class ProfilerTests(unittest.TestCase):
    def test_offset(self):
        self.assertEqual(scenario_ms("2024-01-15T10:00","-05:00")-
                         scenario_ms("2024-01-15T10:00","+00:00"),5*HOUR)

    def test_invalid_offset(self):
        with self.assertRaises(ValueError):
            scenario_ms("2024-01-15T10:00","+14:30")

    def test_strict_prior(self):
        import duckdb
        with duckdb.connect() as c:
            c.execute("CREATE TABLE klines ("+SCHEMAS["klines"]+")")
            make_data(c,"BTCUSDT",5*HOUR,4)
            state,row,age=prior_features(c,"BTCUSDT",5*HOUR)
            self.assertEqual(state,"fresh")
            self.assertEqual(row["as_of_ms"],4*HOUR)
            self.assertEqual(row["close"],102)
            self.assertEqual(age,HOUR)

    def test_stale_and_missing(self):
        import duckdb
        with duckdb.connect() as c:
            c.execute("CREATE TABLE klines ("+SCHEMAS["klines"]+")")
            make_data(c,"BTCUSDT",5*HOUR,4)
            self.assertEqual(prior_features(c,"BTCUSDT",8*HOUR)[0],"stale")
            self.assertEqual(prior_features(c,"ETHUSDT",8*HOUR)[0],"missing")

    def test_profiles_integration(self):
        import duckdb
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"market.db"
            out=Path(tmp)/"profiles"
            start=scenario_ms("2024-01-15T10:00","+00:00")
            with duckdb.connect(str(db)) as c:
                for name,schema in SCHEMAS.items():
                    c.execute(f'CREATE TABLE "{name}" ({schema})')
                make_data(c,"BTCUSDT",start,30)
                c.execute('INSERT INTO "fundingRate" VALUES (?,?,?,?,?,?,?,?)',
                          ["BTCUSDT",start+HOUR,None,"test","hash",1,1,-.001])
            summary=profiles(db,FIXTURE,out,["+00:00","-05:00"])
            self.assertEqual(summary["scenario_rows"],4)
            self.assertEqual(summary["snapshot_status"],{"fresh":1,"stale":1,"missing":2})
            with (out/"entry-features.csv").open() as h:
                rows=list(csv.DictReader(h))
            self.assertNotIn("reported_realized_pnl_usd",rows[0])
            self.assertEqual(float(rows[0]["btc_difference_24h_pp"]),0)
            self.assertEqual(rows[1]["close"],"")
            with (out/"observed-outcomes.csv").open() as h:
                outcomes=list(csv.DictReader(h))
            self.assertEqual(float(outcomes[0]["funding_net_constant_notional_fraction"]),-.001)
            self.assertEqual(outcomes[2]["funding_status"],"not_applicable")
            with self.assertRaises(ValueError):
                profiles(db,FIXTURE,out,["+00:00"])


if __name__=="__main__":
    unittest.main()
