"""Sổ Thuế 2026: mỗi khoản doanh thu tính một lần, lúc tiền về; cọc/vay/hoàn cọc không tính; số liệu truy được nguồn."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class TaxBookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        import backend.core.database as db_mod

        db_mod.reconfigure_database(f"sqlite:///{(Path(cls._tmp.name) / 'tax.db').as_posix()}")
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
        self.assertEqual(r.status_code, 200, r.text)
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    def summary(self, h):
        r = self.client.get("/api/v1/tax/summary", headers=h)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def add_entry(self, merchant_id, **kw):
        import backend.core.database as db_mod
        from backend.core.config import get_settings
        from backend.models.entities import LedgerEntry

        db = db_mod.SessionLocal()
        try:
            base = dict(merchant_id=merchant_id, entry_date=get_settings().today.isoformat(), channel="momo_qr",
                        counterparty="Thử", note="test")
            db.add(LedgerEntry(**{**base, **kw}))
            db.commit()
        finally:
            db.close()

    def test_01_credit_sale_counted_once_when_paid(self):
        """Bán chịu 85k: chưa có doanh thu. Khách trả 85k: doanh thu tăng đúng 85k (không tính hai lần)."""
        h = self.token("taphoa@giahung.vn")
        before = self.summary(h)["revenue"]["net"]
        r = self.client.post("/api/v1/cfo/customer-debts", headers=h,
                             json={"customer_name": "Chị Thuế Thử", "amount": 85000})
        self.assertEqual(r.status_code, 201, r.text)
        debt_id = r.json()["debt_id"]
        self.assertEqual(self.summary(h)["revenue"]["net"], before)  # bán chịu chưa phải doanh thu
        r = self.client.post(f"/api/v1/cfo/customer-debts/{debt_id}/collect", headers=h, json={"payment_method": "momo_qr"})
        self.assertEqual(r.status_code, 200, r.text)
        s = self.summary(h)
        self.assertEqual(s["revenue"]["net"], before + 85000)
        src = {x["code"]: x for x in s["revenue"]["sources"]}
        self.assertIn("debt_collection", src)
        self.assertTrue(any(e["amount"] == 85000 for e in src["debt_collection"]["entries"]))  # truy được bút gốc

    def test_02_deposit_loan_excluded_refunds_handled(self):
        h = self.token("spa@anyen.vn")
        before = self.summary(h)["revenue"]
        self.add_entry("spa_anyen", direction="in", amount=500000, flow_type="customer_deposit", category="escrow_deposit")
        self.add_entry("spa_anyen", direction="in", amount=3000000, flow_type="loan_in", category="vay_nhanh")
        self.add_entry("spa_anyen", direction="out", amount=200000, flow_type="refund", category="deposit_refund", is_refund=True)
        mid = self.summary(h)["revenue"]
        self.assertEqual(mid["net"], before["net"])  # cọc, vay, hoàn cọc không đổi doanh thu
        excl = {x["code"]: x["amount"] for x in mid["excluded"]}
        self.assertEqual(excl.get("customer_deposit", 0) - {x["code"]: x["amount"] for x in before["excluded"]}.get("customer_deposit", 0), 500000)
        self.assertIn("loan_in", excl)
        # Làm xong dịch vụ: cọc thành doanh thu; hoàn tiền bán hàng thì trừ
        self.add_entry("spa_anyen", direction="in", amount=500000, flow_type="sales_rev", category="service_completed")
        self.add_entry("spa_anyen", direction="out", amount=100000, flow_type="refund", category="pos_refund", is_refund=True)
        after = self.summary(h)["revenue"]
        self.assertEqual(after["net"], before["net"] + 500000 - 100000)

    def test_03_cod_uses_gross_and_cash_expense_alert(self):
        import backend.core.database as db_mod
        from backend.core.config import get_settings
        from backend.models.entities import CodBatch

        h = self.token("online@linhcod.vn")
        before = self.summary(h)
        today = get_settings().today.isoformat()
        db = db_mod.SessionLocal()
        try:
            db.add(CodBatch(merchant_id="shop_linhcod", platform_name="Sàn Thử", order_count=10, gross_amount=2_000_000,
                            fee_amount=200_000, net_amount=1_800_000, expected_date=today, status="settled",
                            settled_date=today))
            db.commit()
        finally:
            db.close()
        # Ví chỉ nhận net 1,8tr nhưng doanh thu tính thuế là gộp 2tr (phí sàn là chi phí)
        self.add_entry("shop_linhcod", direction="in", amount=1_800_000, flow_type="sales_rev", category="cod_settlement")
        self.add_entry("shop_linhcod", direction="out", amount=6_000_000, flow_type="cogs", category="nhap_hang", channel="cash")
        s = self.summary(h)
        self.assertEqual(s["revenue"]["net"], before["revenue"]["net"] + 2_000_000)
        self.assertEqual(len(s["cash_expense_alerts"]), len(before["cash_expense_alerts"]) + 1)

    def test_04_projection_threshold_and_tax_estimate(self):
        from backend.services.tax_service import estimate_tax, load_config

        cfg = load_config()
        rates = {"vat_rate": 0.01, "pit_rate": 0.005}
        self.assertFalse(estimate_tax(900_000_000, cfg, rates)["applies"])
        est = estimate_tax(1_500_000_000, cfg, rates)  # cách tính theo config, verified=false
        self.assertTrue(est["applies"])
        self.assertEqual(est["vat"], 15_000_000)
        self.assertEqual(est["pit"], 2_500_000)
        self.assertFalse(est["method"]["verified"])
        s = self.summary(self.token("owner@moc.vn"))
        p = s["projection"]
        self.assertEqual(p["method"], "calendar_run_rate_90d")  # chưa tự khai các tháng trước
        self.assertEqual(p["missing_months"], list(range(1, 11)))
        self.assertAlmostEqual(p["annual_estimate"], p["daily_run_rate"] * 365, delta=365)
        self.assertEqual(s["industry"]["code"], "an_uong")

    def test_05_filing_draft_and_shield_uses_same_number(self):
        h = self.token("owner@moc.vn")
        s = self.summary(h)
        r = self.client.post("/api/v1/tax/filings", headers=h, json={"period": str(s["year"])})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["status"], "draft")
        self.assertEqual(r.json()["declared_revenue"], s["revenue"]["net"])
        self.assertEqual(self.client.post("/api/v1/tax/filings", headers=h, json={"period": "2026-Q9"}).status_code, 422)
        q = self.client.post("/api/v1/tax/filings", headers=h, json={"period": f"{s['year']}-Q4"})
        self.assertEqual(q.status_code, 201, q.text)
        self.assertEqual(len(self.client.get("/api/v1/tax/filings", headers=h).json()), 2)
        # Nhân viên không xem được Sổ Thuế
        self.assertEqual(self.client.get("/api/v1/tax/summary", headers=self.token("staff@moc.vn")).status_code, 403)
        # Khiên tin nhắn đọc cùng con số với Sổ Thuế
        import backend.core.database as db_mod
        from backend.models.entities import Merchant
        from backend.services import safety_service

        db = db_mod.SessionLocal()
        try:
            m = db.query(Merchant).filter(Merchant.id == "cafe_moc").first()
            facts, meta = safety_service._build_merchant_context_facts(db, m)
            self.assertEqual(meta["annualized_revenue_est"], self.summary(h)["projection"]["annual_estimate"])
            self.assertTrue(any("Đối chiếu Sổ Thuế" in f for f in facts))
        finally:
            db.close()

    def test_06_new_shop_no_data_then_declares_opening_revenue(self):
        r = self.client.post("/api/v1/auth/register", json={"email": "moi.thue@t.vn", "password": "Moni@2026",
                                                            "full_name": "Chủ Mới", "merchant_name": "Quán Mới Thuế",
                                                            "industry": "an_uong"})
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        s = self.summary(h)
        self.assertEqual(s["projection"]["level"], "no_data")  # không đoán bằng số mặc định
        self.assertEqual(s["projection"]["annual_estimate"], 0)
        months = {m: 100_000_000 for m in range(1, 11)}  # 10 tháng x 100tr
        r = self.client.put("/api/v1/tax/opening-revenue", headers=h, json={"year": s["year"], "months": months})
        self.assertEqual(r.status_code, 200, r.text)
        s2 = r.json()
        self.assertEqual(s2["revenue"]["net"], 1_000_000_000)
        # 10 tháng đã khai 1 tỷ + 2 tháng còn lại theo trung bình 100tr = 1,2 tỷ: vượt ngưỡng
        self.assertEqual(s2["projection"]["method"], "opening_monthly_avg")
        self.assertEqual(s2["projection"]["annual_estimate"], 1_200_000_000)
        self.assertEqual(s2["projection"]["level"], "above_threshold")
        self.assertTrue(s2["tax_estimate"]["on_projection"]["applies"])
        self.assertTrue(any(x["code"] == "opening" and x.get("self_declared") for x in s2["revenue"]["sources"]))
        self.assertEqual(s2["quarters"][0]["revenue"], 300_000_000)

    def test_07_opening_revenue_moves_projection_not_cashflow(self):
        h = self.token("owner@moc.vn")
        dash_before = self.client.get("/api/v1/cfo/dashboard", headers=h).json()
        before = self.summary(h)
        year = before["year"]
        # Tháng đã có giao dịch trong app thì không tự khai được (tránh tính hai lần)
        bad = self.client.put("/api/v1/tax/opening-revenue", headers=h, json={"year": year, "months": {"11": 5_000_000}})
        self.assertEqual(bad.status_code, 422)
        r = self.client.put("/api/v1/tax/opening-revenue", headers=h,
                            json={"year": year, "months": {str(m): 60_000_000 for m in range(1, 11)}})
        self.assertEqual(r.status_code, 200, r.text)
        p = r.json()["projection"]
        self.assertEqual(p["method"], "ytd_plus_run_rate")
        self.assertEqual(p["missing_months"], [])
        self.assertEqual(r.json()["revenue"]["net"], before["revenue"]["net"] + 600_000_000)
        dash_after = self.client.get("/api/v1/cfo/dashboard", headers=h).json()
        self.assertEqual(dash_after["forecast"], dash_before["forecast"])  # dòng tiền CFO không đổi
        # dọn: xóa tự khai để không ảnh hưởng test khác
        self.client.put("/api/v1/tax/opening-revenue", headers=h, json={"year": year, "months": {str(m): 0 for m in range(1, 11)}})
        self.assertEqual(self.summary(h)["revenue"]["net"], before["revenue"]["net"])


if __name__ == "__main__":
    unittest.main()
