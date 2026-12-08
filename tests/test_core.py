import tempfile
import unittest
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from gravity.catalog import read_catalog, summarize
from gravity.coverage import plan, probe, write_audit

FIXTURE = Path(__file__).resolve().parents[1] / "examples/trades.synthetic.csv"


class CoreTests(unittest.TestCase):
    def test_catalog(self):
        rows = read_catalog(FIXTURE)
        self.assertEqual(summarize(rows)["observations"], 2)
        self.assertEqual(summarize(rows)["timezone_unknown"], 2)

    def test_duplicate(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "bad.csv"
            lines = FIXTURE.read_text().splitlines()
            p.write_text("\n".join(lines + [lines[1]]) + "\n")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                read_catalog(p)

    def test_plan(self):
        rows = read_catalog(FIXTURE)[:1]
        jobs = plan(rows+rows, 0, 0, "1h", date(2024, 2, 1))
        self.assertEqual(len(jobs), 9)
        self.assertTrue(any(j.url.endswith("BTCUSDT-fundingRate-2024-01.zip") for j in jobs))
        self.assertTrue(any(j.url.endswith("BTCUSDT-1h-2024-01-14.zip") for j in jobs))
        self.assertTrue(any(j.url.endswith("BTCUSDT-metrics-2024-01-17.zip") for j in jobs))

    def test_no_current_month_funding(self):
        jobs = plan(read_catalog(FIXTURE), 0, 0, "1h", date(2024, 1, 18))
        self.assertFalse(any(j.dataset == "fundingRate" for j in jobs))
        self.assertFalse(any(j.period == "2024-01-18" for j in jobs))

    def test_statuses(self):
        job = plan(read_catalog(FIXTURE)[:1], 0, 0, "1h", date(2024, 2, 1))[0]
        def failing(code):
            def run(*args, **kwargs):
                raise HTTPError(job.url, code, "mock", {}, None)
            return run
        self.assertEqual(probe(job, opener=failing(404))["status"], "not_found")
        self.assertEqual(probe(job, opener=failing(403))["status"], "forbidden")
        self.assertEqual(probe(job, opener=failing(429), sleeper=lambda _: None)["status"], "error")
        def offline(*args, **kwargs):
            raise URLError("offline")
        self.assertEqual(probe(job, opener=offline, sleeper=lambda _: None)["status"], "error")

    def test_dry_run(self):
        jobs = plan(read_catalog(FIXTURE)[:1], 0, 0, "1h", date(2024, 2, 1))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "out.csv"
            self.assertEqual(write_audit(jobs, path), {"planned": 9})
            self.assertEqual(len(path.read_text().splitlines()), 10)


if __name__ == "__main__":
    unittest.main()
