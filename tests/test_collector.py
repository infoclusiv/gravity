import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from gravity.collector import archive_path, collect_one, collect, read_audit
from gravity.coverage import BASE

REL = "daily/klines/BTCUSDT/1h/BTCUSDT-1h-2024-01-14.zip"
ROW = dict(symbol="BTCUSDT", dataset="klines", partition="daily",
           period="2024-01-14", url=f"{BASE}/{REL}", status="available")


def fixture(bad_hash=False, bad_member=False):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("wrong.csv" if bad_member else "BTCUSDT-1h-2024-01-14.csv",
                         "open_time,open\n1705190400000,100\n")
    data = buffer.getvalue()
    digest = "0"*64 if bad_hash else hashlib.sha256(data).hexdigest()
    def opener(req, **kwargs):
        if req.full_url.endswith(".CHECKSUM"):
            return io.BytesIO(f"{digest}  BTCUSDT-1h-2024-01-14.zip\n".encode())
        return io.BytesIO(data)
    return opener


class CollectorTests(unittest.TestCase):
    def test_download_and_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = collect_one(ROW, root, fixture())
            self.assertEqual(result["result"], "downloaded")
            self.assertEqual(result["csv_records"], 2)
            self.assertEqual(collect_one(ROW, root, fixture())["result"], "cached")
            self.assertTrue((root / REL).is_file())

    def test_bad_checksum_leaves_no_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                collect_one(ROW, root, fixture(bad_hash=True))
            self.assertFalse((root / REL).exists())
            self.assertFalse(list(root.rglob("*.part")))

    def test_unexpected_member(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "ZIP layout"):
                collect_one(ROW, Path(tmp), fixture(bad_member=True))

    def test_reject_foreign_url(self):
        with self.assertRaises(ValueError):
            archive_path(ROW | {"url": "https://example.org/a.zip"})

    def test_manifest_error_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "manifest.csv"
            self.assertEqual(collect([ROW], root, output, 0, fixture(bad_hash=True)), {"error": 1})
            self.assertIn("checksum mismatch", output.read_text())
            with self.assertRaises(FileExistsError):
                collect([ROW], root, output, 0, fixture())

    def test_audit_dedup_and_filter(self):
        from gravity.coverage import Archive, write_audit
        import csv
        from gravity.collector import FIELDS
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.csv"
            with path.open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows([ROW, ROW, ROW | {"status": "planned"}])
            self.assertEqual(len(read_audit(path)), 1)


if __name__ == "__main__":
    unittest.main()
