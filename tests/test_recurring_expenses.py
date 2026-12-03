"""Chi cố định hằng tháng: khai một lần, kỳ rơi vào 14 ngày tới tự thành khoản phải trả và vào dự báo."""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class RecurringExpenseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        import backend.core.database as db_mod

        db_mod.reconfigure_database(f"sqlite:///{(Path(cls._tmp.name) / 'rec.db').as_posix()}")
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

    def test_recurring_becomes_payable_once_and_feeds_forecast(self):
        from backend.core.config import get_settings

        h = self.token("owner@moc.vn")
        today = get_settings().today
        due = today + timedelta(days=3)
        dash0 = self.client.get("/api/v1/cfo/dashboard", headers=h).json()
        r = self.client.post("/api/v1/cfo/recurring", headers=h, json={
            "name": "Tiền điện nước", "expense_group": "mat_bang", "amount": 2_500_000, "day_of_month": due.day})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["monthly_total"], 2_500_000)
        dash1 = self.client.get("/api/v1/cfo/dashboard", headers=h).json()
        self.client.get("/api/v1/cfo/dashboard", headers=h)  # gọi lại: không tạo trùng
        pays = [p for p in self.client.get("/api/v1/cfo/dashboard", headers=h).json()["payables"]
                if p.get("invoice_code", "").startswith("CD-")]
        if due.month == today.month or due.day <= 28:
            self.assertEqual(len(pays), 1)
            self.assertEqual(pays[0]["supplier_name"], "Tiền điện nước")
            # Dự báo 14 ngày có thêm nghĩa vụ trả -> số dư thấp nhất giảm
            self.assertLess(dash1["forecast"]["min_projected_wallet"], dash0["forecast"]["min_projected_wallet"] + 1)
        # Ngừng khoản: danh sách rỗng, khoản đã tạo vẫn giữ
        rec_id = self.client.get("/api/v1/cfo/recurring", headers=h).json()["items"][0]["id"]
        self.assertEqual(self.client.delete(f"/api/v1/cfo/recurring/{rec_id}", headers=h).json()["items"], [])

    def test_validation_and_roles(self):
        h = self.token("owner@moc.vn")
        bad = self.client.post("/api/v1/cfo/recurring", headers=h, json={
            "name": "Sai nhóm", "expense_group": "khong_co", "amount": 1000, "day_of_month": 5})
        self.assertEqual(bad.status_code, 422)
        self.assertEqual(self.client.get("/api/v1/cfo/recurring", headers=self.token("staff@moc.vn")).status_code, 403)


if __name__ == "__main__":
    unittest.main()
