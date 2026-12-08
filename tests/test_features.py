import tempfile
import unittest
from pathlib import Path
from gravity.features import feature_rows, FIELDS, HOUR, snapshot, build_features
from gravity.normalize import SCHEMAS


def bars(n):
    return [(i*HOUR,(i+1)*HOUR,100+i,101+i,99+i,10+i,5+i/2) for i in range(n)]


def rows(b):
    return [dict(zip(FIELDS,x)) for x in feature_rows("TESTUSDT",b)]


class FeatureTests(unittest.TestCase):
    def test_warmup_and_return(self):
        data=rows(bars(25))
        self.assertIsNone(data[0]["return_1h"])
        self.assertAlmostEqual(data[1]["return_1h"],.01)
        self.assertIsNone(data[23]["return_24h"])
        self.assertAlmostEqual(data[24]["return_24h"],.24)
        self.assertAlmostEqual(data[24]["taker_buy_share_24h"],.5)
        self.assertEqual(data[24]["rsi_simple_14h"],100)

    def test_prefix_invariance(self):
        self.assertEqual(rows(bars(30)),rows(bars(40))[:30])

    def test_gap_resets_windows(self):
        data=rows(bars(30)[:25]+bars(30)[26:])
        self.assertIsNone(data[25]["return_1h"])
        self.assertIsNone(data[25]["return_24h"])

    def test_duplicate_rejected(self):
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            rows(bars(2)+[bars(2)[-1]])

    def test_unfinished_candle_rejected(self):
        b=list(bars(1)[0])
        b[1]=b[0]
        with self.assertRaisesRegex(ValueError,"availability"):
            rows([tuple(b)])

    def test_integration(self):
        import duckdb
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            db=root/"input.duckdb"
            with duckdb.connect(str(db)) as c:
                for name,schema in SCHEMAS.items():
                    c.execute(f'CREATE TABLE "{name}" ({schema})')
                for t,a,cl,h,l,q,b in bars(4):
                    c.execute("INSERT INTO klines VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              ["TESTUSDT",t,a,"test","hash",1,"1h",a-1,cl,h,l,cl,10,q,5,5,b])
            out=root/"output"
            result=build_features(db,out)
            self.assertEqual(result["feature_rows"],4)
            fdb=out/"features.duckdb"
            self.assertTrue((out/"features.parquet").is_file())
            s=snapshot(fdb,"TESTUSDT","1970-01-01T03:00:00+00:00")
            self.assertEqual(s["as_of_ms"],2*HOUR)
            with self.assertRaisesRegex(ValueError,"offset"):
                snapshot(fdb,"TESTUSDT","1970-01-01T03:00:00")


if __name__=="__main__":
    unittest.main()
