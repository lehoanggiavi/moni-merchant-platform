"""Sổ Thuế: quy tắc bóc tách doanh thu (gộp vào module thuế của partner).

Mỗi khoản tính một lần, lúc tiền về; cọc/vay/hoàn cọc không tính; hoàn có đơn gốc thì trừ; COD tính gộp;
quán mới không bị đoán bằng số mặc định; doanh thu tự khai không làm đổi dòng tiền CFO."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class TaxRevenueRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        import os

        os.environ["MONI_TAX_DOC_DIR"] = str(Path(cls._tmp.name) / "docs")
        import backend.core.database as db_mod

        db_mod.reconfigure_database(f"sqlite:///{(Path(cls._tmp.name) / 'tax_rules.db').as_posix()}")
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
            e = LedgerEntry(**{**base, **kw})
            db.add(e)
            db.commit()
            return e.id
        finally:
            db.close()

    def test_01_credit_sale_counted_once_when_paid(self):
        h = self.token("taphoa@giahung.vn")
        before = self.summary(h)["taxable_revenue_observed"]
        r = self.client.post("/api/v1/cfo/customer-debts", headers=h, json={"customer_name": "Chị Thuế Thử", "amount": 85000})
        self.assertEqual(r.status_code, 201, r.text)
        debt_id = r.json()["debt_id"]
        self.assertEqual(self.summary(h)["taxable_revenue_observed"], before)  # bán chịu chưa phải doanh thu
        r = self.client.post(f"/api/v1/cfo/customer-debts/{debt_id}/collect", headers=h, json={"payment_method": "momo_qr"})
        self.assertEqual(r.status_code, 200, r.text)
        s = self.summary(h)
        self.assertEqual(s["taxable_revenue_observed"], before + 85000)  # thu tiền: tăng đúng một lần
        src = {x["code"]: x for x in s["revenue_sources"]}
        self.assertTrue(any(e["amount"] == 85000 for e in src["debt_collection"]["entries"]))  # truy được bút gốc

    def test_02_deposit_loan_excluded_refunds_handled(self):
        h = self.token("spa@anyen.vn")
        before = self.summary(h)
        self.add_entry("spa_anyen", direction="in", amount=500000, flow_type="customer_deposit", category="escrow_deposit")
        self.add_entry("spa_anyen", direction="in", amount=3000000, flow_type="loan_in", category="vay_nhanh")
        sale = self.add_entry("spa_anyen", direction="in", amount=200000, flow_type="sales_rev", category="pos_sale")
        self.add_entry("spa_anyen", direction="out", amount=200000, flow_type="refund", category="deposit_refund",
                       is_refund=True, original_entry_id=sale)  # hoàn cọc: không trừ doanh thu
        mid = self.summary(h)
        self.assertEqual(mid["taxable_revenue_observed"], before["taxable_revenue_observed"] + 200000)
        codes = {x["code"] for x in mid["excluded_inflows"]["details"]}
        self.assertTrue({"customer_deposit", "loan_in"} <= codes)
        # Hoàn tiền bán hàng có đơn gốc: trừ. Hoàn không gắn đơn gốc: không được trừ (chống hoàn khống).
        self.add_entry("spa_anyen", direction="out", amount=50000, flow_type="refund", category="pos_refund",
                       is_refund=True, original_entry_id=sale)
        self.add_entry("spa_anyen", direction="out", amount=70000, flow_type="refund", category="pos_refund", is_refund=True)
        after = self.summary(h)
        self.assertEqual(after["taxable_revenue_observed"], mid["taxable_revenue_observed"] - 50000)

    def test_03_cod_counts_gross_not_net(self):
        import backend.core.database as db_mod
        from backend.core.config import get_settings
        from backend.models.entities import CodBatch

        h = self.token("online@linhcod.vn")
        before = self.summary(h)["taxable_revenue_observed"]
        today = get_settings().today.isoformat()
        db = db_mod.SessionLocal()
        try:
            db.add(CodBatch(merchant_id="shop_linhcod", platform_name="Sàn Thử", order_count=10, gross_amount=2_000_000,
                            fee_amount=200_000, net_amount=1_800_000, expected_date=today, status="settled",
                            settled_date=today))
            db.commit()
        finally:
            db.close()
        self.add_entry("shop_linhcod", direction="in", amount=1_800_000, flow_type="sales_rev", category="cod_settlement")
        self.assertEqual(self.summary(h)["taxable_revenue_observed"], before + 2_000_000)

    def test_04_new_shop_has_no_guess_then_opening_revenue(self):
        r = self.client.post("/api/v1/auth/register", json={"email": "moi.thue@t.vn", "password": "Moni@2026",
                                                            "full_name": "Chủ Mới", "merchant_name": "Quán Mới Thuế",
                                                            "industry": "an_uong"})
        self.assertEqual(r.status_code, 201, r.text)
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        s = self.summary(h)
        self.assertEqual(s["regime_code"], "no_data")  # trước đây: 912,5 triệu từ số mặc định 2,5tr/ngày
        self.assertEqual(s["annualized_revenue_est"], 0)
        months = {str(m): 100_000_000 for m in range(1, 11)}
        r = self.client.put("/api/v1/tax/opening-revenue", headers=h, json={"year": s["year"], "months": months})
        self.assertEqual(r.status_code, 200, r.text)
        s2 = r.json()
        self.assertEqual(s2["self_declared_revenue"], 1_000_000_000)
        self.assertEqual(s2["projection"]["method"], "opening_monthly_avg")
        self.assertEqual(s2["annualized_revenue_est"], 1_200_000_000)  # 10 tháng + 2 tháng theo trung bình
        self.assertEqual(s2["regime_code"], "direct_revenue_1b_3b")
        self.assertTrue(any(x["code"] == "opening" and x.get("self_declared") for x in s2["revenue_sources"]))
        self.assertEqual(s2["quarters"][0]["revenue"], 300_000_000)

    def test_05_opening_revenue_changes_projection_not_cashflow(self):
        h = self.token("owner@moc.vn")
        dash_before = self.client.get("/api/v1/cfo/dashboard", headers=h).json()
        before = self.summary(h)
        year = before["year"]
        first_month = int(before["projection"]["data_since"][5:7])
        bad = self.client.put("/api/v1/tax/opening-revenue", headers=h, json={"year": year, "months": {str(first_month): 5_000_000}})
        self.assertEqual(bad.status_code, 422)  # tháng đã có giao dịch trong app: không tự khai (tránh tính hai lần)
        months = {str(m): 60_000_000 for m in range(1, first_month)}
        r = self.client.put("/api/v1/tax/opening-revenue", headers=h, json={"year": year, "months": months})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["projection"]["method"], "ytd_plus_run_rate")
        self.assertEqual(r.json()["revenue_ytd"], before["revenue_ytd"] + 60_000_000 * (first_month - 1))
        dash_after = self.client.get("/api/v1/cfo/dashboard", headers=h).json()
        self.assertEqual(dash_after["forecast"], dash_before["forecast"])  # dòng tiền CFO không đổi
        self.client.put("/api/v1/tax/opening-revenue", headers=h, json={"year": year, "months": {k: 0 for k in months}})
        self.assertEqual(self.summary(h)["revenue_ytd"], before["revenue_ytd"])

    def test_06_shield_reads_same_number_as_tax_book(self):
        import backend.core.database as db_mod
        from backend.models.entities import Merchant
        from backend.services import safety_service

        h = self.token("owner@moc.vn")
        db = db_mod.SessionLocal()
        try:
            m = db.query(Merchant).filter(Merchant.id == "cafe_moc").first()
            facts, meta = safety_service._build_merchant_context_facts(db, m)
            self.assertEqual(meta["annualized_revenue_est"], self.summary(h)["annualized_revenue_est"])
            self.assertTrue(any("Đối chiếu Sổ Thuế" in f for f in facts))
        finally:
            db.close()
        self.assertEqual(self.client.get("/api/v1/tax/summary", headers=self.token("staff@moc.vn")).status_code, 403)

    def _new_shop(self, email):
        r = self.client.post("/api/v1/auth/register", json={"email": email, "password": "Moni@2026", "full_name": "Chủ Mới",
                                                            "merchant_name": f"Quán {email}", "industry": "an_uong"})
        self.assertEqual(r.status_code, 201, r.text)
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    def test_07_threshold_usage_like_a_meter(self):
        from datetime import date, timedelta

        h = self._new_shop("usage.sap@t.vn")
        s = self.summary(h)
        self.assertEqual(s["threshold_usage"]["status"], "no_data")
        today = date.fromisoformat(s["today"])
        # 10 tháng x 90tr = 900tr đã dùng; nhịp 90tr/tháng = 3tr/ngày -> còn 100tr = 34 ngày
        r = self.client.put("/api/v1/tax/opening-revenue", headers=h,
                            json={"year": s["year"], "months": {str(m): 90_000_000 for m in range(1, 11)}})
        u = r.json()["threshold_usage"]
        self.assertEqual(u["used"], 900_000_000)
        self.assertEqual(u["used_pct"], 90.0)
        self.assertEqual(u["remaining"], 100_000_000)
        self.assertEqual(u["days_left"], 34)
        self.assertEqual(u["eta_date"], (today + timedelta(days=34)).isoformat())
        self.assertEqual(u["status"], "will_pass" if (today + timedelta(days=34)).year == s["year"] else "safe")
        self.assertEqual(u["resets_on"], f"{s['year'] + 1}-01-01")

        h2 = self._new_shop("usage.vuot@t.vn")
        r = self.client.put("/api/v1/tax/opening-revenue", headers=h2,
                            json={"year": s["year"], "months": {str(m): 150_000_000 for m in range(1, 11)}})
        u2 = r.json()["threshold_usage"]
        self.assertEqual(u2["status"], "passed")
        self.assertEqual(u2["passed_on"], f"{s['year']}-07-01")  # cộng dồn 7 x 150tr = 1,05 tỷ ở tháng 7

    def test_08_cashflow_table_and_csv(self):
        h = self.token("owner@moc.vn")
        sale = self.add_entry("cafe_moc", direction="in", amount=120000, flow_type="sales_rev", category="pos_sale",
                              note="=HYPERLINK(\"http://x\")")  # chặn công thức khi mở bằng Excel
        t = self.client.get("/api/v1/tax/cashflow", headers=h).json()
        groups = {g["group"] for g in t["groups"]}
        self.assertTrue({"Doanh thu", "Chi phí"} <= groups)
        row = next(r for r in t["rows"] if r["ref"] == f"L{sale}")
        self.assertEqual((row["group"], row["taxable"], row["channel"]), ("Doanh thu", "Có", "QR MoMo"))
        # Tổng nhóm Doanh thu + Giảm trừ khớp doanh thu thuần của Sổ Thuế
        tot = {g["group"]: g["amount"] for g in t["groups"]}
        s = self.summary(h)
        self.assertEqual(tot["Doanh thu"] + tot.get("Giảm trừ doanh thu", 0), s["revenue_ytd"])
        r = self.client.get("/api/v1/tax/cashflow.csv", headers=h)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.text.startswith("\ufeffNgày,Giờ,Nhóm,Loại,Kênh"))
        self.assertIn("'=HYPERLINK", r.text)
        self.assertNotIn(",=HYPERLINK", r.text)
        self.assertEqual(self.client.get("/api/v1/tax/cashflow.csv", headers=self.token("staff@moc.vn")).status_code, 403)

    def test_09_moni_assistant_answers_tax_from_tax_book(self):
        from backend.services.tax_service import is_tax_question

        self.assertTrue(is_tax_question("Bao giờ tôi chạm ngưỡng 1 tỷ?"))
        self.assertTrue(is_tax_question("quy nay nop thue bao nhieu"))
        self.assertFalse(is_tax_question("Tuần tới trả lương thì còn đủ tiền nhập hàng không?"))
        h = self.token("owner@moc.vn")
        s = self.summary(h)
        r = self.client.post("/api/v1/copilot/ask", headers=h, json={"question": "Năm nay quán có phải đóng thuế không?"})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["engine_mode"], "tax_book")  # tính bằng code, không để LLM tự tính thuế
        self.assertEqual(body["tax"]["annualized_revenue_est"], s["annualized_revenue_est"])
        self.assertIn(f"{s['annualized_revenue_est']:,.0f}đ".replace(",", "."), body["direct_answer"])
        self.assertIn("ƯỚC TÍNH", body["direct_answer"])
        # RAG dòng tiền có mảnh Sổ Thuế của chính quán
        from backend.services.cashflow_rag_service import build_cashflow_corpus
        import backend.core.database as db_mod
        from backend.models.entities import Merchant

        db = db_mod.SessionLocal()
        try:
            chunks, _ = build_cashflow_corpus(db, db.query(Merchant).filter(Merchant.id == "cafe_moc").first())
            self.assertTrue(any(c.chunk_id == "merchant_tax_2026" for c in chunks))
        finally:
            db.close()

    def test_10_cash_revenue_declared_counts_but_wallet_unchanged(self):
        h = self.token("taphoa@giahung.vn")
        before = self.summary(h)
        wallet = self.client.get("/api/v1/cfo/dashboard", headers=h).json()["balances"]["wallet_balance"]
        r = self.client.post("/api/v1/copilot/quick-cash", headers=h,
                             json={"utterance": "Bán tiền mặt 1800000 · bán lẻ buổi sáng", "channel": "cash"})
        self.assertEqual(r.status_code, 201, r.text)
        s = self.summary(h)
        self.assertEqual(s["revenue_ytd"], before["revenue_ytd"] + 1_800_000)
        self.assertIn("quick_cash", {x["code"] for x in s["revenue_sources"]})
        self.assertEqual(self.client.get("/api/v1/cfo/dashboard", headers=h).json()["balances"]["wallet_balance"], wallet)
        row = next(x for x in self.client.get("/api/v1/tax/cashflow", headers=h).json()["rows"] if x["note"].startswith("Bán tiền mặt 1800000"))
        self.assertEqual((row["channel"], row["taxable"]), ("Tiền mặt", "Có"))

    def test_11_expense_document_upload(self):
        import base64

        h = self.token("owner@moc.vn")
        exp = self.add_entry("cafe_moc", direction="out", amount=900_000, flow_type="opex", category="mat_bang",
                             channel="bank_transfer", tax_doc_status="missing_doc")
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 200
        body = {"filename": "hoa-don.png", "content_type": "image/png", "data_base64": base64.b64encode(png).decode()}
        # đuôi là png nhưng nội dung không phải png: từ chối
        bad = {**body, "data_base64": base64.b64encode(b"<script>alert(1)</script>").decode()}
        self.assertEqual(self.client.post(f"/api/v1/tax/expenses/{exp}/documents", headers=h, json=bad).status_code, 415)
        r = self.client.post(f"/api/v1/tax/expenses/{exp}/documents", headers=h, json=body)
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["entry_tax_doc_status"], "tax_eligible")  # thiếu chứng từ -> hợp lệ
        doc_id = r.json()["document"]["id"]
        dl = self.client.get(f"/api/v1/tax/documents/{doc_id}", headers=h)
        self.assertEqual((dl.status_code, dl.content), (200, png))
        # quán khác không tải được, không đính được vào khoản chi của quán khác
        other = self.token("spa@anyen.vn")
        self.assertEqual(self.client.get(f"/api/v1/tax/documents/{doc_id}", headers=other).status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/tax/expenses/{exp}/documents", headers=other, json=body).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/tax/documents/{doc_id}", headers=self.token("staff@moc.vn")).status_code, 403)
        # chi tiền mặt >= 5tr: có chứng từ vẫn giữ cảnh báo (cần chuyển khoản)
        cash = self.add_entry("cafe_moc", direction="out", amount=6_000_000, flow_type="cogs", category="nguyen_lieu",
                              channel="cash", tax_doc_status="cash_over_5m_warn")
        r = self.client.post(f"/api/v1/tax/expenses/{cash}/documents", headers=h, json=body)
        self.assertEqual(r.json()["entry_tax_doc_status"], "cash_over_5m_warn")
        flagged = {x["id"]: x for x in r.json()["summary"]["expense_audit"]["flagged_expenses"]}
        self.assertEqual(len(flagged[cash]["documents"]), 1)


if __name__ == "__main__":
    unittest.main()
