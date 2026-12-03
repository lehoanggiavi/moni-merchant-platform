"""Đồng bộ doanh thu từ file POS (KiotViet/Sapo): đúng kênh, không trùng, vào Sổ Thuế."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class PosImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        import backend.core.database as db_mod

        db_mod.reconfigure_database(f"sqlite:///{(Path(cls._tmp.name) / 'pos.db').as_posix()}")
        from backend.main import create_app

        cls.client = TestClient(create_app())
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        import backend.core.database as db_mod

        db_mod.engine.dispose()
        cls._tmp.cleanup()

    def token(self, email):
        r = self.client.post("/api/v1/auth/login", json={"email": email, "password": "Moni@2026"})
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    def test_sample_import_counts_once_and_feeds_tax(self):
        h = self.token("staff@moc.vn")
        ho = self.token("owner@moc.vn")
        sample = self.client.get("/api/v1/staff/pos-import/sample", headers=h).json()["content"]
        tax0 = self.client.get("/api/v1/tax/summary", headers=ho).json()["revenue_ytd"]
        r = self.client.post("/api/v1/staff/pos-import", headers=h, json={"content": sample, "source": "KiotViet"})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["imported"], 12)
        self.assertEqual(body["total"], 1_381_000)
        self.assertEqual(body["totals"]["momo_qr"], 185000 + 78000 + 95000 + 210000)
        self.assertIn("card", body["totals"])
        again = self.client.post("/api/v1/staff/pos-import", headers=h, json={"content": sample, "source": "KiotViet"}).json()
        self.assertEqual((again["imported"], again["skipped_duplicates"]), (0, 12))
        tax1 = self.client.get("/api/v1/tax/summary", headers=ho).json()["revenue_ytd"]
        self.assertAlmostEqual(tax1 - tax0, 1_381_000, delta=1)

    def test_semicolon_csv_and_missing_amount_column(self):
        h = self.token("owner@moc.vn")
        csv_text = "Mã đơn;Ngày bán;Tổng tiền;Thanh toán\nX1;01/12/2026 10:00;50.000;Tiền mặt\nX2;01/12/2026 11:00;;Ví MoMo\n"
        r = self.client.post("/api/v1/staff/pos-import", headers=h, json={"content": csv_text}).json()
        self.assertEqual(r["imported"], 1)
        self.assertEqual(len(r["errors"]), 1)
        bad = self.client.post("/api/v1/staff/pos-import", headers=h, json={"content": "a,b\n1,2\n"})
        self.assertEqual(bad.status_code, 422)


if __name__ == "__main__":
    unittest.main()
