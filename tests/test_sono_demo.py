"""Phiên demo riêng, vai nhân viên, thu câu nói cho bộ đo."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

API = "/api/v1/sono"


class DemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["SONO_COLLECT_KEY"] = "thu-thu-123"
        cls._tmp = tempfile.TemporaryDirectory()
        import backend.core.database as db_mod

        db_mod.reconfigure_database(f"sqlite:///{(Path(cls._tmp.name) / 'demo.db').as_posix()}")
        from backend.main import create_app

        cls.client = TestClient(create_app())
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        import backend.core.database as db_mod

        db_mod.engine.dispose()
        cls._tmp.cleanup()

    def call(self, method, path, token=None, expect=200, **kw):
        h = kw.pop("headers", {})
        if token:
            h["Authorization"] = f"Bearer {token}"
        r = self.client.request(method, API + path, headers=h, **kw)
        if expect is not None:
            self.assertEqual(r.status_code, expect, f"{method} {path}: {r.text}")
        return r.json()

    def test_10_sessions_are_isolated(self):
        a = self.call("POST", "/demo/sessions")
        b = self.call("POST", "/demo/sessions")
        self.assertNotEqual(a["merchant_id"], b["merchant_id"])
        ta, tb = a["accounts"]["owner"]["token"], b["accounts"]["owner"]["token"]
        # Mỗi phiên có đủ dữ liệu mẫu, tính theo hôm nay
        book_a = self.call("GET", "/merchant/book", ta)
        self.assertEqual(len(book_a["relationships"]), 3)
        # Phiên A thao tác không ảnh hưởng phiên B
        rel_a = book_a["relationships"][1]["relationship_id"]
        self.call("POST", "/debts", ta, json={"relationship_id": rel_a, "amount": 30000})
        self.assertEqual(len(self.call("GET", "/merchant/book", tb)["relationships"][1]["debts"]), 1)
        debt_a = book_a["relationships"][0]["debts"][0]["id"]
        self.call("POST", f"/debts/{debt_a}/cash-received", tb, expect=404, json={"amount": 1000})
        # Khách của phiên A chỉ thấy quán của phiên A
        shops = self.call("GET", "/shops", a["accounts"]["hoa"]["token"])
        self.assertEqual([s["merchant_id"] for s in shops], [a["merchant_id"]])
        # Khách dùng chung (tài khoản cố định) không thấy quán demo
        hoa = self.client.post("/api/v1/auth/login", json={"email": "hoa@sono.vn", "password": "Moni@2026"}).json()
        ids = [s["merchant_id"] for s in self.call("GET", "/shops", hoa["access_token"])]
        self.assertNotIn(a["merchant_id"], ids)

    def test_20_rate_limit(self):
        for _ in range(12):
            r = self.client.post(API + "/demo/sessions")
            if r.status_code == 429:
                break
        self.assertEqual(r.status_code, 429)

    def test_30_staff_records_but_cannot_settle(self):
        from backend.core.database import SessionLocal
        from backend.models.sono import SnDemoSession

        db = SessionLocal()
        try:  # dùng lại một phiên đã tạo (tránh giới hạn tần suất)
            import json as _j

            sess = db.query(SnDemoSession).first()
            emails = _j.loads(sess.accounts)
        finally:
            db.close()
        from backend.core.security import create_access_token
        from backend.models.entities import User

        db = SessionLocal()
        try:
            staff = db.query(User).filter(User.email == emails["staff"]).one()
            tok = create_access_token(staff.email, staff.role, staff.merchant_id)
        finally:
            db.close()
        book = self.call("GET", "/merchant/book", tok)
        rel = book["relationships"][0]["relationship_id"]
        d = self.call("POST", "/debts", tok, json={"relationship_id": rel, "amount": 30000})["debt"]
        evs = self.call("GET", f"/relationships/{rel}/events", None, expect=401)
        for path, body in [(f"/debts/{d['id']}/cash-received", {"amount": 1000}),
                           (f"/debts/{d['id']}/forgive", {"password": "x"}),
                           (f"/debts/{d['id']}/amend", {"amount": 1000}),
                           (f"/debts/{d['id']}/remind", None)]:
            self.call("POST", path, tok, expect=403, json=body)
        self.call("GET", "/merchant/capital-offer", tok, expect=403)
        # Nhật ký ghi rõ nhân viên nào ghi
        from backend.models.sono import SnDebtEvent

        db = SessionLocal()
        try:
            ev = db.query(SnDebtEvent).filter(SnDebtEvent.debt_id == d["id"], SnDebtEvent.type == "debt.created").one()
            self.assertEqual(ev.actor, f"staff:{staff.id}")
        finally:
            db.close()

    def test_40_samples(self):
        cons = self.call("GET", "/samples/consent")
        body = {"speaker_code": "N01", "region": "nam", "noisy": True, "heard_text": "chị hoa lấy hai gói mì tám lăm nghìn",
                "true_text": "Chị Hoa lấy hai gói mì, tám lăm nghìn", "expected_action": "ghi_no",
                "expected_debtor": "chị Hoa", "expected_amount": 85000, "consent": True,
                "consent_version": cons["version"], "client_id": "abc1"}
        self.call("POST", "/samples", expect=403, json=body)
        self.call("POST", "/samples", headers={"X-Collect-Key": "sai"}, expect=403, json=body)
        self.call("POST", "/samples", headers={"X-Collect-Key": "thu-thu-123"}, expect=422, json={**body, "consent": False})
        self.call("POST", "/samples", headers={"X-Collect-Key": "thu-thu-123"}, json=body)
        dup = self.call("POST", "/samples", headers={"X-Collect-Key": "thu-thu-123"}, json=body)
        self.assertTrue(dup["duplicate"])
        out = self.call("GET", "/samples/export", headers={"X-Collect-Key": "thu-thu-123"})
        self.assertEqual(len(out["cases"]), 1)
        self.assertEqual(out["cases"][0]["text"], body["heard_text"])
        self.assertEqual(out["cases"][0]["amount"], 85000)


if __name__ == "__main__":
    unittest.main()
