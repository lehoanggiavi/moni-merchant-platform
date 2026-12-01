"""End-to-End Closed-Loop Safety, Staff POS, Mule-Trap, TreeSHAP & Admin Red Label Tests."""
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


class ClosedLoopSafetyTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        db_file = Path(cls._tmpdir.name) / "safety_test.db"
        os.environ["MONI_TODAY"] = "2026-11-26"

        import backend.core.database as db_mod
        from backend.services.bootstrap_service import ensure_dev_seed

        cls.db_mod = db_mod
        db_mod.reconfigure_database(f"sqlite:///{db_file.as_posix()}")
        db_mod.init_database()
        db = db_mod.SessionLocal()
        try:
            ensure_dev_seed(db)
        finally:
            db.close()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db_mod.engine.dispose()
        cls._tmpdir.cleanup()

    def _get_user(self, db, email: str):
        from backend.models.entities import User

        u = db.query(User).filter(User.email == email).first()
        self.assertIsNotNone(u)
        return u

    def test_01_loop_a_b2b_blind_spot_admin_red_label_and_cfo_cross_block(self) -> None:
        from backend.api.v1.admin import decide_red_label_endpoint, read_admin_overview
        from backend.api.v1.b2b_shield import act_on_vendor_risk, check_vendor_payment
        from backend.api.v1.cfo import add_invoice, pay_invoice, read_cfo_dashboard
        from backend.schemas.cfo import PayableCreateRequest
        from backend.schemas.safety import VendorCheckRequest, VendorRiskActionRequest
        from backend.api.v1.admin import RedLabelDecisionRequest

        db = self.db_mod.SessionLocal()
        try:
            moc_owner = self._get_user(db, "owner@moc.vn")
            retail_owner = self._get_user(db, "taphoa@giahung.vn")
            admin_u = self._get_user(db, "admin@momo.vn")

            # 1. Known verified STK -> ALLOW
            ok_res = check_vendor_payment(
                payload=VendorCheckRequest(
                    supplier_name="Cà Phê Đà Lạt Roastery",
                    account_number="190344556677",
                    account_holder="CONG TY CA PHE DA LAT",
                    bank_name="Techcombank",
                    amount=12_500_000,
                ),
                user=moc_owner,
                db=db,
            )
            self.assertEqual(ok_res["decision"], "ALLOW")

            # 2. Hard Negative: legitimate bank switch keeping same legal holder -> CAUTION (NOT HOLD!)
            hn_res = check_vendor_payment(
                payload=VendorCheckRequest(
                    supplier_name="Cà Phê Đà Lạt Roastery",
                    account_number="102938475601",
                    account_holder="CONG TY CA PHE DA LAT",
                    bank_name="ACB",
                    amount=12_500_000,
                    request_message="Công ty bổ sung thêm STK ACB cùng pháp nhân.",
                ),
                user=moc_owner,
                db=db,
            )
            self.assertEqual(hn_res["decision"], "CAUTION")
            self.assertFalse(hn_res["blind_spot_alert"])

            # 3. White-STK Supplier Impersonation (Green-Label Blind Spot!) -> HOLD 15s
            scam_acct = "776655443322"
            hold_res = check_vendor_payment(
                payload=VendorCheckRequest(
                    supplier_name="Cà Phê Đà Lạt Roastery",
                    account_number=scam_acct,
                    account_holder="NGUYEN VAN BAO",
                    bank_name="MB Bank",
                    amount=12_500_000,
                    request_message="TK công ty đang bảo trì, chuyển gấp trong 15 phút sang STK cá nhân này nhé!",
                ),
                user=moc_owner,
                db=db,
            )
            self.assertEqual(hold_res["decision"], "HOLD")
            self.assertTrue(hold_res["blind_spot_alert"])
            self.assertEqual(hold_res["pause_seconds"], 15)

            # 4. Owner reports to MoMo Admin Red Label queue -> Admin approves -> Cross-merchant CFO pay blocked!
            rep_res = act_on_vendor_risk(
                payload=VendorRiskActionRequest(risk_event_id=hold_res["id"], action="report_red_label"),
                user=moc_owner,
                db=db,
            )
            self.assertTrue(rep_res["ok"])
            self.assertEqual(rep_res["red_label_status"], "pending")

            adm_ov = read_admin_overview(user=admin_u, db=db)
            cand = next((r for r in adm_ov["red_labels"] if r["account_number"] == scam_acct), None)
            self.assertIsNotNone(cand)

            dec_res = decide_red_label_endpoint(
                candidate_id=cand["id"],
                payload=RedLabelDecisionRequest(decision="approve"),
                user=admin_u,
                db=db,
            )
            self.assertTrue(dec_res["ok"])

            # Cross-merchant test: Retail shop creates invoice using scam_acct -> CFO pay_payable MUST block 403!
            ret_inv = add_invoice(
                payload=PayableCreateRequest(
                    supplier_name="NCC Lạ",
                    amount=3_000_000,
                    account_number=scam_acct,
                    account_holder="NGUYEN VAN BAO",
                ),
                user=retail_owner,
                db=db,
            )
            with self.assertRaises(HTTPException) as block_ctx:
                pay_invoice(
                    invoice_id=ret_inv["invoice_id"],
                    payload=None,
                    x_idempotency_key="red-cross-block",
                    user=retail_owner,
                    db=db,
                )
            self.assertEqual(block_ctx.exception.status_code, 403)
            self.assertIn("Nhãn Đỏ", block_ctx.exception.detail)

            # 5. Circular Hard-Negative verify_and_pay -> updates invoice & pays via CFO!
            bao_inv = next(
                i for i in read_cfo_dashboard(user=moc_owner, db=db)["payables"] if i["supplier_name"] == "Bao Bì Xanh Sài Gòn"
            )
            hn_bao = check_vendor_payment(
                payload=VendorCheckRequest(
                    invoice_id=bao_inv["id"],
                    supplier_name="Bao Bì Xanh Sài Gòn",
                    account_number="223344556677",
                    account_holder="BAO BI XANH",
                    bank_name="ACB",
                    amount=bao_inv["amount"],
                ),
                user=moc_owner,
                db=db,
            )
            self.assertEqual(hn_bao["decision"], "CAUTION")
            w_before = read_cfo_dashboard(user=moc_owner, db=db)["balances"]["wallet_balance"]
            vp_res = act_on_vendor_risk(
                payload=VendorRiskActionRequest(risk_event_id=hn_bao["id"], action="verify_and_pay"),
                user=moc_owner,
                db=db,
            )
            self.assertTrue(vp_res["ok"])
            self.assertEqual(vp_res["dashboard"]["balances"]["wallet_balance"], w_before - bao_inv["amount"])
        finally:
            db.close()

    def test_02_loop_b_staff_pos_mule_trap_treeshap_and_refund_lock(self) -> None:
        from backend.api.v1.cfo import read_cfo_dashboard
        from backend.api.v1.ml_audit import get_ml_audit, set_refund_lock
        from backend.api.v1.staff import create_pos_refund, create_pos_sale, get_shift_overview
        from backend.schemas.safety import RefundLockToggleRequest
        from backend.schemas.staff import StaffRefundCreateRequest, StaffSaleCreateRequest

        db = self.db_mod.SessionLocal()
        try:
            moc_owner = self._get_user(db, "owner@moc.vn")
            moc_staff = self._get_user(db, "staff@moc.vn")

            # 1. Staff records MoMo QR sale -> immediately updates Owner's CFO wallet
            w0 = read_cfo_dashboard(user=moc_owner, db=db)["balances"]["wallet_balance"]
            sale_res = create_pos_sale(
                payload=StaffSaleCreateRequest(
                    amount=220_000,
                    channel="momo_qr",
                    counterparty="Khách Bàn 09",
                    account_number="MOMO-0905556677",
                    note="2 Matcha + 1 Bánh",
                ),
                user=moc_staff,
                db=db,
            )
            self.assertTrue(sale_res["ok"])
            ord_id = sale_res["order_id"]
            self.assertEqual(read_cfo_dashboard(user=moc_owner, db=db)["balances"]["wallet_balance"], w0 + 220_000)

            # Confirm Staff shift response does NOT leak wallet_balance or ttt_balance
            shift = get_shift_overview(user=moc_staff, db=db)
            self.assertNotIn("wallet_balance", shift["merchant"])
            self.assertNotIn("ttt_balance", shift)

            # 2. Mule-Trap Guard: QR order refunded to 3rd-party bank STK -> HOLD & wallet untouched!
            w1 = read_cfo_dashboard(user=moc_owner, db=db)["balances"]["wallet_balance"]
            mule_res = create_pos_refund(
                payload=StaffRefundCreateRequest(
                    original_entry_id=ord_id,
                    amount=220_000,
                    refund_channel="bank_transfer",
                    dest_account_number="998877665544",
                    refund_reason="Nhờ hoàn qua STK khác",
                    device_id="POS_LA_CA_DEM",
                    entry_time="22:15",
                ),
                user=moc_staff,
                db=db,
            )
            self.assertTrue(mule_res["blocked"])
            self.assertEqual(mule_res["risk_event"]["decision"], "HOLD")
            self.assertGreater(len(mule_res["treeshap"]), 0)
            self.assertEqual(read_cfo_dashboard(user=moc_owner, db=db)["balances"]["wallet_balance"], w1)

            # 3. Hard Negative: valid late-evening refund back to EXACT source QR STK -> ALLOW!
            valid_res = create_pos_refund(
                payload=StaffRefundCreateRequest(
                    original_entry_id=ord_id,
                    amount=220_000,
                    refund_channel="momo_qr",
                    dest_account_number="MOMO-0905556677",
                    refund_reason="Khách đổi ý trước khi pha",
                    device_id="POS_CHINH_01",
                    entry_time="22:20",
                ),
                user=moc_staff,
                db=db,
            )
            self.assertFalse(valid_res["blocked"])
            self.assertEqual(valid_res["risk_event"]["decision"], "ALLOW")
            self.assertEqual(read_cfo_dashboard(user=moc_owner, db=db)["balances"]["wallet_balance"], w1 - 220_000)

            # 4. Owner toggles Refund Lock -> Staff refund immediately returns HTTP 403!
            lock_on = set_refund_lock(payload=RefundLockToggleRequest(locked=True), user=moc_owner, db=db)
            self.assertTrue(lock_on["refund_lock"])

            with self.assertRaises(HTTPException) as lock_err:
                create_pos_refund(
                    payload=StaffRefundCreateRequest(
                        original_entry_id=None,
                        amount=450_000,
                        refund_channel="cash",
                        entry_time="22:30",
                    ),
                    user=moc_staff,
                    db=db,
                )
            self.assertEqual(lock_err.exception.status_code, 403)

            # 5. ML Audit Report contains live events + Time-split & Merchant-split metrics + FCA caveat
            audit = get_ml_audit(user=moc_owner, db=db)
            self.assertGreater(len(audit["refund_events"]), 0)
            bench = audit["offline_benchmark"]
            self.assertGreater(bench["time_split"]["pr_auc"], 0.8)
            self.assertGreater(bench["merchant_split"]["pr_auc"], 0.8)
            self.assertIn("Shadow Mode", bench["fca_caveat"])

            # Reset lock
            set_refund_lock(payload=RefundLockToggleRequest(locked=False), user=moc_owner, db=db)
        finally:
            db.close()

    def test_03_loop_c_context_grounded_scam_check_and_feedback(self) -> None:
        from backend.api.v1.b2b_shield import scan_message, update_event_feedback
        from backend.schemas.safety import RiskFeedbackRequest, ScamMessageCheckRequest

        db = self.db_mod.SessionLocal()
        try:
            moc_owner = self._get_user(db, "owner@moc.vn")

            # 1. Fake Tax + .apk -> HOLD & context_facts cite live CFO revenue vs 1B threshold
            scam_res = scan_message(
                payload=ScamMessageCheckRequest(
                    sender_info="Zalo: Cán bộ Thuế KV",
                    message_text="Cục Thuế thông báo vượt ngưỡng 1 tỷ, nộp phạt trong 2 giờ qua thuedientu-2026.vip/etax.apk hoặc STK 999888777666.",
                ),
                user=moc_owner,
                db=db,
            )
            self.assertEqual(scam_res["decision"], "HOLD")
            self.assertGreater(len(scam_res["context_facts"]), 0)
            self.assertTrue(any("NĐ 68" in f for f in scam_res["context_facts"]))

            # 2. Hard Negative: Official eTax .gov.vn reminder -> ALLOW!
            real_res = scan_message(
                payload=ScamMessageCheckRequest(
                    sender_info="eTax Brandname",
                    message_text="Tổng cục Thuế: Nhắc nhở kỳ kê khai Quý 4/2026 tại thuedientu.gdt.gov.vn trước 31/01/2027.",
                ),
                user=moc_owner,
                db=db,
            )
            self.assertEqual(real_res["decision"], "ALLOW")

            # 3. Owner feedback loop records false_positive / confirmed_fraud
            fb = update_event_feedback(
                event_id=scam_res["id"],
                payload=RiskFeedbackRequest(feedback="confirmed_fraud"),
                user=moc_owner,
                db=db,
            )
            self.assertTrue(fb["ok"])
            self.assertEqual(fb["event"]["owner_feedback"], "confirmed_fraud")
            self.assertEqual(scam_res["text_model_source"], "ml_pipeline/artifacts/scam_text_clf.pkl")
        finally:
            db.close()

    def test_04_dev_reset_preserves_custom_shop_and_trained_artifacts_loaded(self) -> None:
        from backend.api.v1.auth import register_merchant_owner
        from backend.api.v1.cfo import read_cfo_dashboard, sweep_ttt
        from backend.api.v1.router import ResetDemoRequest, read_system_env, reset_demo_endpoint
        from backend.models.entities import Merchant, User
        from backend.schemas.cfo import SweepRequest
        from backend.schemas.common import RegisterRequest
        from backend.services.refund_ml_engine import get_refund_ml_bundle

        # 1. Confirm pre-trained ML artifact is loaded
        bundle = get_refund_ml_bundle()
        self.assertEqual(bundle.model_source, "ml_pipeline/artifacts/refund_xgb.json")

        db = self.db_mod.SessionLocal()
        try:
            # 2. Register a custom user shop -> must NOT be affected by demo reset
            reg = register_merchant_owner(
                RegisterRequest(
                    email="customshop@resettest.vn",
                    password="Password123",
                    full_name="Trần Bảo",
                    merchant_name="Tiệm Bánh Custom",
                    industry="an_uong",
                    city="TP.HCM",
                ),
                db,
            )
            custom_mid = reg.user.merchant_id
            custom_user = db.query(User).filter(User.id == reg.user.id).first()

            # Mutate demo shop cafe_moc (sweep 5M to TTT)
            moc_owner = self._get_user(db, "owner@moc.vn")
            d0 = read_cfo_dashboard(user=moc_owner, db=db)
            sweep_ttt(
                payload=SweepRequest(direction="in_to_ttt", amount=5_000_000, hold_days=14),
                x_idempotency_key="reset-check-1",
                user=moc_owner,
                db=db,
            )
            self.assertNotEqual(
                read_cfo_dashboard(user=moc_owner, db=db)["balances"]["ttt_balance"],
                42_000_000.0,
            )

            # 3. Custom shop cannot be passed to reset-demo (400)
            with self.assertRaises(HTTPException) as bad_mid:
                reset_demo_endpoint(payload=ResetDemoRequest(merchant_id=custom_mid), db=db)
            self.assertEqual(bad_mid.exception.status_code, 400)

            # 4. Full reset restores cafe_moc to 68.5M / 42M and preserves custom shop!
            env_info = read_system_env()
            self.assertTrue(env_info["demo_reset_enabled"])
            r_ok = reset_demo_endpoint(payload=ResetDemoRequest(merchant_id=None), db=db)
            self.assertTrue(r_ok["ok"])

            d_after = read_cfo_dashboard(user=moc_owner, db=db)
            self.assertEqual(d_after["balances"]["wallet_balance"], 68_500_000.0)
            self.assertEqual(d_after["balances"]["ttt_balance"], 42_000_000.0)
            self.assertIsNotNone(db.query(Merchant).filter(Merchant.id == custom_mid).first())
            self.assertEqual(read_cfo_dashboard(user=custom_user, db=db)["merchant"]["name"], "Tiệm Bánh Custom")

            # 5. Non-dev environment guard returns 403
            prev_env = os.environ.get("APP_ENV")
            os.environ["APP_ENV"] = "production"
            try:
                with self.assertRaises(HTTPException) as prod_err:
                    reset_demo_endpoint(payload=ResetDemoRequest(merchant_id=None), db=db)
                self.assertEqual(prod_err.exception.status_code, 403)
            finally:
                if prev_env is None:
                    os.environ.pop("APP_ENV", None)
                else:
                    os.environ["APP_ENV"] = prev_env
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
