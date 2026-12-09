import unittest
from datetime import date
from dataclasses import asdict
from gravity.symbols import valid_usdt_symbol
from gravity.universe_plan import needed_days,daily_jobs
from gravity.collector import archive_path
from gravity.normalize import bounds
from gravity.reconcile import summarize_file


class UniversePlanTests(unittest.TestCase):
    def test_safe_names(self):
        for name in ("AUSDT","4USDT","测试USDT","BTCUSDT"):
            self.assertTrue(valid_usdt_symbol(name))
        for name in ("USDT","../AUSDT","BTCUSDT_261225","aUSDT","A%USDT"):
            self.assertFalse(valid_usdt_symbol(name))

    def test_monthly_unicode_path(self):
        job=daily_jobs(["测试USDT"],{date(2026,11,1)},date(2026,12,8))[0]
        self.assertIn("%E6",job.url)
        self.assertEqual(archive_path(asdict(job)).as_posix(),
                         "monthly/klines/测试USDT/1d/测试USDT-1d-2026-11.zip")

    def test_current_month_daily(self):
        days={date(2026,11,1),date(2026,11,2),date(2026,12,1),date(2026,12,8)}
        jobs=daily_jobs(["BTCUSDT"],days,date(2026,12,8))
        self.assertEqual({(j.partition,j.period) for j in jobs},
                         {("monthly","2026-11"),("daily","2026-12-01")})

    def test_strict_midnight(self):
        days=needed_days([{"opened_local":"2026-12-06T00:00"}],["+00:00"],date(2026,12,8))
        self.assertEqual(max(days),date(2026,12,4))
        self.assertEqual(len(days),31)

    def test_monthly_reconcile(self):
        spec=asdict(daily_jobs(["BTCUSDT"],{date(2026,11,1)},date(2026,12,8))[0])
        start,end=bounds(spec)
        groups=[("hash","BTCUSDT","1d",d,1,1,0) for d in range(start//86400000,end//86400000)]
        r=summarize_file(spec,{"status":"available"},{"result":"downloaded","sha256":"hash"},groups)
        self.assertEqual(r["status"],"grid_complete")
        self.assertEqual(r["distinct_in_grid"],30)

    def test_foreign_encoded_url(self):
        spec=asdict(daily_jobs(["测试USDT"],{date(2026,11,1)},date(2026,12,8))[0])
        with self.assertRaises(ValueError):
            archive_path(spec|{"url":spec["url"].replace("%E6","%e6")})


if __name__=="__main__":
    unittest.main()
