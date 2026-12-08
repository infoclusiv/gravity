import csv
import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path

from gravity.collector import RESULT_FIELDS
from gravity.coverage import BASE
from gravity.normalize import KLINES, METRICS, FUNDING, normalize, parse_record, utc_ms

START = utc_ms("2024-01-14")
REL = "daily/klines/BTCUSDT/1h/BTCUSDT-1h-2024-01-14.zip"
ROW = dict(symbol="BTCUSDT",dataset="klines",partition="daily",period="2024-01-14",
           url=f"{BASE}/{REL}",sha256="0"*64)
VALUES = [str(START),"100","110","90","105","10",str(START+3599999),"1000","5","4","400","0"]


class NormalizeTests(unittest.TestCase):
    def test_candle_availability(self):
        item = parse_record(ROW,VALUES,2,"1h")
        self.assertEqual(item[1:3],(START,START+3600000))

    def test_invalid_ohlc(self):
        invalid = VALUES.copy()
        invalid[2]="95"
        with self.assertRaisesRegex(ValueError,"OHLC"):
            parse_record(ROW,invalid,2,"1h")

    def test_metrics_uncertainty(self):
        row=ROW | {"dataset":"metrics"}
        item=parse_record(row,["2024-01-14 00:00:00","BTCUSDT","100","200","1","1","","1"],2,None)
        self.assertIsNone(item[2])
        self.assertIsNone(item[-2])

    def test_funding_uncertainty(self):
        row=ROW | {"dataset":"fundingRate","partition":"monthly","period":"2024-01"}
        item=parse_record(row,[str(START+1),"8","-0.0001"],2,None)
        self.assertIsNone(item[2])
        self.assertEqual(item[-1],-0.0001)

    def test_end_to_end(self):
        import duckdb
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/REL
            path.parent.mkdir(parents=True)
            member=path.with_suffix(".csv").name
            values2=VALUES.copy()
            values2[0]=str(START+7200000)
            values2[6]=str(START+10799999)
            with zipfile.ZipFile(path,"w") as z:
                z.writestr(member,",".join(KLINES)+"\n"+",".join(VALUES)+"\n"+",".join(values2)+"\n")
            row=ROW | {"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"result":"downloaded",
                       "local_path":REL,"csv_member":member}
            manifest=root/"manifest.csv"
            with manifest.open("w",newline="") as f:
                w=csv.DictWriter(f,fieldnames=RESULT_FIELDS)
                w.writeheader()
                w.writerow(row)
            out=root/"out"
            report=normalize(manifest,root,out)
            self.assertEqual(report["errors"],0)
            self.assertEqual(report["quality"]["klines"]["rows"],2)
            self.assertEqual(report["quality"]["klines"]["internal_missing_candles"],1)
            self.assertFalse(report["research_ready"])
            self.assertTrue((out/"klines.parquet").exists())
            with duckdb.connect(str(out/"gravity.duckdb"),read_only=True) as con:
                self.assertEqual(con.execute("SELECT count(*) FROM klines").fetchone()[0],2)

    def test_outside_partition(self):
        invalid=VALUES.copy()
        invalid[0]=str(START+86400000)
        invalid[6]=str(START+86400000+3599999)
        with self.assertRaisesRegex(ValueError,"outside"):
            parse_record(ROW,invalid,2,"1h")


if __name__ == "__main__":
    unittest.main()
