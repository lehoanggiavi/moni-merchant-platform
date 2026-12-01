"""Comprehensive tests for Step #1: Industry-Adaptive CFO Core."""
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


class IndustryCfoTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        db_file = Path(cls._tmpdir.name) / "cfo_test.db"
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

    def test_01_three_industry_profiles_and_categories(self) -> None:
        from backend.api.v1.cfo import read_cfo_dashboard

        db = self.db_mod.SessionLocal()
        try:
            # 1. F&B (cafe_moc): 4 groups, customer_debt_book=False
            fb_user = self._get_user(db, "owner@moc.vn")
            fb_dash = read_cfo_dashboard(user=fb_user, db=db)
            self.assertEqual(fb_dash["profile"]["code"], "an_uong")
            self.assertFalse(fb_dash["profile"]["features"]["customer_debt_book"])
            fb_codes = [g["code"] for g in fb_dash["payables_by_group"]]
            self.assertEqual(fb_codes, ["nguyen_lieu", "bao_bi", "luong", "mat_bang"])

            # 2. Retail (taphoa_giahung): customer_debt_book=True with unpaid debts
            ret_user = self._get_user(db, "taphoa@giahung.vn")
            ret_dash = read_cfo_dashboard(user=ret_user, db=db)
            self.assertEqual(ret_dash["profile"]["code"], "ban_le")
            self.assertTrue(ret_dash["profile"]["features"]["customer_debt_book"])
            self.assertGreater(ret_dash["total_customer_receivables"], 0)

            # 3. Service (spa_anyen): deposit_escrow=True & escrow locked in formula
            srv_user = self._get_user(db, "spa@anyen.vn")
            srv_dash = read_cfo_dashboard(user=srv_user, db=db)
            self.assertEqual(srv_dash["profile"]["code"], "dich_vu")
            self.assertTrue(srv_dash["profile"]["features"]["deposit_escrow"])
            self.assertEqual(srv_dash["formula"]["escrow_deposit_locked"], 16_500_000.0)
        finally:
            db.close()

    def test_02_ttt_sweep_and_idempotency(self) -> None:
        from backend.api.v1.cfo import read_cfo_dashboard, sweep_ttt
        from backend.schemas.cfo import SweepRequest

        db = self.db_mod.SessionLocal()
        try:
            fb_user = self._get_user(db, "owner@moc.vn")
            d0 = read_cfo_dashboard(user=fb_user, db=db)
            w0 = d0["balances"]["wallet_balance"]
            t0 = d0["balances"]["ttt_balance"]

            req = SweepRequest(direction="in_to_ttt", amount=5_000_000, hold_days=14)
            res1 = sweep_ttt(payload=req, x_idempotency_key="sweep-key-1", user=fb_user, db=db)
            self.assertEqual(res1["wallet_balance"], w0 - 5_000_000)
            self.assertEqual(res1["ttt_balance"], t0 + 5_000_000)
            self.assertGreater(res1["est_yield"], 0)

            # Retry with SAME idempotency key -> must NOT deduct a second 5M!
            res2 = sweep_ttt(payload=req, x_idempotency_key="sweep-key-1", user=fb_user, db=db)
            self.assertEqual(res2["wallet_balance"], w0 - 5_000_000)
            self.assertEqual(res2["ttt_balance"], t0 + 5_000_000)

            with self.assertRaises(HTTPException) as bad_ctx:
                sweep_ttt(
                    payload=SweepRequest(direction="in_to_ttt", amount=999_000_000),
                    x_idempotency_key="sweep-key-bad",
                    user=fb_user,
                    db=db,
                )
            self.assertEqual(bad_ctx.exception.status_code, 400)
        finally:
            db.close()

    def test_03_create_and_pay_payable(self) -> None:
        from backend.api.v1.cfo import add_invoice, pay_invoice, read_cfo_dashboard
        from backend.schemas.cfo import PayableCreateRequest

        db = self.db_mod.SessionLocal()
        try:
            fb_user = self._get_user(db, "owner@moc.vn")
            w0 = read_cfo_dashboard(user=fb_user, db=db)["balances"]["wallet_balance"]

            created = add_invoice(
                payload=PayableCreateRequest(
                    supplier_name="Xưởng Ly Giấy Mới",
                    amount=2_500_000,
                    expense_group="bao_bi",
                ),
                user=fb_user,
                db=db,
            )
            iid = created["invoice_id"]

            paid = pay_invoice(invoice_id=iid, payload=None, x_idempotency_key="pay-inv-1", user=fb_user, db=db)
            self.assertTrue(paid["ok"])
            self.assertEqual(paid["dashboard"]["balances"]["wallet_balance"], w0 - 2_500_000)

            # Paying same invoice with different key returns 400
            with self.assertRaises(HTTPException) as dup_ctx:
                pay_invoice(invoice_id=iid, payload=None, x_idempotency_key="pay-inv-2", user=fb_user, db=db)
            self.assertEqual(dup_ctx.exception.status_code, 400)
        finally:
            db.close()

    def test_04_retail_customer_debt_collect_via_momo(self) -> None:
        from backend.api.v1.cfo import add_customer_debt, collect_debt, read_cfo_dashboard
        from backend.schemas.cfo import CustomerDebtCollectRequest, CustomerDebtCreateRequest

        db = self.db_mod.SessionLocal()
        try:
            ret_user = self._get_user(db, "taphoa@giahung.vn")
            d0 = read_cfo_dashboard(user=ret_user, db=db)
            w0 = d0["balances"]["wallet_balance"]
            r0 = d0["total_customer_receivables"]

            created = add_customer_debt(
                payload=CustomerDebtCreateRequest(customer_name="Anh Nam Tiệm Sửa Xe", amount=1_200_000, note="Bia & nước suối"),
                user=ret_user,
                db=db,
            )
            did = created["debt_id"]
            self.assertEqual(created["dashboard"]["total_customer_receivables"], r0 + 1_200_000)

            collected = collect_debt(
                debt_id=did,
                payload=CustomerDebtCollectRequest(payment_method="momo_qr"),
                user=ret_user,
                db=db,
            )
            self.assertTrue(collected["ok"])
            self.assertEqual(collected["dashboard"]["balances"]["wallet_balance"], w0 + 1_200_000)
            self.assertEqual(collected["dashboard"]["total_customer_receivables"], r0)
        finally:
            db.close()

    def test_05_service_escrow_and_online_cod_bucket(self) -> None:
        from backend.api.v1.auth import register_merchant_owner
        from backend.api.v1.cfo import adjust_merchant_reserve, read_cfo_dashboard
        from backend.models.entities import User
        from backend.schemas.cfo import ReserveAdjustRequest
        from backend.schemas.common import RegisterRequest

        db = self.db_mod.SessionLocal()
        try:
            # Service merchant receives deposit -> wallet increases AND escrow lock increases so idle cash doesn't jump
            srv_user = self._get_user(db, "spa@anyen.vn")
            before_srv = read_cfo_dashboard(user=srv_user, db=db)
            idle_before = before_srv["formula"]["idle_cash_available"]
            esc_before = before_srv["balances"]["escrow_deposit_balance"]

            res_dep = adjust_merchant_reserve(
                payload=ReserveAdjustRequest(action="deposit_in", amount=3_000_000),
                user=srv_user,
                db=db,
            )
            self.assertEqual(res_dep["dashboard"]["balances"]["escrow_deposit_balance"], esc_before + 3_000_000)
            self.assertEqual(res_dep["dashboard"]["formula"]["idle_cash_available"], idle_before)

            # Register a new online_cod shop -> verify COD bucket separates pending COD from cash on hand
            reg = register_merchant_owner(
                RegisterRequest(
                    email="shopcod@test.vn",
                    password="Password123",
                    full_name="Minh Thư",
                    merchant_name="Thời Trang Minh Thư COD",
                    industry="online_cod",
                    city="Hà Nội",
                ),
                db,
            )
            cod_user = db.query(User).filter(User.id == reg.user.id).first()
            d_cod0 = read_cfo_dashboard(user=cod_user, db=db)
            self.assertTrue(d_cod0["profile"]["features"]["cod_pending_bucket"])
            w_cod0 = d_cod0["balances"]["wallet_balance"]

            r_add = adjust_merchant_reserve(
                payload=ReserveAdjustRequest(action="cod_add", amount=4_500_000),
                user=cod_user,
                db=db,
            )
            self.assertEqual(r_add["dashboard"]["balances"]["cod_pending_balance"], 4_500_000)
            self.assertEqual(r_add["dashboard"]["balances"]["wallet_balance"], w_cod0)

            r_settle = adjust_merchant_reserve(
                payload=ReserveAdjustRequest(action="cod_settle", amount=4_500_000),
                user=cod_user,
                db=db,
            )
            self.assertEqual(r_settle["dashboard"]["balances"]["cod_pending_balance"], 0.0)
            self.assertEqual(r_settle["dashboard"]["balances"]["wallet_balance"], w_cod0 + 4_500_000)
        finally:
            db.close()

    def test_06_contextual_staff_switch_and_consumer_two_way_flows(self) -> None:
        from backend.api.v1.auth import switch_to_staff_mode
        from backend.api.v1.cfo import read_cfo_dashboard
        from backend.api.v1.consumer import pay_retail_debt, pay_service_deposit, qr_pay, read_consumer_home
        from backend.schemas.consumer import QrPayRequest, ServiceDepositRequest

        db = self.db_mod.SessionLocal()
        try:
            # 1. Contextual staff switch: F&B allowed, Retail rejected (400)
            fb_owner = self._get_user(db, "owner@moc.vn")
            sw = switch_to_staff_mode(owner_user=fb_owner, db=db)
            self.assertEqual(sw.user.role, "staff")
            self.assertEqual(sw.user.merchant_id, "cafe_moc")

            ret_owner = self._get_user(db, "taphoa@giahung.vn")
            with self.assertRaises(HTTPException) as ctx_ret:
                switch_to_staff_mode(owner_user=ret_owner, db=db)
            self.assertEqual(ctx_ret.exception.status_code, 400)

            # 2. Consumer User 2-way flows into Merchant CFO
            consumer = self._get_user(db, "user@momo.vn")
            c_home0 = read_consumer_home(user=consumer, db=db)
            c_bal0 = c_home0["user"]["personal_balance"]
            self.assertGreater(len(c_home0["unpaid_debts"]), 0)

            # 2a. QR Pay -> cafe_moc
            moc_w0 = read_cfo_dashboard(user=fb_owner, db=db)["balances"]["wallet_balance"]
            qr_res = qr_pay(
                payload=QrPayRequest(merchant_id="cafe_moc", amount=185_000, note="Combo 3 ly"),
                user=consumer,
                db=db,
            )
            self.assertEqual(qr_res["home"]["user"]["personal_balance"], c_bal0 - 185_000)
            self.assertEqual(read_cfo_dashboard(user=fb_owner, db=db)["balances"]["wallet_balance"], moc_w0 + 185_000)

            # 2b. Pay retail debt -> taphoa_giahung
            target_debt = c_home0["unpaid_debts"][0]
            ret_w0 = read_cfo_dashboard(user=ret_owner, db=db)["balances"]["wallet_balance"]
            debt_res = pay_retail_debt(debt_id=target_debt["id"], user=consumer, db=db)
            self.assertTrue(debt_res["ok"])
            self.assertEqual(
                read_cfo_dashboard(user=ret_owner, db=db)["balances"]["wallet_balance"],
                ret_w0 + target_debt["amount"],
            )

            # 2c. Send deposit -> spa_anyen (both wallet & escrow increase equally, idle cash unchanged!)
            spa_owner = self._get_user(db, "spa@anyen.vn")
            spa_before = read_cfo_dashboard(user=spa_owner, db=db)
            dep_res = pay_service_deposit(
                payload=ServiceDepositRequest(merchant_id="spa_anyen", amount=1_000_000, service_note="Cọc uốn tóc"),
                user=consumer,
                db=db,
            )
            self.assertTrue(dep_res["ok"])
            spa_after = read_cfo_dashboard(user=spa_owner, db=db)
            self.assertEqual(
                spa_after["balances"]["escrow_deposit_balance"],
                spa_before["balances"]["escrow_deposit_balance"] + 1_000_000,
            )
            self.assertEqual(
                spa_after["formula"]["idle_cash_available"],
                spa_before["formula"]["idle_cash_available"],
            )

            # 2d. Consumer sees 'is_mine=True' on her own debt
            c_home1 = read_consumer_home(user=consumer, db=db)
            self.assertIn("is_mine", c_home1["unpaid_debts"][0])
        finally:
            db.close()

    def test_07_hard_escrow_guard_itemized_deposits_and_cod_batches(self) -> None:
        from backend.api.v1.cfo import (
            add_cod_batch,
            add_deposit,
            complete_deposit,
            read_cfo_dashboard,
            refund_deposit,
            settle_batch,
            sweep_ttt,
        )
        from backend.schemas.cfo import CodBatchCreateRequest, DepositCreateRequest, SweepRequest

        db = self.db_mod.SessionLocal()
        try:
            # 1. Service Shop: Hard Escrow Guard blocks sweeping into locked customer deposits!
            spa_owner = self._get_user(db, "spa@anyen.vn")
            spa_d0 = read_cfo_dashboard(user=spa_owner, db=db)
            spendable = spa_d0["balances"]["spendable_wallet"]
            total_wallet = spa_d0["balances"]["wallet_balance"]
            self.assertLess(spendable, total_wallet)

            with self.assertRaises(HTTPException) as lock_err:
                sweep_ttt(
                    payload=SweepRequest(direction="in_to_ttt", amount=spendable + 1_000_000),
                    x_idempotency_key="escrow-guard-test",
                    user=spa_owner,
                    db=db,
                )
            self.assertEqual(lock_err.exception.status_code, 400)
            self.assertIn("tiền cọc", lock_err.exception.detail)

            # Create itemized deposit -> complete unlocks escrow, refund deducts wallet & unlocks
            d_create = add_deposit(
                payload=DepositCreateRequest(customer_name="Chị Hoa", service_name="Nhuộm Balayage", amount=2_000_000),
                user=spa_owner,
                db=db,
            )
            dep_id = d_create["deposit_id"]
            d_comp = complete_deposit(deposit_id=dep_id, user=spa_owner, db=db)
            self.assertEqual(
                d_comp["dashboard"]["balances"]["escrow_deposit_balance"],
                spa_d0["balances"]["escrow_deposit_balance"],
            )

            d_create2 = add_deposit(
                payload=DepositCreateRequest(customer_name="Anh Minh", service_name="Cắt tạo kiểu VIP", amount=500_000),
                user=spa_owner,
                db=db,
            )
            w_before_ref = d_create2["dashboard"]["balances"]["wallet_balance"]
            d_ref = refund_deposit(deposit_id=d_create2["deposit_id"], user=spa_owner, db=db)
            self.assertEqual(d_ref["dashboard"]["balances"]["wallet_balance"], w_before_ref - 500_000)

            # 2. Online COD Shop: Gross - Fee = Net + Forecast projection + Settle
            cod_owner = self._get_user(db, "online@linhcod.vn")
            cod_d0 = read_cfo_dashboard(user=cod_owner, db=db)
            self.assertEqual(cod_d0["profile"]["code"], "online_cod")
            self.assertEqual(cod_d0["balances"]["cod_pending_balance"], 19_210_000.0)
            # Forecast day +2 receives TikTok Shop net 9,860,000 + direct daily rev
            self.assertGreater(cod_d0["forecast"]["days"][1]["inflow"], 9_000_000.0)

            cb_new = add_cod_batch(
                payload=CodBatchCreateRequest(platform_name="Lazada", order_count=10, gross_amount=5_000_000, fee_amount=600_000),
                user=cod_owner,
                db=db,
            )
            self.assertEqual(cb_new["dashboard"]["balances"]["cod_pending_balance"], 19_210_000.0 + 4_400_000.0)
            w_cod_before = cb_new["dashboard"]["balances"]["wallet_balance"]
            cb_settled = settle_batch(batch_id=cb_new["batch_id"], user=cod_owner, db=db)
            self.assertEqual(cb_settled["dashboard"]["balances"]["cod_pending_balance"], 19_210_000.0)
            self.assertEqual(cb_settled["dashboard"]["balances"]["wallet_balance"], w_cod_before + 4_400_000.0)
        finally:
            db.close()

    def test_08_critical_deficit_never_reports_safe_and_plan_resimulation(self) -> None:
        from backend.api.v1.cfo import add_invoice, read_cfo_dashboard, sweep_ttt
        from backend.api.v1.copilot import apply_plan_endpoint, ask_copilot, parse_quick_cash
        from backend.schemas.cfo import PayableCreateRequest, SweepRequest
        from backend.schemas.copilot import ApplyPlanRequest, CopilotAskRequest, PlanStepSchema, QuickCashRequest

        db = self.db_mod.SessionLocal()
        try:
            fb_user = self._get_user(db, "owner@moc.vn")

            # 1. Reproduce user bug: add 200M payable + drain remaining TTT -> forecast MUST be negative
            add_invoice(
                payload=PayableCreateRequest(
                    supplier_name="Máy Pha Espresso Công Nghiệp 200tr",
                    amount=200_000_000,
                    expense_group="mat_bang",
                ),
                user=fb_user,
                db=db,
            )

            # Check partial TTT first (ttt > 0 but < deficit)
            dash_partial = read_cfo_dashboard(user=fb_user, db=db)
            self.assertLess(dash_partial["forecast"]["min_projected_wallet"], 0)
            if dash_partial["balances"]["ttt_balance"] > 0 and dash_partial["balances"]["ttt_balance"] < abs(dash_partial["forecast"]["min_projected_wallet"]):
                self.assertEqual(dash_partial["agent_action"]["mode"], "critical_deficit_partial_ttt")
                self.assertEqual(dash_partial["agent_action"]["severity"], "danger")
                self.assertGreater(dash_partial["agent_action"]["remaining_gap_after_ttt"], 0)

            # Drain 100% of remaining TTT
            rem_ttt = dash_partial["balances"]["ttt_balance"]
            if rem_ttt > 0:
                sweep_ttt(
                    payload=SweepRequest(direction="out_to_wallet", amount=rem_ttt, hold_days=7),
                    x_idempotency_key="drain-all-ttt-test",
                    user=fb_user,
                    db=db,
                )

            dash_zero_ttt = read_cfo_dashboard(user=fb_user, db=db)
            self.assertEqual(dash_zero_ttt["balances"]["ttt_balance"], 0.0)
            self.assertLess(dash_zero_ttt["forecast"]["min_projected_wallet"], 0.0)
            self.assertEqual(dash_zero_ttt["agent_action"]["mode"], "critical_deficit")
            self.assertEqual(dash_zero_ttt["agent_action"]["severity"], "danger")
            self.assertNotIn("an toàn", dash_zero_ttt["agent_action"]["title"].lower())
            self.assertEqual(dash_zero_ttt["forecast"]["model_meta"]["method"], "historical_ewma_dow")

            # 2. Hybrid Planner proposes verified multi-option plans & re-simulates each option
            plan_res = ask_copilot(
                payload=CopilotAskRequest(question="Tuần tới trả lương và nhập hàng, xử lý khoản âm 200tr sao cho không hụt?"),
                user=fb_user,
                db=db,
            )
            self.assertTrue(plan_res["ok"])
            self.assertGreater(len(plan_res["options"]), 0)
            best_opt = plan_res["options"][0]
            self.assertIn("simulation", best_opt)
            self.assertTrue(best_opt["simulation"]["solves_deficit"])
            self.assertGreaterEqual(best_opt["simulation"]["after"]["min_projected_wallet"], 0.0)

            # 3. Apply the approved plan -> verify live CFO deficit is resolved!
            steps_req = [
                PlanStepSchema(
                    priority=s["priority"],
                    action_type=s["action_type"],
                    target_id=s.get("target_id"),
                    amount=s.get("amount"),
                    defer_days=s.get("defer_days"),
                    deadline=s.get("deadline", ""),
                    why=s.get("why", ""),
                )
                for s in best_opt["steps"]
                if s.get("feasible", True)
            ]
            applied = apply_plan_endpoint(
                payload=ApplyPlanRequest(option_title=best_opt["title"], steps=steps_req),
                user=fb_user,
                db=db,
            )
            self.assertTrue(applied["ok"])
            self.assertGreaterEqual(applied["dashboard"]["forecast"]["min_projected_wallet"], 0.0)

            # 4. Voice Quick Cash updates live wallet & ledger
            w_before_qc = applied["dashboard"]["balances"]["wallet_balance"]
            qc_res = parse_quick_cash(
                payload=QuickCashRequest(utterance="Bán cà phê 1tr8 QR"),
                user=fb_user,
                db=db,
            )
            self.assertTrue(qc_res["ok"])
            self.assertEqual(qc_res["amount"], 1_800_000.0)
            self.assertEqual(qc_res["dashboard"]["balances"]["wallet_balance"], w_before_qc + 1_800_000.0)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
