"""Vai khách của app chính (user@momo.vn) dùng Sổ Nợ hai phía với quán thật của partner (Gia Hưng)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

API = "/api/v1/sono"


class ConsumerAppSonoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        import backend.core.database as db_mod

        db_mod.reconfigure_database(f"sqlite:///{(Path(cls._tmp.name) / 'consumer.db').as_posix()}")
        from backend.main import create_app

        cls.client = TestClient(create_app())
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        import backend.core.database as db_mod

        db_mod.engine.dispose()
        cls._tmp.cleanup()

    def token(self, email, password="Moni@2026"):
        r = self.client.post("/api/v1/auth/login", json={"email": email, "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["access_token"]

    def call(self, method, path, token, expect=200, **kw):
        r = self.client.request(method, API + path, headers={"Authorization": f"Bearer {token}"}, **kw)
        self.assertEqual(r.status_code, expect, f"{method} {path}: {r.text}")
        return r.json()

    def balance(self, token):
        r = self.client.get("/api/v1/consumer/home", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["user"]["personal_balance"]

    def test_consumer_links_confirms_and_pays_old_debt_by_qr(self):
        owner, hanh = self.token("taphoa@giahung.vn"), self.token("user@momo.vn")
        staff = self.token("staff@moc.vn")

        # Khách thường có ví Sổ Nợ ngay lần đầu mở, chưa có sổ nào; nhân viên/chủ quán thì không
        me = self.call("GET", "/me/debts", hanh)
        self.assertTrue(me["wallet_id"].startswith("CW-U"))
        self.assertEqual(me["books"], [])
        self.assertEqual(self.call("GET", "/me/debts", hanh)["wallet_id"], me["wallet_id"])  # không tạo ví thứ hai
        self.call("GET", "/me/debts", staff, expect=403)

        # Quán của partner bật Sổ Nợ, ghi nợ một phía, đưa mã liên kết ở quầy
        self.call("POST", "/merchant/enable", owner)
        self.assertIn("taphoa_giahung", [s["merchant_id"] for s in self.call("GET", "/shops", hanh)])
        self.call("POST", "/debts", owner, json={"new_alias": "Cô Hạnh tầng 2", "amount": 85000})
        rel_id = self.call("GET", "/merchant/book", owner)["relationships"][0]["relationship_id"]
        code = self.call("POST", f"/relationships/{rel_id}/link-code", owner)["code"]

        version = self.call("GET", "/consents/wording", hanh)["link_ledger"]["version"]
        self.call("POST", "/me/links", hanh, json={"code": code, "agree": False, "wording_version": version}, expect=422)
        self.call("POST", "/me/links", hanh, json={"code": code, "agree": True, "wording_version": version})
        debt = self.call("GET", "/me/debts", hanh)["books"][0]["debts"][0]
        self.assertEqual(debt["status"], "pending_confirm")
        self.call("POST", f"/debts/{debt['id']}/confirm", hanh)

        # Quét QR mua 20k, trả luôn 85k nợ cũ: trừ ví cá nhân, sổ về 0
        before = self.balance(hanh)
        quote = self.call("POST", "/checkout/quote", hanh, json={"merchant_id": "taphoa_giahung", "purchase_amount": 20000})
        allocs = quote["suggestion"]["debt_allocations"]
        self.assertEqual(sum(a["amount"] for a in allocs), 85000)
        self.call("POST", "/sim/payments", hanh, json={"merchant_id": "taphoa_giahung", "purchase_amount": 20000,
                                                         "debt_allocations": allocs, "amount": 105000})
        self.assertEqual(self.balance(hanh), before - 105000)
        self.assertEqual(self.call("GET", "/me/debts", hanh)["books"][0]["debts"][0]["status"], "settled")


if __name__ == "__main__":
    unittest.main()
