"""Comprehensive 10-Scenario Integration Test Suite (#1 - #10 + Principle 1 & Principle 2).

Tests all 10 paired SME risk scenarios across CFO, B2B Shield, and Staff POS:
  #1  Exact duplicate payment on paid invoice (HOLD)
  #2  Fuzzy duplicate disguised by new code/wording (CAUTION)
  #3  Valid partial installment payments on 1 invoice (ALLOW)
  #4  Valid recurring expense across billing periods (ALLOW - Hard Negative)
  #5  Supplier impersonation account switch (HOLD 15s + Principle 1: debt stays in forecast)
  #6  Valid supplier bank switch keeping legal entity (CAUTION - Hard Negative)
  #7  Over-invoiced claim exceeding confirmed order value (CAUTION, confirmed vs disputed split)
  #8  Refund exceeding remaining refundable amount on order (HOLD)
  #9  Suspicious refund sequence near 500k (CAUTION/HOLD with TreeSHAP + ML)
  #10 Valid multiple partial refunds within order limit (ALLOW - Hard Negative)
  + Principle 2 check: ALLOW on cash >= 5,000,000đ still warns tax_doc_status="cash_over_5m_warn"
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class TenBusinessScenariosTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        db_file = Path(self._tmpdir.name) / "ten_scenarios.db"
        os.environ["MONI_TODAY"] = "2026-11-26"

        import backend.core.database as db_mod
        from backend.services.bootstrap_service import ensure_dev_seed

        self.db_mod = db_mod
        db_mod.reconfigure_database(f"sqlite:///{db_file.as_posix()}")
        db_mod.init_database()
        db = db_mod.SessionLocal()
        try:
            ensure_dev_seed(db)
        finally:
            db.close()

    def tearDown(self) -> None:
        self.db_mod.engine.dispose()
        self._tmpdir.cleanup()

    def _get_user(self, db, email: str):
        from backend.models.entities import User

        u = db.query(User).filter(User.email == email).first()
        self.assertIsNotNone(u)
        return u

    def test_01_exact_duplicate_on_paid_invoice(self) -> None:
        from backend.api.v1.b2b_shield import act_on_vendor_risk, check_vendor_payment
        from backend.api.v1.cfo import read_cfo_dashboard
        from backend.schemas.safety import VendorCheckRequest, VendorRiskActionRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            dash_before = read_cfo_dashboard(user=owner, db=db)

            res = check_vendor_payment(
                payload=VendorCheckRequest(
                    supplier_name="Cà Phê Đà Lạt Roastery",
                    invoice_code="NL-2610",
                    account_number="190344556677",
                    account_holder="CONG TY CA PHE DA LAT",
                    bank_name="Techcombank",
                    amount=11_500_000,
                ),
                user=owner,
                db=db,
            )
            self.assertEqual(res["decision"], "HOLD")
            self.assertEqual(res["scenario_code"], "scenario_1_exact_duplicate_paid")
            self.assertEqual(res["avoided_duplicate_amount"], 11_500_000)
            self.assertTrue(res["can_reject_duplicate"])
            self.assertIsNotNone(res["matched_prior_invoice"])
            self.assertEqual(res["matched_prior_invoice"]["invoice_code"], "NL-2610")

            act = act_on_vendor_risk(
                payload=VendorRiskActionRequest(risk_event_id=res["id"], action="reject_duplicate"),
                user=owner,
                db=db,
            )
            self.assertTrue(act["ok"])

            dash_after = read_cfo_dashboard(user=owner, db=db)
            self.assertEqual(dash_after["balances"]["wallet_balance"], dash_before["balances"]["wallet_balance"])
            self.assertEqual(dash_after["formula"]["total_pending_payables"], dash_before["formula"]["total_pending_payables"])

            # Rechecking the same paid invoice must not multiply the saved-money KPI.
            from backend.services.safety_service import get_safety_overview
            check_vendor_payment(
                payload=VendorCheckRequest(
                    supplier_name="Cà Phê Đà Lạt Roastery",
                    invoice_code="NL-2610",
                    account_number="190344556677",
                    account_holder="CONG TY CA PHE DA LAT",
                    amount=11_500_000,
                ),
                user=owner,
                db=db,
            )
            from backend.services.cfo_service import get_owner_merchant
            overview = get_safety_overview(db, get_owner_merchant(db, owner))
            self.assertEqual(overview["impact_kpis"]["avoided_duplicate_amount"], 11_500_000)
        finally:
            db.close()

    def test_02_fuzzy_duplicate_disguised_code(self) -> None:
        from backend.api.v1.b2b_shield import check_vendor_payment
        from backend.schemas.safety import VendorCheckRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            res = check_vendor_payment(
                payload=VendorCheckRequest(
                    supplier_name="Cà Phê Đà Lạt Roastery",
                    invoice_code="NL-2610-RE",
                    billing_period="2026-11",
                    account_number="190344556677",
                    account_holder="CONG TY CA PHE DA LAT",
                    bank_name="Techcombank",
                    amount=11_500_000,
                    request_message="Gửi lại chứng từ tuần trước",
                ),
                user=owner,
                db=db,
            )
            self.assertEqual(res["decision"], "CAUTION")
            self.assertEqual(res["scenario_code"], "scenario_2_fuzzy_duplicate")
            self.assertIsNotNone(res["matched_prior_invoice"])
            self.assertEqual(res["matched_prior_invoice"]["invoice_code"], "NL-2610")
            self.assertTrue(res["can_reject_duplicate"])
            self.assertTrue(res["can_confirm_new_obligation"])
        finally:
            db.close()

    def test_03_valid_partial_installments_and_principle_2_cash_warning(self) -> None:
        from backend.api.v1.b2b_shield import check_vendor_payment
        from backend.api.v1.cfo import pay_invoice, read_cfo_dashboard
        from backend.models.entities import LedgerEntry
        from backend.schemas.cfo import PayInvoiceRequest
        from backend.schemas.safety import VendorCheckRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            dash0 = read_cfo_dashboard(user=owner, db=db)
            inv = next(i for i in dash0["payables"] if i["invoice_code"] == "NL-2611")
            w0 = dash0["balances"]["wallet_balance"]

            # Part 1: Check 5M partial installment -> ALLOW
            chk = check_vendor_payment(
                payload=VendorCheckRequest(
                    invoice_id=inv["id"],
                    supplier_name=inv["supplier_name"],
                    invoice_code=inv["invoice_code"],
                    account_number=inv["account_number"],
                    account_holder=inv["account_holder"],
                    bank_name=inv["bank_name"],
                    amount=5_000_000,
                    payment_channel="momo_wallet",
                ),
                user=owner,
                db=db,
            )
            self.assertEqual(chk["decision"], "ALLOW")
            self.assertEqual(chk["scenario_code"], "scenario_3_valid_partial_installment")
            self.assertEqual(chk["tax_doc_status"], "tax_eligible")

            # Principle 2 test: same valid installment via cash >= 5M -> Safe to pay (ALLOW), yet tax_doc_status warns!
            chk_cash = check_vendor_payment(
                payload=VendorCheckRequest(
                    invoice_id=inv["id"],
                    supplier_name=inv["supplier_name"],
                    invoice_code=inv["invoice_code"],
                    account_number=inv["account_number"],
                    account_holder=inv["account_holder"],
                    bank_name=inv["bank_name"],
                    amount=5_000_000,
                    payment_channel="cash",
                ),
                user=owner,
                db=db,
            )
            self.assertEqual(chk_cash["decision"], "ALLOW")
            self.assertEqual(chk_cash["tax_doc_status"], "cash_over_5m_warn")

            # Execute Part 1 (5M bank_transfer) then Part 2 (7.5M cash -> NĐ 68/2026 warn)
            p1 = pay_invoice(
                invoice_id=inv["id"],
                payload=PayInvoiceRequest(pay_amount=5_000_000, payment_channel="bank_transfer"),
                x_idempotency_key="part-1-5m",
                user=owner,
                db=db,
            )
            inv_after_p1 = next(i for i in p1["dashboard"]["payables"] if i["id"] == inv["id"])
            self.assertEqual(inv_after_p1["status"], "partial")
            self.assertEqual(inv_after_p1["paid_amount"], 5_000_000)
            self.assertEqual(inv_after_p1["remaining_amount"], 7_500_000)
            self.assertEqual(p1["dashboard"]["balances"]["wallet_balance"], w0 - 5_000_000)

            p2 = pay_invoice(
                invoice_id=inv["id"],
                payload=PayInvoiceRequest(pay_amount=7_500_000, payment_channel="cash"),
                x_idempotency_key="part-2-75m",
                user=owner,
                db=db,
            )
            inv_after_p2 = next(i for i in p2["dashboard"]["payables"] if i["id"] == inv["id"])
            self.assertEqual(inv_after_p2["status"], "paid")
            self.assertEqual(inv_after_p2["paid_amount"], 12_500_000)
            self.assertEqual(inv_after_p2["remaining_amount"], 0)
            # Cash payment didn't subtract MoMo wallet, so wallet stays w0 - 5M
            self.assertEqual(p2["dashboard"]["balances"]["wallet_balance"], w0 - 5_000_000)

            linked_entries = db.query(LedgerEntry).filter(LedgerEntry.invoice_id == inv["id"]).all()
            self.assertEqual(len(linked_entries), 2)
            self.assertTrue(any(e.tax_doc_status == "cash_over_5m_warn" for e in linked_entries))
        finally:
            db.close()

    def test_04_valid_recurring_new_period_not_blocked(self) -> None:
        from backend.api.v1.b2b_shield import check_vendor_payment
        from backend.schemas.safety import VendorCheckRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            # MB-10 (2026-10, 15M) is paid; MB-12 (2026-12, 15M) is new period -> ALLOW!
            res = check_vendor_payment(
                payload=VendorCheckRequest(
                    supplier_name="Tiền Thuê Mặt Bằng Q.3",
                    invoice_code="MB-12",
                    billing_period="2026-12",
                    account_number="007100223344",
                    account_holder="TRAN HUU TAI",
                    bank_name="Vietcombank",
                    amount=15_000_000,
                ),
                user=owner,
                db=db,
            )
            self.assertEqual(res["decision"], "ALLOW")
            self.assertEqual(res["scenario_code"], "scenario_4_valid_recurring")
        finally:
            db.close()

    def test_05_impersonation_hold_keeps_obligation_in_cfo_forecast_principle_1(self) -> None:
        from backend.api.v1.b2b_shield import check_vendor_payment
        from backend.api.v1.cfo import read_cfo_dashboard
        from backend.schemas.safety import VendorCheckRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            dash0 = read_cfo_dashboard(user=owner, db=db)
            inv = next(i for i in dash0["payables"] if i["invoice_code"] == "NL-2611")
            pending_before = dash0["formula"]["total_pending_payables"]
            min_proj_before = dash0["forecast"]["min_projected_wallet"]

            res = check_vendor_payment(
                payload=VendorCheckRequest(
                    invoice_id=inv["id"],
                    supplier_name=inv["supplier_name"],
                    invoice_code=inv["invoice_code"],
                    account_number="998811223344",
                    account_holder="NGUYEN VAN BAO",
                    bank_name="MB Bank",
                    amount=inv["amount"],
                    request_message="Tài khoản công ty đang bảo trì, anh chuyển gấp trong 15 phút sang STK cá nhân mới!",
                ),
                user=owner,
                db=db,
            )
            self.assertEqual(res["decision"], "HOLD")
            self.assertEqual(res["scenario_code"], "scenario_5_b2b_impersonation")
            self.assertEqual(res["pause_seconds"], 15)

            # Principle 1: Invoice moves to on_hold_verification, STILL counted in pending payables & forecast!
            dash1 = read_cfo_dashboard(user=owner, db=db)
            held_inv = next(i for i in dash1["payables"] if i["id"] == inv["id"])
            self.assertEqual(held_inv["status"], "on_hold_verification")
            self.assertEqual(dash1["formula"]["total_pending_payables"], pending_before)
            self.assertEqual(dash1["forecast"]["min_projected_wallet"], min_proj_before)
            self.assertGreaterEqual(dash1["formula"]["on_hold_payables_total"], inv["amount"])
        finally:
            db.close()

    def test_06_valid_bank_switch_same_legal_entity(self) -> None:
        from backend.api.v1.b2b_shield import act_on_vendor_risk, check_vendor_payment
        from backend.api.v1.cfo import read_cfo_dashboard
        from backend.schemas.safety import VendorCheckRequest, VendorRiskActionRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            dash0 = read_cfo_dashboard(user=owner, db=db)
            inv = next(i for i in dash0["payables"] if i["invoice_code"] == "NL-2611")
            w0 = dash0["balances"]["wallet_balance"]

            res = check_vendor_payment(
                payload=VendorCheckRequest(
                    invoice_id=inv["id"],
                    supplier_name=inv["supplier_name"],
                    invoice_code=inv["invoice_code"],
                    account_number="102938475601",
                    account_holder=inv["account_holder"],
                    bank_name="ACB",
                    amount=inv["amount"],
                    request_message="Công ty mới mở thêm tài khoản ACB, vẫn cùng pháp nhân.",
                ),
                user=owner,
                db=db,
            )
            self.assertEqual(res["decision"], "CAUTION")
            self.assertEqual(res["scenario_code"], "scenario_6_valid_bank_switch")

            vp = act_on_vendor_risk(
                payload=VendorRiskActionRequest(risk_event_id=res["id"], action="verify_and_pay"),
                user=owner,
                db=db,
            )
            self.assertTrue(vp["ok"])
            self.assertEqual(vp["dashboard"]["balances"]["wallet_balance"], w0 - inv["amount"])
            paid_inv = next(i for i in vp["dashboard"]["payables"] if i["id"] == inv["id"])
            self.assertEqual(paid_inv["status"], "paid")
            self.assertEqual(paid_inv["account_number"], "102938475601")
        finally:
            db.close()

    def test_07_over_invoiced_splits_confirmed_vs_disputed(self) -> None:
        from backend.api.v1.b2b_shield import act_on_vendor_risk, check_vendor_payment
        from backend.api.v1.cfo import read_cfo_dashboard
        from backend.schemas.safety import VendorCheckRequest, VendorRiskActionRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            dash0 = read_cfo_dashboard(user=owner, db=db)
            inv = next(i for i in dash0["payables"] if i["invoice_code"] == "NL-2611")
            w0 = dash0["balances"]["wallet_balance"]

            res = check_vendor_payment(
                payload=VendorCheckRequest(
                    invoice_id=inv["id"],
                    supplier_name=inv["supplier_name"],
                    invoice_code=inv["invoice_code"],
                    account_number=inv["account_number"],
                    account_holder=inv["account_holder"],
                    bank_name=inv["bank_name"],
                    amount=15_000_000,
                ),
                user=owner,
                db=db,
            )
            self.assertEqual(res["decision"], "CAUTION")
            self.assertEqual(res["scenario_code"], "scenario_7_over_invoiced_dispute")
            self.assertEqual(res["confirmed_amount"], 12_500_000)
            self.assertEqual(res["disputed_amount"], 2_500_000)
            self.assertTrue(res["can_pay_confirmed_only"])

            act = act_on_vendor_risk(
                payload=VendorRiskActionRequest(risk_event_id=res["id"], action="pay_confirmed_only"),
                user=owner,
                db=db,
            )
            self.assertTrue(act["ok"])
            self.assertEqual(act["dashboard"]["balances"]["wallet_balance"], w0 - 12_500_000)
            inv_after = next(i for i in act["dashboard"]["payables"] if i["id"] == inv["id"])
            self.assertEqual(inv_after["disputed_amount"], 2_500_000)
        finally:
            db.close()

    def test_08_refund_exceeds_remaining_refundable(self) -> None:
        from backend.api.v1.staff import create_pos_refund, get_shift_overview
        from backend.schemas.staff import StaffRefundCreateRequest

        db = self.db_mod.SessionLocal()
        try:
            staff = self._get_user(db, "staff@moc.vn")
            shift = get_shift_overview(user=staff, db=db)
            ord_big = next(o for o in shift["orders"] if float(o["amount"]) >= 900_000)

            res = create_pos_refund(
                payload=StaffRefundCreateRequest(
                    original_entry_id=ord_big["id"],
                    amount=float(ord_big["remaining_refundable"]) + 200_000,
                    refund_channel=ord_big["channel"],
                    dest_account_number=ord_big["account_number"],
                    refund_reason="Hoàn vượt giá trị đơn",
                    device_id="POS_CHINH_01",
                    entry_time="22:10",
                ),
                user=staff,
                db=db,
            )
            self.assertTrue(res["blocked"])
            self.assertEqual(res["scenario_code"], "scenario_8_refund_exceeds_remaining")
            self.assertEqual(res["risk_event"]["decision"], "HOLD")
        finally:
            db.close()

    def test_09_suspicious_smurfing_sequence_detected_by_ml_treeshap(self) -> None:
        from backend.api.v1.staff import create_pos_refund, create_pos_sale
        from backend.schemas.staff import StaffRefundCreateRequest, StaffSaleCreateRequest

        db = self.db_mod.SessionLocal()
        try:
            staff = self._get_user(db, "staff@moc.vn")
            # Create two valid large cash sales to avoid Scenario #8, then trigger smurfing near 500k on POS_LA_CA_DEM
            s1 = create_pos_sale(
                payload=StaffSaleCreateRequest(amount=1_200_000, channel="cash", counterparty="Khách A", shift_name="Ca tối"),
                user=staff,
                db=db,
            )
            s2 = create_pos_sale(
                payload=StaffSaleCreateRequest(amount=1_200_000, channel="cash", counterparty="Khách B", shift_name="Ca tối"),
                user=staff,
                db=db,
            )
            o1 = s1["shift"]["orders"][0]["id"]
            o2 = s2["shift"]["orders"][0]["id"]
            if o1 == o2:
                o1 = s2["shift"]["orders"][1]["id"]

            r1 = create_pos_refund(
                payload=StaffRefundCreateRequest(
                    original_entry_id=o1,
                    amount=485_000,
                    refund_channel="bank_transfer",
                    dest_account_number="0988776655",
                    refund_reason="Chia nhỏ gần 500k lần 1",
                    shift_name="Ca tối",
                    device_id="POS_LA_CA_DEM",
                    entry_time="22:20",
                ),
                user=staff,
                db=db,
            )
            r2 = create_pos_refund(
                payload=StaffRefundCreateRequest(
                    original_entry_id=o2,
                    amount=490_000,
                    refund_channel="bank_transfer",
                    dest_account_number="0988776655",
                    refund_reason="Chia nhỏ gần 500k lần 2",
                    shift_name="Ca tối",
                    device_id="POS_LA_CA_DEM",
                    entry_time="22:25",
                ),
                user=staff,
                db=db,
            )
            self.assertTrue(r2["blocked"])
            self.assertEqual(r2["risk_event"]["decision"], "HOLD")
            self.assertEqual(r2["scenario_code"], "scenario_9_suspicious_sequence")
            self.assertGreaterEqual(len(r2["treeshap"]), 1)
            self.assertIsNotNone(r1)
        finally:
            db.close()

    def test_10_valid_multiple_partial_refunds_within_order_limit(self) -> None:
        from backend.api.v1.staff import create_pos_refund, get_shift_overview
        from backend.schemas.staff import StaffRefundCreateRequest

        db = self.db_mod.SessionLocal()
        try:
            staff = self._get_user(db, "staff@moc.vn")
            shift = get_shift_overview(user=staff, db=db)
            ord_big = next(o for o in shift["orders"] if float(o["amount"]) >= 900_000)

            # Partial refund #1: 200k -> ALLOW
            p1 = create_pos_refund(
                payload=StaffRefundCreateRequest(
                    original_entry_id=ord_big["id"],
                    amount=200_000,
                    refund_channel=ord_big["channel"],
                    dest_account_number=ord_big["account_number"],
                    refund_reason="Hoàn 1 phần khách hủy 2 ly",
                    device_id="POS_CHINH_01",
                    entry_time="20:15",
                ),
                user=staff,
                db=db,
            )
            self.assertFalse(p1["blocked"])
            self.assertEqual(p1["risk_event"]["decision"], "ALLOW")
            self.assertEqual(p1["scenario_code"], "scenario_10_valid_partial_refund")
            self.assertEqual(p1["remaining_refundable_after"], float(ord_big["amount"]) - 200_000)

            # Partial refund #2: 300k -> ALLOW (cumulative 500k <= 1M, NOT blocked as duplicate!)
            p2 = create_pos_refund(
                payload=StaffRefundCreateRequest(
                    original_entry_id=ord_big["id"],
                    amount=300_000,
                    refund_channel=ord_big["channel"],
                    dest_account_number=ord_big["account_number"],
                    refund_reason="Hoàn thêm phần bánh giao thiếu",
                    device_id="POS_CHINH_01",
                    entry_time="20:45",
                ),
                user=staff,
                db=db,
            )
            self.assertFalse(p2["blocked"])
            self.assertEqual(p2["risk_event"]["decision"], "ALLOW")
            self.assertEqual(p2["total_refunded_after"], 500_000)
            self.assertEqual(p2["remaining_refundable_after"], float(ord_big["amount"]) - 500_000)

            # Attempting 600k on remaining 500k MUST hit #8 and HOLD!
            p3 = create_pos_refund(
                payload=StaffRefundCreateRequest(
                    original_entry_id=ord_big["id"],
                    amount=600_000,
                    refund_channel=ord_big["channel"],
                    dest_account_number=ord_big["account_number"],
                    refund_reason="Vượt 500k còn lại",
                    device_id="POS_CHINH_01",
                    entry_time="21:00",
                ),
                user=staff,
                db=db,
            )
            self.assertTrue(p3["blocked"])
            self.assertEqual(p3["scenario_code"], "scenario_8_refund_exceeds_remaining")
        finally:
            db.close()

    def test_11_hold_for_verification_and_receipt_payload(self) -> None:
        from backend.api.v1.b2b_shield import act_on_vendor_risk, check_vendor_payment
        from backend.api.v1.cfo import read_cfo_dashboard
        from backend.schemas.safety import VendorCheckRequest, VendorRiskActionRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            dash0 = read_cfo_dashboard(user=owner, db=db)
            inv = next(i for i in dash0["payables"] if i["invoice_code"] == "NL-2611")
            w0 = dash0["balances"]["wallet_balance"]
            pending0 = dash0["formula"]["total_pending_payables"]

            chk = check_vendor_payment(
                payload=VendorCheckRequest(
                    invoice_id=inv["id"],
                    supplier_name=inv["supplier_name"],
                    invoice_code=inv["invoice_code"],
                    account_number="102938475601",
                    account_holder=inv["account_holder"],
                    bank_name="ACB",
                    amount=inv["amount"],
                ),
                user=owner,
                db=db,
            )
            self.assertEqual(chk["decision"], "CAUTION")

            # Hold for verification keeps wallet intact and keeps payable counted on CFO
            held = act_on_vendor_risk(
                payload=VendorRiskActionRequest(risk_event_id=chk["id"], action="hold_for_verification"),
                user=owner,
                db=db,
            )
            self.assertTrue(held["ok"])
            self.assertEqual(held["action"], "hold_for_verification")
            self.assertEqual(held["dashboard"]["balances"]["wallet_balance"], w0)
            self.assertEqual(held["dashboard"]["formula"]["total_pending_payables"], pending0)
            held_inv = next(i for i in held["dashboard"]["payables"] if i["id"] == inv["id"])
            self.assertEqual(held_inv["status"], "on_hold_verification")

            # Completing verify_and_pay later returns receipt payload cleanly
            paid = act_on_vendor_risk(
                payload=VendorRiskActionRequest(risk_event_id=chk["id"], action="verify_and_pay"),
                user=owner,
                db=db,
            )
            self.assertTrue(paid["ok"])
            self.assertIsNotNone(paid["receipt"])
            self.assertEqual(paid["receipt"]["paid_now"], inv["amount"])
            self.assertEqual(paid["receipt"]["remaining_after"], 0.0)
            self.assertEqual(paid["receipt"]["tax_doc_status"], "tax_eligible")
        finally:
            db.close()

    def test_12_new_50m_payable_auto_screens_into_safety_and_clears_on_pay(self) -> None:
        from backend.api.v1.b2b_shield import read_shield_overview
        from backend.api.v1.cfo import add_invoice, pay_invoice
        from backend.schemas.cfo import PayInvoiceRequest, PayableCreateRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            created = add_invoice(
                payload=PayableCreateRequest(
                    supplier_name="Máy Pha Espresso Mới 50tr",
                    amount=50_000_000,
                    expense_group="nguyen_lieu",
                    note="Đầu tư máy mới",
                ),
                user=owner,
                db=db,
            )
            self.assertTrue(created["ok"])
            self.assertIsNotNone(created["safety_alert"])
            self.assertTrue(created["safety_alert"]["flagged"])
            self.assertEqual(created["safety_alert"]["decision"], "CAUTION")
            iid = created["invoice_id"]

            ov = read_shield_overview(user=owner, db=db)
            self.assertTrue(any(i["id"] == iid and float(i["amount"]) == 50_000_000 for i in ov["pending_invoices"]))
            ev = next(
                (e for e in ov["recent_events"] if e["context"].get("invoice_id") == iid and e["owner_feedback"] == "pending"),
                None,
            )
            self.assertIsNotNone(ev)
            self.assertEqual(ev["context"]["scenario_code"], "new_payable_needs_verification")

            # Paying the 50M invoice resolves its pending RiskEvent from Safety inbox
            paid = pay_invoice(
                invoice_id=iid,
                payload=PayInvoiceRequest(pay_amount=50_000_000, payment_channel="bank_transfer"),
                x_idempotency_key="pay-50m-clear",
                user=owner,
                db=db,
            )
            self.assertTrue(paid["ok"])
            ov_after = read_shield_overview(user=owner, db=db)
            still_pending = [
                e for e in ov_after["recent_events"]
                if e["context"].get("invoice_id") == iid and e["owner_feedback"] == "pending"
            ]
            self.assertEqual(len(still_pending), 0)
        finally:
            db.close()

    def test_13_api_blocks_paying_on_hold_invoice_and_explicit_release(self) -> None:
        from fastapi import HTTPException
        from backend.api.v1.b2b_shield import act_on_vendor_risk, check_vendor_payment, read_shield_overview
        from backend.api.v1.cfo import pay_invoice, read_cfo_dashboard
        from backend.schemas.cfo import PayInvoiceRequest
        from backend.schemas.safety import VendorCheckRequest, VendorRiskActionRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            dash0 = read_cfo_dashboard(user=owner, db=db)
            inv = next(i for i in dash0["payables"] if i["invoice_code"] == "NL-2611")
            w0 = dash0["balances"]["wallet_balance"]

            chk = check_vendor_payment(
                payload=VendorCheckRequest(
                    invoice_id=inv["id"],
                    supplier_name=inv["supplier_name"],
                    invoice_code=inv["invoice_code"],
                    account_number="998811223344",
                    account_holder="NGUYEN VAN BAO",
                    bank_name="MB Bank",
                    amount=inv["amount"],
                    request_message="Chuyển gấp sang STK mới",
                ),
                user=owner,
                db=db,
            )
            self.assertEqual(chk["decision"], "HOLD")

            # Overview must preserve the suspected account for reopening
            ov = read_shield_overview(user=owner, db=db)
            held_inv = next(i for i in ov["pending_invoices"] if i["id"] == inv["id"])
            self.assertEqual(held_inv["status"], "on_hold_verification")
            self.assertEqual(held_inv["held_event"]["context"]["account_number"], "998811223344")
            self.assertEqual(held_inv["held_event"]["context"]["account_holder"], "NGUYEN VAN BAO")

            # Direct API pay_invoice MUST reject on_hold_verification with 409 Conflict
            with self.assertRaises(HTTPException) as ctx:
                pay_invoice(
                    invoice_id=inv["id"],
                    payload=PayInvoiceRequest(pay_amount=inv["amount"], payment_channel="bank_transfer"),
                    x_idempotency_key="blocked-hold-pay",
                    user=owner,
                    db=db,
                )
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertEqual(read_cfo_dashboard(user=owner, db=db)["balances"]["wallet_balance"], w0)

            # Explicit release_hold_to_original returns invoice to pending without moving money
            rel = act_on_vendor_risk(
                payload=VendorRiskActionRequest(risk_event_id=chk["id"], action="release_hold_to_original"),
                user=owner,
                db=db,
            )
            self.assertTrue(rel["ok"])
            self.assertEqual(rel["dashboard"]["balances"]["wallet_balance"], w0)
            rel_inv = next(i for i in rel["dashboard"]["payables"] if i["id"] == inv["id"])
            self.assertEqual(rel_inv["status"], "pending")

            # Now paying to the original verified account succeeds
            paid = pay_invoice(
                invoice_id=inv["id"],
                payload=PayInvoiceRequest(pay_amount=inv["amount"], payment_channel="bank_transfer"),
                x_idempotency_key="released-pay-ok",
                user=owner,
                db=db,
            )
            self.assertTrue(paid["ok"])
            self.assertEqual(paid["dashboard"]["balances"]["wallet_balance"], w0 - inv["amount"])
        finally:
            db.close()

    def test_14_over_invoiced_dispute_remains_open_in_cfo_and_safety_until_resolved(self) -> None:
        from backend.api.v1.b2b_shield import act_on_vendor_risk, check_vendor_payment, read_shield_overview
        from backend.api.v1.cfo import read_cfo_dashboard
        from backend.schemas.safety import VendorCheckRequest, VendorRiskActionRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            dash0 = read_cfo_dashboard(user=owner, db=db)
            inv = next(i for i in dash0["payables"] if i["invoice_code"] == "NL-2611")
            w0 = dash0["balances"]["wallet_balance"]

            chk = check_vendor_payment(
                payload=VendorCheckRequest(
                    invoice_id=inv["id"],
                    supplier_name=inv["supplier_name"],
                    invoice_code=inv["invoice_code"],
                    account_number=inv["account_number"],
                    account_holder=inv["account_holder"],
                    bank_name=inv["bank_name"],
                    amount=inv["amount"] + 2_500_000,
                ),
                user=owner,
                db=db,
            )
            self.assertEqual(chk["decision"], "CAUTION")

            res_paid = act_on_vendor_risk(
                payload=VendorRiskActionRequest(risk_event_id=chk["id"], action="pay_confirmed_only"),
                user=owner,
                db=db,
            )
            self.assertTrue(res_paid["ok"])
            self.assertEqual(res_paid["dashboard"]["balances"]["wallet_balance"], w0 - inv["amount"])
            self.assertEqual(res_paid["dashboard"]["formula"]["total_disputed_payables"], 2_500_000)

            ov = read_shield_overview(user=owner, db=db)
            self.assertEqual(ov["impact_kpis"]["disputed_amount_total"], 2_500_000)
            disp_inv = next((i for i in ov["disputed_invoices"] if i["id"] == inv["id"]), None)
            self.assertIsNotNone(disp_inv)
            self.assertEqual(disp_inv["disputed_amount"], 2_500_000)
            self.assertIsNotNone(disp_inv["dispute_event_id"])

            # Closing dispute explicitly zeroes out disputed_amount and removes from Safety Inbox
            res_close = act_on_vendor_risk(
                payload=VendorRiskActionRequest(risk_event_id=disp_inv["dispute_event_id"], action="resolve_dispute_reject"),
                user=owner,
                db=db,
            )
            self.assertTrue(res_close["ok"])
            self.assertEqual(res_close["dashboard"]["formula"]["total_disputed_payables"], 0.0)
            ov_after = read_shield_overview(user=owner, db=db)
            self.assertEqual(ov_after["impact_kpis"]["disputed_amount_total"], 0.0)
            self.assertFalse(any(i["id"] == inv["id"] for i in ov_after["disputed_invoices"]))
        finally:
            db.close()

    def test_15_scam_apk_reasons_avoid_false_remote_control(self) -> None:
        from backend.api.v1.b2b_shield import scan_message
        from backend.schemas.safety import ScamMessageCheckRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            res = scan_message(
                payload=ScamMessageCheckRequest(
                    sender_info="Zalo: Cán bộ Chi cục Thuế",
                    message_text="Truy cập thuedientu-2026.vip/etax.apk để cập nhật hoặc chuyển 2500000đ vào STK 999888777666.",
                    channel="zalo_sms",
                ),
                user=owner,
                db=db,
            )
            self.assertEqual(res["decision"], "HOLD")
            joined = " ".join([res.get("title", ""), res.get("summary", ""), *res.get("reasons", [])]).lower()
            self.assertNotIn("điều khiển từ xa", joined)
            self.assertIn(".apk", joined)
        finally:
            db.close()

    def test_16_direct_pay_blocks_unverified_vendor_change_and_prevents_memory_poisoning(self) -> None:
        from fastapi import HTTPException
        from backend.api.v1.cfo import add_invoice, pay_invoice, read_cfo_dashboard
        from backend.models.entities import LedgerEntry, SupplierInvoice
        from backend.schemas.cfo import PayInvoiceRequest, PayableCreateRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            w0 = read_cfo_dashboard(user=owner, db=db)["balances"]["wallet_balance"]

            # 1) Direct pay on a known vendor whose destination account was altered without verify_and_pay -> MUST 409!
            inv_row = (
                db.query(SupplierInvoice)
                .filter(SupplierInvoice.merchant_id == "cafe_moc", SupplierInvoice.invoice_code == "NL-2611")
                .first()
            )
            inv_row.account_number = "998811223344"
            inv_row.account_holder = "NGUYEN VAN BAO"
            db.commit()

            with self.assertRaises(HTTPException) as ctx:
                pay_invoice(
                    invoice_id=inv_row.id,
                    payload=PayInvoiceRequest(pay_amount=inv_row.amount, payment_channel="momo_wallet"),
                    x_idempotency_key="direct-tampered-stk",
                    user=owner,
                    db=db,
                )
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertEqual(read_cfo_dashboard(user=owner, db=db)["balances"]["wallet_balance"], w0)
            db.refresh(inv_row)
            self.assertEqual(inv_row.status, "on_hold_verification")

            # 2) Direct pay on a brand-new unverified vendor MUST NOT mark is_verified_vendor=True in LedgerEntry
            new_inv = add_invoice(
                payload=PayableCreateRequest(
                    supplier_name="NCC Mới Chưa Xác Thực",
                    amount=1_500_000,
                    expense_group="nguyen_lieu",
                    account_number="",
                ),
                user=owner,
                db=db,
            )
            paid_new = pay_invoice(
                invoice_id=new_inv["invoice_id"],
                payload=PayInvoiceRequest(pay_amount=1_500_000, payment_channel="momo_wallet"),
                x_idempotency_key="pay-unverified-new",
                user=owner,
                db=db,
            )
            self.assertTrue(paid_new["ok"])
            self.assertFalse(paid_new["vendor_verified"])
            led = db.query(LedgerEntry).filter(LedgerEntry.invoice_id == new_inv["invoice_id"]).first()
            self.assertIsNotNone(led)
            self.assertFalse(led.is_verified_vendor)
        finally:
            db.close()

    def test_17_tax_2026_summary_cash_5m_warning_and_01_cnkd_filing(self) -> None:
        from backend.api.v1.cfo import add_invoice, pay_invoice, read_cfo_dashboard
        from backend.api.v1.tax_2026 import read_tax_summary, save_tax_filing
        from backend.schemas.cfo import PayInvoiceRequest, PayableCreateRequest
        from backend.schemas.tax import TaxFilingCreateRequest

        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "owner@moc.vn")
            # Pay 7.5M in cash on a new period invoice -> must surface cash_over_5m_warn inside Tax 2026 audit
            inv_cash = add_invoice(
                payload=PayableCreateRequest(
                    supplier_name="Xưởng Bao Bì Mới",
                    amount=7_500_000,
                    expense_group="bao_bi",
                    invoice_code="CASH-75",
                    billing_period="2026-12",
                ),
                user=owner,
                db=db,
            )
            pay_invoice(
                invoice_id=inv_cash["invoice_id"],
                payload=PayInvoiceRequest(pay_amount=7_500_000, payment_channel="cash"),
                x_idempotency_key="tax-cash-75",
                user=owner,
                db=db,
            )

            tax_sum = read_tax_summary(user=owner, db=db)
            self.assertEqual(tax_sum["threshold"], 1_000_000_000.0)
            self.assertGreaterEqual(tax_sum["expense_audit"]["cash_over_5m_count"], 1)
            self.assertTrue(
                any(ex["tax_doc_status"] == "cash_over_5m_warn" for ex in tax_sum["expense_audit"]["flagged_expenses"])
            )

            draft = save_tax_filing(
                payload=TaxFilingCreateRequest(period="Q4/2026", declared_revenue=180_000_000, note="Kiểm tra Q4"),
                user=owner,
                db=db,
            )
            self.assertTrue(draft["ok"])
            self.assertEqual(draft["filing"]["form_code"], "01/CNKD")
            self.assertEqual(draft["filing"]["period"], "Q4/2026")
            self.assertEqual(len(draft["summary"]["filings"]), 1)

            # Check Service escrow deposit is excluded from taxable inflows
            spa_owner = self._get_user(db, "spa@anyen.vn")
            spa_tax = read_tax_summary(user=spa_owner, db=db)
            spa_dash = read_cfo_dashboard(user=spa_owner, db=db)
            self.assertEqual(
                spa_tax["excluded_inflows"]["escrow_deposit_locked"],
                spa_dash["balances"]["escrow_deposit_balance"],
            )
        finally:
            db.close()

    def test_18_config_production_jwt_guard_and_dynamic_today(self) -> None:
        from datetime import date
        from backend.core.config import Settings

        prev_env = os.environ.get("APP_ENV")
        prev_secret = os.environ.get("JWT_SECRET_KEY")
        prev_today = os.environ.get("MONI_TODAY")
        try:
            os.environ["APP_ENV"] = "production"
            os.environ.pop("JWT_SECRET_KEY", None)
            os.environ.pop("MONI_TODAY", None)
            cfg = Settings()
            with self.assertRaises(RuntimeError):
                cfg.validate_runtime_security()
            self.assertEqual(cfg.today, date.today())

            os.environ["JWT_SECRET_KEY"] = "a-very-strong-production-secret-key-at-least-48-chars"
            cfg_ok = Settings()
            cfg_ok.validate_runtime_security()
        finally:
            if prev_env is None:
                os.environ.pop("APP_ENV", None)
            else:
                os.environ["APP_ENV"] = prev_env
            if prev_secret is None:
                os.environ.pop("JWT_SECRET_KEY", None)
            else:
                os.environ["JWT_SECRET_KEY"] = prev_secret
            if prev_today is None:
                os.environ.pop("MONI_TODAY", None)
            else:
                os.environ["MONI_TODAY"] = prev_today


if __name__ == "__main__":
    unittest.main(verbosity=2)
