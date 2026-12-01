"""Sổ Nợ hai phía theo 4 nhóm ngành: đăng ký chọn ngành nào thì sổ nợ đổi câu chữ, câu mẫu, bảng giá, hạn trả."""
from __future__ import annotations

import calendar
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

API = "/api/v1/sono"
INDUSTRIES = ["ban_le", "an_uong", "dich_vu", "online_cod"]


class IndustrySonoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        import backend.core.database as db_mod

        db_mod.reconfigure_database(f"sqlite:///{(Path(cls._tmp.name) / 'industries.db').as_posix()}")
        from backend.main import create_app

        cls.client = TestClient(create_app())
        cls.client.__enter__()
        cls.cfg = json.loads((ROOT_DIR / "config" / "sono_industries.json").read_text(encoding="utf-8"))
        cls.tokens = {}
        for ind in INDUSTRIES:
            r = cls.client.post("/api/v1/auth/register", json={
                "email": f"chu.{ind}@test.vn", "password": "Moni@2026", "full_name": "Chủ Quán Thử",
                "merchant_name": f"Quán thử {ind}", "industry": ind})
            assert r.status_code == 201, r.text
            cls.tokens[ind] = r.json()["access_token"]

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        import backend.core.database as db_mod

        db_mod.engine.dispose()
        cls._tmp.cleanup()

    def call(self, method, path, token, expect=200, **kw):
        r = self.client.request(method, API + path, headers={"Authorization": f"Bearer {token}"}, **kw)
        self.assertEqual(r.status_code, expect, f"{method} {path}: {r.text}")
        return r.json()

    def test_01_each_industry_gets_its_own_wording_samples_and_price_book(self):
        titles = set()
        for ind in INDUSTRIES:
            tok = self.tokens[ind]
            before = self.call("GET", "/merchant/industry", tok)  # xem được cả trước khi bật
            self.assertEqual(before["code"], ind)
            self.call("GET", "/merchant/book", tok, expect=404)
            enabled = self.call("POST", "/merchant/enable", tok)
            self.assertEqual(enabled["industry"]["code"], ind)
            book = self.call("GET", "/merchant/book", tok)
            self.assertEqual(book["industry"]["samples"], self.cfg[ind]["samples"])
            titles.add(book["industry"]["title"])
            # Bảng giá khởi tạo theo ngành: câu mẫu đầu tiên so giá được ngay
            parsed = self.call("POST", "/debts/parse", tok, json={"text": self.cfg[ind]["samples"][0]})
            self.assertNotEqual(parsed["price_check"]["status"], "no_price_data", ind)
        self.assertEqual(len(titles), 4)

    def test_02_every_sample_chip_parses_without_asking_back(self):
        """Mọi câu mẫu trên màn hình phải hiểu đúng bằng bộ luật (không có mạng vẫn demo được)."""
        for ind in INDUSTRIES:
            tok = self.tokens[ind]
            self.call("POST", "/merchant/enable", tok)
            for text in self.cfg[ind]["samples"]:
                r = self.call("POST", "/debts/parse", tok, json={"text": text})
                self.assertIn(r["action"], ("ghi_no", "tru_no"), text)
                self.assertIsNotNone(r["amount_vnd"], text)
                # Tên khách không được dính tên món / dịch vụ (lỗi cũ: "chị lan gội sấy với nhuộm tóc")
                words = {w.lower() for p in self.cfg[ind]["price_book"] for w in [p["name"], *p["aliases"]]}
                self.assertFalse([w for w in words if w in r["debtor_mention"].lower()],
                                 f"tên khách dính tên món: {r['debtor_mention']!r} ({text})")
                if r["action"] == "ghi_no":
                    self.assertEqual(r["price_check"]["status"], "ok", f"{ind}: {text} -> {r['price_check']}")

    def test_03_default_due_date_follows_industry(self):
        today = date.today()
        expect = {
            "ban_le": None,
            "an_uong": today.replace(day=calendar.monthrange(today.year, today.month)[1]).isoformat(),
            "dich_vu": (today + timedelta(days=7)).isoformat(),
            "online_cod": (today + timedelta(days=15)).isoformat(),
        }
        for ind in INDUSTRIES:
            tok = self.tokens[ind]
            self.call("POST", "/merchant/enable", tok)
            debt = self.call("POST", "/debts", tok, json={"new_alias": f"Khách hạn {ind}", "amount": 50000})
            got = debt.get("debt", debt).get("due_date")
            self.assertEqual(got, expect[ind], ind)
            # Chủ quán tự nói hạn thì giữ hạn đó
            own = (today + timedelta(days=3)).isoformat()
            debt2 = self.call("POST", "/debts", tok, json={"new_alias": f"Khách hẹn {ind}", "amount": 50000, "due_date": own})
            self.assertEqual(debt2.get("debt", debt2).get("due_date"), own, ind)

    def test_04_service_remainder_lower_than_price_is_not_questioned(self):
        tok = self.tokens["dich_vu"]
        self.call("POST", "/merchant/enable", tok)
        low = self.call("POST", "/debts/parse", tok, json={"text": "Chị Lan còn thiếu hai trăm nghìn tiền gội sấy với nhuộm tóc"})
        self.assertEqual(low["price_check"]["status"], "ok")
        high = self.call("POST", "/debts/parse", tok, json={"text": "Chị Lan còn thiếu chín trăm nghìn tiền gội sấy với nhuộm tóc"})
        self.assertEqual(high["price_check"]["status"], "mismatch")  # vượt giá dịch vụ thì vẫn hỏi lại
        # Tạp hóa vẫn so giá hai chiều như cũ
        tok_bl = self.tokens["ban_le"]
        self.call("POST", "/merchant/enable", tok_bl)
        r = self.call("POST", "/debts/parse", tok_bl, json={"text": "Chị Hoa lấy hai gói mì với chai dầu, ba mươi nghìn"})
        self.assertEqual(r["price_check"]["status"], "mismatch")

    def test_05_partner_one_sided_flag_unchanged(self):
        profiles = json.loads((ROOT_DIR / "config" / "industry_profiles.json").read_text(encoding="utf-8"))
        self.assertEqual([c for c, p in profiles.items() if p["features"]["customer_debt_book"]], ["ban_le"])
        self.assertTrue(all(p["features"]["two_way_debt"] for p in profiles.values()))


if __name__ == "__main__":
    unittest.main()
