"""Audit tests for Safety (b2b_shield / ml_audit / staff) <-> CFO <-> Admin linkage via real HTTP & DB."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class SafetyCfoAdminAuditTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_env = {
            k: os.environ.get(k)
            for k in ("MONI_TODAY", "APP_ENV", "JWT_SECRET_KEY")
        }
        os.environ["MONI_TODAY"] = "2026-11-26"
        os.environ["APP_ENV"] = "development"
        os.environ["JWT_SECRET_KEY"] = "moni-audit-test-secret-key-at-least-32-chars"

        self._tmpdir = tempfile.TemporaryDirectory()
        db_file = Path(self._tmpdir.name) / "safety_cfo_admin_audit.db"

        import backend.core.database as db_mod
        from backend.main import create_app
        from backend.services.bootstrap_service import ensure_dev_seed

        self.db_mod = db_mod
        db_mod.reconfigure_database(f"sqlite:///{db_file.as_posix()}")
        db_mod.init_database()
        db = db_mod.SessionLocal()
        try:
            ensure_dev_seed(db)
        finally:
            db.close()

        self._client_cm = TestClient(create_app())
        self.client = self._client_cm.__enter__()

    def tearDown(self) -> None:
        self._client_cm.__exit__(None, None, None)
        self.db_mod.engine.dispose()
        self._tmpdir.cleanup()
        for k, v in self._prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _login(self, email: str, password: str) -> dict[str, str]:
        resp = self.client.post("/api/v1/auth/login", json={"email": email, "password": password})
        self.assertEqual(resp.status_code, 200, resp.text)
        token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    # ------------------------------------------------------------------
    # Group A: Real HTTP Auth/RBAC, Cross-Merchant Isolation & Baseline
    # ------------------------------------------------------------------
    def test_01_http_auth_and_rbac_boundaries_across_safety_cfo_admin(self) -> None:
        from backend.core.config import get_settings

        # 1. Unauthenticated requests -> 401
        for path in ("/api/v1/shield/overview", "/api/v1/cfo/dashboard", "/api/v1/admin/overview"):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 401, f"Expected 401 on {path}, got {r.status_code}")

        # 2. Expired JWT -> 401
        cfg = get_settings()
        now = datetime.now(timezone.utc)
        expired_tok = jwt.encode(
            {
                "sub": "owner@moc.vn",
                "role": "owner",
                "merchant_id": "cafe_moc",
                "iat": int((now - timedelta(minutes=30)).timestamp()),
                "exp": int((now - timedelta(minutes=10)).timestamp()),
            },
            cfg.jwt_secret_key,
            algorithm=cfg.jwt_algorithm,
        )
        expired_headers = {"Authorization": f"Bearer {expired_tok}"}
        self.assertEqual(self.client.get("/api/v1/shield/overview", headers=expired_headers).status_code, 401)
        self.assertEqual(self.client.post("/api/v1/cfo/invoices/1/pay", headers=expired_headers).status_code, 401)

        # 3. Role boundaries
        staff_h = self._login("staff@moc.vn", "Moni@2026")
        for method, path in (
            ("GET", "/api/v1/shield/overview"),
            ("GET", "/api/v1/cfo/dashboard"),
            ("GET", "/api/v1/ml/audit"),
            ("POST", "/api/v1/ml/refund-lock"),
            ("GET", "/api/v1/admin/overview"),
            ("GET", "/api/v1/admin/red-labels"),
        ):
            r = self.client.request(method, path, headers=staff_h)
            self.assertEqual(r.status_code, 403, f"Staff should get 403 on {method} {path}, got {r.status_code}")

        owner_h = self._login("owner@moc.vn", "Moni@2026")
        for method, path, body in (
            ("GET", "/api/v1/admin/overview", None),
            ("GET", "/api/v1/admin/risk-events", None),
            ("GET", "/api/v1/admin/red-labels", None),
            ("POST", "/api/v1/admin/red-labels/1/decision", {"decision": "approve"}),
            ("PUT", "/api/v1/admin/tax-config", {"threshold": 1_000_000_000, "cash_expense_limit": 5_000_000}),
        ):
            r = self.client.request(method, path, json=body, headers=owner_h)
            self.assertEqual(r.status_code, 403, f"Owner should get 403 on {method} {path}, got {r.status_code}")

        admin_h = self._login("admin@momo.vn", "Admin@2026")
        for path in ("/api/v1/shield/overview", "/api/v1/cfo/dashboard", "/api/v1/staff/shift"):
            r = self.client.get(path, headers=admin_h)
            self.assertEqual(r.status_code, 403, f"Admin should get 403 on {path}, got {r.status_code}")

        consumer_h = self._login("user@momo.vn", "Moni@2026")
        for path in (
            "/api/v1/shield/overview",
            "/api/v1/cfo/dashboard",
            "/api/v1/admin/overview",
            "/api/v1/staff/shift",
        ):
            r = self.client.get(path, headers=consumer_h)
            self.assertEqual(r.status_code, 403, f"Consumer should get 403 on {path}, got {r.status_code}")

    def test_02_http_cross_merchant_idor_isolation(self) -> None:
        from backend.models.entities import LedgerEntry

        owner_a_h = self._login("owner@moc.vn", "Moni@2026")
        owner_b_h = self._login("taphoa@giahung.vn", "Moni@2026")
        staff_a_h = self._login("staff@moc.vn", "Moni@2026")

        dash_b0 = self.client.get("/api/v1/cfo/dashboard", headers=owner_b_h).json()
        b_wallet0 = dash_b0["balances"]["wallet_balance"]
        b_inv = next(p for p in dash_b0["payables"] if p["status"] == "pending")

        chk_b = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "invoice_id": b_inv["id"],
                "supplier_name": b_inv["supplier_name"],
                "invoice_code": b_inv["invoice_code"],
                "account_number": b_inv["account_number"],
                "account_holder": b_inv["account_holder"],
                "bank_name": b_inv["bank_name"],
                "amount": b_inv["amount"],
            },
            headers=owner_b_h,
        )
        self.assertEqual(chk_b.status_code, 200, chk_b.text)
        b_ev_id = chk_b.json()["id"]

        # Owner A cannot pay Owner B's invoice, act on Owner B's risk event, or submit feedback on it
        r_pay = self.client.post(f"/api/v1/cfo/invoices/{b_inv['id']}/pay", headers=owner_a_h)
        self.assertEqual(r_pay.status_code, 404, r_pay.text)

        r_act = self.client.post(
            "/api/v1/shield/vendor-action",
            json={"risk_event_id": b_ev_id, "action": "hold_for_verification"},
            headers=owner_a_h,
        )
        self.assertEqual(r_act.status_code, 404, r_act.text)

        r_fb = self.client.post(
            f"/api/v1/shield/events/{b_ev_id}/feedback",
            json={"feedback": "confirmed_fraud"},
            headers=owner_a_h,
        )
        self.assertEqual(r_fb.status_code, 404, r_fb.text)

        dash_b1 = self.client.get("/api/v1/cfo/dashboard", headers=owner_b_h).json()
        self.assertEqual(dash_b1["balances"]["wallet_balance"], b_wallet0)

        # Staff A cannot refund against a LedgerEntry belonging to Merchant B
        db = self.db_mod.SessionLocal()
        try:
            b_entry = (
                db.query(LedgerEntry)
                .filter(LedgerEntry.merchant_id == "taphoa_giahung", LedgerEntry.direction == "in")
                .first()
            )
            self.assertIsNotNone(b_entry)
            b_entry_id = b_entry.id
        finally:
            db.close()

        r_ref = self.client.post(
            "/api/v1/staff/refunds",
            json={
                "original_entry_id": b_entry_id,
                "amount": 50_000,
                "refund_channel": "cash",
                "refund_reason": "IDOR test",
            },
            headers=staff_a_h,
        )
        self.assertEqual(r_ref.status_code, 404, r_ref.text)

    def test_03_http_e2e_safety_cfo_admin_working_baseline(self) -> None:
        owner_a_h = self._login("owner@moc.vn", "Moni@2026")
        owner_b_h = self._login("taphoa@giahung.vn", "Moni@2026")
        admin_h = self._login("admin@momo.vn", "Admin@2026")

        dash0 = self.client.get("/api/v1/cfo/dashboard", headers=owner_a_h).json()
        inv = next(p for p in dash0["payables"] if p["invoice_code"] == "NL-2611")
        pending0 = dash0["formula"]["total_pending_payables"]
        min_proj0 = dash0["forecast"]["min_projected_wallet"]

        scam_acct = "776655443322"
        chk = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "invoice_id": inv["id"],
                "supplier_name": inv["supplier_name"],
                "invoice_code": inv["invoice_code"],
                "account_number": scam_acct,
                "account_holder": "NGUYEN VAN BAO",
                "bank_name": "MB Bank",
                "amount": inv["amount"],
                "request_message": "TK công ty bảo trì, chuyển gấp trong 15 phút sang STK cá nhân mới!",
            },
            headers=owner_a_h,
        )
        self.assertEqual(chk.status_code, 200, chk.text)
        chk_data = chk.json()
        self.assertEqual(chk_data["decision"], "HOLD")
        self.assertEqual(chk_data["pause_seconds"], 15)

        # Principle 1 & held_event preservation
        dash1 = self.client.get("/api/v1/cfo/dashboard", headers=owner_a_h).json()
        self.assertEqual(dash1["formula"]["total_pending_payables"], pending0)
        self.assertEqual(dash1["forecast"]["min_projected_wallet"], min_proj0)
        held_cfo = next(p for p in dash1["payables"] if p["id"] == inv["id"])
        self.assertEqual(held_cfo["status"], "on_hold_verification")

        ov = self.client.get("/api/v1/shield/overview", headers=owner_a_h).json()
        held_ov = next(p for p in ov["pending_invoices"] if p["id"] == inv["id"])
        self.assertEqual(held_ov["held_event"]["context"]["account_number"], scam_acct)

        # Direct pay on on_hold_verification invoice -> 409
        r_direct = self.client.post(
            f"/api/v1/cfo/invoices/{inv['id']}/pay",
            json={"pay_amount": inv["amount"], "payment_channel": "bank_transfer"},
            headers={**owner_a_h, "X-Idempotency-Key": "base-hold-409"},
        )
        self.assertEqual(r_direct.status_code, 409, r_direct.text)

        # Owner A reports Red Label
        r_rep = self.client.post(
            "/api/v1/shield/vendor-action",
            json={"risk_event_id": chk_data["id"], "action": "report_red_label"},
            headers=owner_a_h,
        )
        self.assertEqual(r_rep.status_code, 200, r_rep.text)
        self.assertEqual(r_rep.json()["red_label_status"], "pending")

        # Admin sees pending Red Label + HOLD RiskEvent with confirmed_fraud
        red_list = self.client.get("/api/v1/admin/red-labels", headers=admin_h).json()["items"]
        cand = next((r for r in red_list if r["account_number"] == scam_acct), None)
        self.assertIsNotNone(cand)
        self.assertEqual(cand["status"], "pending")

        adm_evs = self.client.get(
            "/api/v1/admin/risk-events?merchant_id=cafe_moc&decision=HOLD",
            headers=admin_h,
        ).json()["items"]
        matched_ev = next((e for e in adm_evs if e["id"] == chk_data["id"]), None)
        self.assertIsNotNone(matched_ev)
        self.assertEqual(matched_ev["owner_feedback"], "confirmed_fraud")

        # While pending, Owner B check is NOT red_label_blocked yet
        b_chk_before = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "supplier_name": "NCC Test Pending",
                "account_number": scam_acct,
                "account_holder": "NGUYEN VAN BAO",
                "amount": 2_000_000,
            },
            headers=owner_b_h,
        )
        self.assertEqual(b_chk_before.status_code, 200)
        self.assertNotEqual(b_chk_before.json()["scenario_code"], "red_label_blocked")
        self.assertLess(b_chk_before.json()["risk_score"], 100.0)

        # Admin approves Red Label -> cross-merchant creation + direct pay blocked!
        dec = self.client.post(
            f"/api/v1/admin/red-labels/{cand['id']}/decision",
            json={"decision": "approve"},
            headers=admin_h,
        )
        self.assertEqual(dec.status_code, 200, dec.text)

        b_add = self.client.post(
            "/api/v1/cfo/invoices",
            json={
                "supplier_name": "NCC Bị Chặn",
                "amount": 3_000_000,
                "account_number": scam_acct,
                "account_holder": "NGUYEN VAN BAO",
            },
            headers=owner_b_h,
        )
        self.assertEqual(b_add.status_code, 201, b_add.text)
        self.assertEqual(b_add.json()["safety_alert"]["decision"], "HOLD")
        self.assertEqual(b_add.json()["safety_alert"]["scenario_code"], "red_label_blocked")

        b_pay = self.client.post(
            f"/api/v1/cfo/invoices/{b_add.json()['invoice_id']}/pay",
            headers={**owner_b_h, "X-Idempotency-Key": "base-red-403"},
        )
        self.assertEqual(b_pay.status_code, 403, b_pay.text)

        # Hard-negative sanity: recurring MB-12 -> ALLOW
        rec = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "supplier_name": "Tiền Thuê Mặt Bằng Q.3",
                "invoice_code": "MB-12",
                "billing_period": "2026-12",
                "account_number": "007100223344",
                "account_holder": "TRAN HUU TAI",
                "bank_name": "Vietcombank",
                "amount": 15_000_000,
            },
            headers=owner_a_h,
        )
        self.assertEqual(rec.status_code, 200, rec.text)
        self.assertEqual(rec.json()["decision"], "ALLOW")
        self.assertEqual(rec.json()["scenario_code"], "scenario_4_valid_recurring")

    # ------------------------------------------------------------------
    # Group B: Defect-Reproducing Tests (F1 - F11) on Unmodified Code
    # ------------------------------------------------------------------
    def test_04_bug_f1_pay_confirmed_only_must_not_bypass_hold_duplicate_or_impersonation(self) -> None:
        from backend.models.entities import LedgerEntry

        owner_h = self._login("owner@moc.vn", "Moni@2026")
        w0 = self.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()["balances"]["wallet_balance"]

        # Case 1: Duplicate paid invoice code held in Safety -> pay_confirmed_only MUST reject
        dup_add = self.client.post(
            "/api/v1/cfo/invoices",
            json={
                "supplier_name": "Cà Phê Đà Lạt Roastery",
                "invoice_code": "NL-2610",
                "amount": 11_500_000,
                "account_number": "190344556677",
                "account_holder": "CONG TY CA PHE DA LAT",
                "bank_name": "Techcombank",
            },
            headers=owner_h,
        )
        self.assertEqual(dup_add.status_code, 201, dup_add.text)
        self.assertEqual(dup_add.json()["safety_alert"]["scenario_code"], "scenario_1_exact_duplicate_paid")
        dup_ev_id = dup_add.json()["safety_alert"]["event_id"]

        bypass_dup = self.client.post(
            "/api/v1/shield/vendor-action",
            json={"risk_event_id": dup_ev_id, "action": "pay_confirmed_only"},
            headers=owner_h,
        )
        self.assertIn(bypass_dup.status_code, (400, 409), f"F1 bypass allowed on duplicate HOLD: {bypass_dup.status_code} {bypass_dup.text}")
        w1 = self.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()["balances"]["wallet_balance"]
        self.assertEqual(w1, w0)

        # Case 2: Impersonation account held in Safety -> pay_confirmed_only MUST reject and NOT poison Vendor Memory
        imp_add = self.client.post(
            "/api/v1/cfo/invoices",
            json={
                "supplier_name": "Cà Phê Đà Lạt Roastery",
                "invoice_code": "NL-FAKE-IMP",
                "amount": 12_500_000,
                "account_number": "887766554433",
                "account_holder": "NGUYEN VAN BAO",
                "bank_name": "MB Bank",
            },
            headers=owner_h,
        )
        self.assertEqual(imp_add.status_code, 201, imp_add.text)
        self.assertEqual(imp_add.json()["safety_alert"]["scenario_code"], "scenario_5_b2b_impersonation")
        imp_ev_id = imp_add.json()["safety_alert"]["event_id"]

        bypass_imp = self.client.post(
            "/api/v1/shield/vendor-action",
            json={"risk_event_id": imp_ev_id, "action": "pay_confirmed_only"},
            headers=owner_h,
        )
        self.assertIn(bypass_imp.status_code, (400, 409), f"F1 bypass allowed on impersonation HOLD: {bypass_imp.status_code} {bypass_imp.text}")

        db = self.db_mod.SessionLocal()
        try:
            poisoned = (
                db.query(LedgerEntry)
                .filter(
                    LedgerEntry.merchant_id == "cafe_moc",
                    LedgerEntry.account_number == "887766554433",
                    LedgerEntry.is_verified_vendor.is_(True),
                )
                .first()
            )
            self.assertIsNone(poisoned, "F1 poisoned Vendor Memory with unverified impersonation STK!")
        finally:
            db.close()

    def test_05_bug_f2_verify_and_pay_on_scenario5_must_succeed_and_never_corrupt_original_stk(self) -> None:
        from backend.models.entities import SupplierInvoice

        owner_h = self._login("owner@moc.vn", "Moni@2026")
        dash0 = self.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()
        inv = next(p for p in dash0["payables"] if p["invoice_code"] == "NL-2611")
        orig_acct = inv["account_number"]

        chk = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "invoice_id": inv["id"],
                "supplier_name": inv["supplier_name"],
                "invoice_code": inv["invoice_code"],
                "account_number": "998811223344",
                "account_holder": "NGUYEN VAN BAO",
                "bank_name": "MB Bank",
                "amount": inv["amount"],
                "request_message": "Chuyển gấp sang STK mới trong 15 phút",
            },
            headers=owner_h,
        )
        self.assertEqual(chk.status_code, 200)
        self.assertEqual(chk.json()["decision"], "HOLD")
        hold_ev_id = chk.json()["id"]

        vp = self.client.post(
            "/api/v1/shield/vendor-action",
            json={"risk_event_id": hold_ev_id, "action": "verify_and_pay"},
            headers=owner_h,
        )

        db = self.db_mod.SessionLocal()
        try:
            inv_row = db.query(SupplierInvoice).filter(SupplierInvoice.id == inv["id"]).first()
            if vp.status_code != 200:
                self.assertEqual(
                    inv_row.account_number,
                    orig_acct,
                    f"F2 failed ({vp.status_code}) AND corrupted original STK to {inv_row.account_number}!",
                )
        finally:
            db.close()

        self.assertEqual(vp.status_code, 200, f"F2 verify_and_pay on Scenario #5 failed: {vp.status_code} {vp.text}")
        self.assertTrue(vp.json().get("ok"))

    def test_06_bug_f3_unverified_caution_invoice_must_not_poison_vendor_memory(self) -> None:
        owner_h = self._login("owner@moc.vn", "Moni@2026")
        new_stk = "555666777888"

        # 1. Create CAUTION invoice (bank switch) — NOT verified or paid!
        add1 = self.client.post(
            "/api/v1/cfo/invoices",
            json={
                "supplier_name": "Cà Phê Đà Lạt Roastery",
                "invoice_code": "NL-NEW-BANK-1",
                "billing_period": "2026-12",
                "amount": 6_000_000,
                "account_number": new_stk,
                "account_holder": "CONG TY CA PHE DA LAT",
                "bank_name": "ACB",
            },
            headers=owner_h,
        )
        self.assertEqual(add1.status_code, 201, add1.text)
        self.assertEqual(add1.json()["safety_alert"]["decision"], "CAUTION")

        # 2. Vendor check for same STK must NOT treat it as trusted yet
        chk = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "supplier_name": "Cà Phê Đà Lạt Roastery",
                "invoice_code": "NL-NEW-BANK-2",
                "billing_period": "2026-12",
                "account_number": new_stk,
                "account_holder": "CONG TY CA PHE DA LAT",
                "bank_name": "ACB",
                "amount": 6_200_000,
            },
            headers=owner_h,
        )
        self.assertEqual(chk.status_code, 200, chk.text)
        self.assertNotIn(new_stk, chk.json()["vendor_memory"]["trusted_accounts"])
        self.assertNotEqual(chk.json()["decision"], "ALLOW")

        # 3. Direct pay on inv2 with that unverified STK MUST still be blocked with 409
        add2 = self.client.post(
            "/api/v1/cfo/invoices",
            json={
                "supplier_name": "Cà Phê Đà Lạt Roastery",
                "invoice_code": "NL-NEW-BANK-2",
                "billing_period": "2026-12",
                "amount": 6_200_000,
                "account_number": new_stk,
                "account_holder": "CONG TY CA PHE DA LAT",
                "bank_name": "ACB",
            },
            headers=owner_h,
        )
        self.assertEqual(add2.status_code, 201, add2.text)
        pay2 = self.client.post(
            f"/api/v1/cfo/invoices/{add2.json()['invoice_id']}/pay",
            headers={**owner_h, "X-Idempotency-Key": "f3-direct-pay-unverified"},
        )
        self.assertEqual(pay2.status_code, 409, f"F3 allowed direct pay to unverified STK: {pay2.status_code} {pay2.text}")

    def test_07_bug_f4_verify_and_pay_retry_with_same_idempotency_key_must_not_double_pay(self) -> None:
        owner_h = self._login("owner@moc.vn", "Moni@2026")
        dash0 = self.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()
        inv = next(p for p in dash0["payables"] if p["invoice_code"] == "NL-2611")
        w0 = dash0["balances"]["wallet_balance"]

        chk = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "invoice_id": inv["id"],
                "supplier_name": inv["supplier_name"],
                "invoice_code": inv["invoice_code"],
                "account_number": inv["account_number"],
                "account_holder": inv["account_holder"],
                "bank_name": inv["bank_name"],
                "amount": 7_000_000,
            },
            headers=owner_h,
        )
        self.assertEqual(chk.status_code, 200)
        ev_id = chk.json()["id"]

        r1 = self.client.post(
            "/api/v1/shield/vendor-action",
            json={"risk_event_id": ev_id, "action": "verify_and_pay", "idempotency_key": "idem-retry-7m"},
            headers=owner_h,
        )
        self.assertEqual(r1.status_code, 200, r1.text)

        r2 = self.client.post(
            "/api/v1/shield/vendor-action",
            json={"risk_event_id": ev_id, "action": "verify_and_pay", "idempotency_key": "idem-retry-7m"},
            headers=owner_h,
        )
        self.assertEqual(r2.status_code, 200, r2.text)

        dash_after = self.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()
        self.assertEqual(
            dash_after["balances"]["wallet_balance"],
            w0 - 7_000_000,
            f"F4 double-paid on identical idempotency_key! Wallet {dash_after['balances']['wallet_balance']} != {w0 - 7_000_000}",
        )
        inv_after = next(p for p in dash_after["payables"] if p["id"] == inv["id"])
        self.assertEqual(inv_after["remaining_amount"], 5_500_000)

    def test_08_bug_f5_admin_red_label_must_block_pos_refund_and_existing_or_autofilled_invoices(self) -> None:
        owner_a_h = self._login("owner@moc.vn", "Moni@2026")
        owner_b_h = self._login("taphoa@giahung.vn", "Moni@2026")
        staff_a_h = self._login("staff@moc.vn", "Moni@2026")
        admin_h = self._login("admin@momo.vn", "Admin@2026")

        scam_acct = "776655443322"

        # Pre-existing invoice on Owner B BEFORE Red Label is approved
        pre_add = self.client.post(
            "/api/v1/cfo/invoices",
            json={
                "supplier_name": "NCC Tiền Nhãn Đỏ",
                "amount": 4_000_000,
                "account_number": scam_acct,
                "account_holder": "NGUYEN VAN BAO",
            },
            headers=owner_b_h,
        )
        self.assertEqual(pre_add.status_code, 201)

        # Owner A detects and reports scam_acct, Admin approves Red Label
        dash_a0 = self.client.get("/api/v1/cfo/dashboard", headers=owner_a_h).json()
        inv_a = next(p for p in dash_a0["payables"] if p["invoice_code"] == "NL-2611")
        chk_a = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "invoice_id": inv_a["id"],
                "supplier_name": inv_a["supplier_name"],
                "invoice_code": inv_a["invoice_code"],
                "account_number": scam_acct,
                "account_holder": "NGUYEN VAN BAO",
                "amount": inv_a["amount"],
                "request_message": "Chuyển gấp sang STK mới",
            },
            headers=owner_a_h,
        ).json()
        self.client.post(
            "/api/v1/shield/vendor-action",
            json={"risk_event_id": chk_a["id"], "action": "report_red_label"},
            headers=owner_a_h,
        )
        cand = next(
            r for r in self.client.get("/api/v1/admin/red-labels", headers=admin_h).json()["items"]
            if r["account_number"] == scam_acct
        )
        self.client.post(
            f"/api/v1/admin/red-labels/{cand['id']}/decision",
            json={"decision": "approve"},
            headers=admin_h,
        )

        # Check 1: Staff POS refund to approved Red Label STK (from cash order, avoiding Mule-Trap) MUST be blocked!
        sale = self.client.post(
            "/api/v1/staff/sales",
            json={"amount": 300_000, "channel": "cash", "counterparty": "Khách lẻ"},
            headers=staff_a_h,
        )
        self.assertEqual(sale.status_code, 201)
        ord_id = sale.json()["order_id"]
        w_before_ref = self.client.get("/api/v1/cfo/dashboard", headers=owner_a_h).json()["balances"]["wallet_balance"]

        ref = self.client.post(
            "/api/v1/staff/refunds",
            json={
                "original_entry_id": ord_id,
                "amount": 300_000,
                "refund_channel": "bank_transfer",
                "dest_account_number": scam_acct,
                "refund_reason": "Hoàn tiền thử vào STK Nhãn Đỏ",
                "device_id": "POS_CHINH_01",
                "entry_time": "14:00",
            },
            headers=staff_a_h,
        )
        self.assertEqual(ref.status_code, 200, ref.text)
        self.assertTrue(ref.json()["blocked"], "F5: Staff POS refund to approved Red Label STK was NOT blocked!")
        self.assertEqual(ref.json()["risk_event"]["decision"], "HOLD")
        self.assertEqual(
            self.client.get("/api/v1/cfo/dashboard", headers=owner_a_h).json()["balances"]["wallet_balance"],
            w_before_ref,
        )

        # Check 2: Pre-existing invoice on Owner B MUST be held after Admin approval,
        # and new blank-STK invoice MUST NOT inherit scam_acct via auto-fill
        b_dash_after = self.client.get("/api/v1/cfo/dashboard", headers=owner_b_h).json()
        pre_inv_after = next(p for p in b_dash_after["payables"] if p["id"] == pre_add.json()["invoice_id"])
        self.assertEqual(
            pre_inv_after["status"],
            "on_hold_verification",
            "F5: Pre-existing invoice pointing to approved Red Label STK was not put on_hold_verification!",
        )
        b_ov_after = self.client.get("/api/v1/shield/overview", headers=owner_b_h).json()
        pre_ov = next((p for p in b_ov_after["pending_invoices"] if p["id"] == pre_inv_after["id"]), None)
        self.assertIsNotNone(pre_ov)
        self.assertIsNotNone(pre_ov["held_event"])
        self.assertEqual(pre_ov["held_event"]["context"]["scenario_code"], "red_label_blocked")

        b_autofill = self.client.post(
            "/api/v1/cfo/invoices",
            json={
                "supplier_name": "NCC Tiền Nhãn Đỏ",
                "amount": 3_000_000,
                "account_number": "",
            },
            headers=owner_b_h,
        )
        self.assertEqual(b_autofill.status_code, 201, b_autofill.text)
        new_inv = next(p for p in b_autofill.json()["dashboard"]["payables"] if p["id"] == b_autofill.json()["invoice_id"])
        self.assertNotEqual(new_inv["account_number"], scam_acct, "F5/F3: Auto-fill inherited a Red-Labeled STK!")
        alert = b_autofill.json()["safety_alert"]
        self.assertIsNotNone(alert, "F5: New blank-STK invoice bypassed screen_new_payable!")
        self.assertTrue(alert["flagged"])

    def test_09_bug_f6_over_invoiced_amount_must_not_mask_impersonation_account(self) -> None:
        owner_h = self._login("owner@moc.vn", "Moni@2026")
        dash0 = self.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()
        inv = next(p for p in dash0["payables"] if p["invoice_code"] == "NL-2611")

        chk = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "invoice_id": inv["id"],
                "supplier_name": inv["supplier_name"],
                "invoice_code": inv["invoice_code"],
                "account_number": "998811223344",
                "account_holder": "NGUYEN VAN BAO",
                "bank_name": "MB Bank",
                "amount": inv["amount"] + 50_000,
                "request_message": "TK công ty đang bảo trì, chuyển gấp trong 15 phút sang STK cá nhân mới!",
            },
            headers=owner_h,
        )
        self.assertEqual(chk.status_code, 200, chk.text)
        data = chk.json()
        self.assertEqual(data["decision"], "HOLD", f"F6 masked impersonation HOLD as {data['decision']} ({data['scenario_code']})")
        self.assertTrue(data["can_report_red_label"])

    def test_10_bug_f7_repeated_safety_actions_must_not_farm_transparency_score_and_credit_limit(self) -> None:
        owner_h = self._login("owner@moc.vn", "Moni@2026")
        admin_h = self._login("admin@momo.vn", "Admin@2026")

        dash0 = self.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()
        inv = next(p for p in dash0["payables"] if p["invoice_code"] == "NL-2611")
        score0 = dash0["vay_nhanh"]["transparency_score"]
        limit0 = dash0["vay_nhanh"]["unlocked_limit"]

        chk = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "invoice_id": inv["id"],
                "supplier_name": inv["supplier_name"],
                "invoice_code": inv["invoice_code"],
                "account_number": "998811223344",
                "account_holder": "NGUYEN VAN BAO",
                "bank_name": "MB Bank",
                "amount": inv["amount"],
                "request_message": "Chuyển gấp sang STK mới",
            },
            headers=owner_h,
        ).json()

        for _ in range(5):
            r = self.client.post(
                "/api/v1/shield/vendor-action",
                json={"risk_event_id": chk["id"], "action": "report_red_label"},
                headers=owner_h,
            )
            self.assertEqual(r.status_code, 200)

        dash_after = self.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()
        score_after = dash_after["vay_nhanh"]["transparency_score"]
        limit_after = dash_after["vay_nhanh"]["unlocked_limit"]

        adm_ov = self.client.get("/api/v1/admin/overview", headers=admin_h).json()
        adm_moc = next(m for m in adm_ov["merchants"] if m["id"] == "cafe_moc")

        self.assertLessEqual(score_after, score0 + 1.0, f"F7 farmed transparency_score from {score0} to {score_after}!")
        self.assertLessEqual(adm_moc["transparency_score"], score0 + 1.0)
        self.assertEqual(limit_after, adm_moc["unlocked_limit"])
        self.assertLessEqual(limit_after, round(120_000_000.0 * (0.65 + 0.55 * ((score0 + 1.0) / 100.0)), -5))
        self.assertGreaterEqual(limit_after, limit0)

    def test_11_bug_f8_resolve_dispute_pay_failure_must_not_corrupt_invoice_state(self) -> None:
        from backend.models.entities import RedLabelCandidate

        owner_h = self._login("owner@moc.vn", "Moni@2026")
        dash0 = self.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()
        inv = next(p for p in dash0["payables"] if p["invoice_code"] == "NL-2611")

        chk = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "invoice_id": inv["id"],
                "supplier_name": inv["supplier_name"],
                "invoice_code": inv["invoice_code"],
                "account_number": inv["account_number"],
                "account_holder": inv["account_holder"],
                "bank_name": inv["bank_name"],
                "amount": inv["amount"] + 2_500_000,
            },
            headers=owner_h,
        ).json()

        paid_conf = self.client.post(
            "/api/v1/shield/vendor-action",
            json={"risk_event_id": chk["id"], "action": "pay_confirmed_only"},
            headers=owner_h,
        )
        self.assertEqual(paid_conf.status_code, 200, paid_conf.text)

        # Simulate Red Label block on destination STK before resolve_dispute_pay executes
        db = self.db_mod.SessionLocal()
        try:
            now_s = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
            db.add(
                RedLabelCandidate(
                    account_number=inv["account_number"],
                    account_holder=inv["account_holder"],
                    impersonated_supplier=inv["supplier_name"],
                    reported_merchant_id="taphoa_giahung",
                    risk_score=100.0,
                    reason="Test atomic rollback on pay failure",
                    status="approved",
                    created_at=now_s,
                    updated_at=now_s,
                )
            )
            db.commit()
        finally:
            db.close()

        res_disp = self.client.post(
            "/api/v1/shield/vendor-action",
            json={"risk_event_id": chk["id"], "action": "resolve_dispute_pay"},
            headers=owner_h,
        )
        self.assertEqual(res_disp.status_code, 403, res_disp.text)

        dash_after = self.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()
        inv_after = next(p for p in dash_after["payables"] if p["id"] == inv["id"])
        self.assertEqual(inv_after["amount"], 12_500_000.0, f"F8 mutated amount to {inv_after['amount']} after failed pay!")
        self.assertEqual(inv_after["disputed_amount"], 2_500_000.0, f"F8 zeroed disputed_amount after failed pay!")
        self.assertEqual(inv_after["status"], "paid", f"F8 mutated status to {inv_after['status']} after failed pay!")

    def test_12_bug_f9_admin_dynamic_cash_expense_limit_must_apply_to_cfo_and_safety(self) -> None:
        from backend.core.config import Settings

        tmp_tax_path = Path(self._tmpdir.name) / "tax_2026.json"
        shutil.copyfile(ROOT_DIR / "config" / "tax_2026.json", tmp_tax_path)
        patched_settings = Settings(tax_config_path=tmp_tax_path)

        with (
            patch("backend.services.admin_service.get_settings", return_value=patched_settings),
            patch("backend.services.tax_service.get_settings", return_value=patched_settings),
            patch("backend.services.safety_service.get_settings", return_value=patched_settings),
            patch("backend.services.cfo_service.get_settings", return_value=patched_settings),
        ):
            admin_h = self._login("admin@momo.vn", "Admin@2026")
            owner_h = self._login("owner@moc.vn", "Moni@2026")

            upd = self.client.put(
                "/api/v1/admin/tax-config",
                json={"threshold": 1_000_000_000, "cash_expense_limit": 2_000_000},
                headers=admin_h,
            )
            self.assertEqual(upd.status_code, 200, upd.text)

            add_inv = self.client.post(
                "/api/v1/cfo/invoices",
                json={
                    "supplier_name": "Xưởng Ly Giấy Mới",
                    "invoice_code": "CASH-3M-TEST",
                    "billing_period": "2026-12",
                    "amount": 3_000_000,
                    "expense_group": "bao_bi",
                },
                headers=owner_h,
            )
            self.assertEqual(add_inv.status_code, 201, add_inv.text)
            iid = add_inv.json()["invoice_id"]

            chk = self.client.post(
                "/api/v1/shield/vendor-check",
                json={
                    "invoice_id": iid,
                    "supplier_name": "Xưởng Ly Giấy Mới",
                    "invoice_code": "CASH-3M-TEST",
                    "billing_period": "2026-12",
                    "account_number": "0901122334",
                    "amount": 3_000_000,
                    "payment_channel": "cash",
                },
                headers=owner_h,
            )
            self.assertEqual(chk.status_code, 200, chk.text)
            self.assertEqual(
                chk.json()["tax_doc_status"],
                "cash_over_5m_warn",
                f"F9: Safety ignored Admin dynamic cash_expense_limit=2M (got {chk.json()['tax_doc_status']})",
            )

            pay = self.client.post(
                f"/api/v1/cfo/invoices/{iid}/pay",
                json={"pay_amount": 3_000_000, "payment_channel": "cash"},
                headers={**owner_h, "X-Idempotency-Key": "f9-cash-3m"},
            )
            self.assertEqual(pay.status_code, 200, pay.text)
            self.assertEqual(
                pay.json()["tax_doc_status"],
                "cash_over_5m_warn",
                f"F9: CFO ignored Admin dynamic cash_expense_limit=2M (got {pay.json()['tax_doc_status']})",
            )

    def test_13_bug_f10_rejected_red_label_status_and_safety_admin_kpi_consistency(self) -> None:
        owner_h = self._login("owner@moc.vn", "Moni@2026")
        admin_h = self._login("admin@momo.vn", "Admin@2026")

        # (a) Rejected Red Label should NOT say "Đang chờ Admin duyệt"
        dash0 = self.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()
        inv = next(p for p in dash0["payables"] if p["invoice_code"] == "NL-2611")
        rej_acct = "665544332211"

        chk1 = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "invoice_id": inv["id"],
                "supplier_name": inv["supplier_name"],
                "invoice_code": inv["invoice_code"],
                "account_number": rej_acct,
                "account_holder": "NGUYEN VAN BAO",
                "amount": inv["amount"],
                "request_message": "Chuyển gấp sang STK mới",
            },
            headers=owner_h,
        ).json()
        self.client.post(
            "/api/v1/shield/vendor-action",
            json={"risk_event_id": chk1["id"], "action": "report_red_label"},
            headers=owner_h,
        )
        cand = next(
            r for r in self.client.get("/api/v1/admin/red-labels", headers=admin_h).json()["items"]
            if r["account_number"] == rej_acct
        )
        self.client.post(
            f"/api/v1/admin/red-labels/{cand['id']}/decision",
            json={"decision": "reject"},
            headers=admin_h,
        )

        chk2 = self.client.post(
            "/api/v1/shield/vendor-check",
            json={
                "supplier_name": inv["supplier_name"],
                "account_number": rej_acct,
                "account_holder": "NGUYEN VAN BAO",
                "amount": inv["amount"],
            },
            headers=owner_h,
        ).json()
        self.assertNotIn("Đang chờ Admin duyệt", chk2["network_label"], f"F10 misleading network_label: {chk2['network_label']}")

        # (b) Safety confirmed_fraud_count vs Admin count across >20 events
        first_msg = self.client.post(
            "/api/v1/shield/message-check",
            json={
                "sender_info": "Zalo Lạ",
                "message_text": "Cục Thuế yêu cầu cài etax.apk và chuyển vào STK 999888777666 ngay",
                "channel": "zalo_sms",
            },
            headers=owner_h,
        ).json()
        self.client.post(
            f"/api/v1/shield/events/{first_msg['id']}/feedback",
            json={"feedback": "confirmed_fraud"},
            headers=owner_h,
        )
        for idx in range(21):
            r = self.client.post(
                "/api/v1/shield/message-check",
                json={
                    "sender_info": f"Brandname {idx}",
                    "message_text": f"Thông báo định kỳ hợp lệ số {idx} từ hệ thống nội bộ",
                    "channel": "sms",
                },
                headers=owner_h,
            )
            self.assertEqual(r.status_code, 200)

        safety_confirmed = self.client.get("/api/v1/shield/overview", headers=owner_h).json()["impact_kpis"]["confirmed_fraud_count"]
        adm_events = self.client.get(
            "/api/v1/admin/risk-events?merchant_id=cafe_moc&limit=200",
            headers=admin_h,
        ).json()["items"]
        actual_confirmed = sum(1 for e in adm_events if e["owner_feedback"] == "confirmed_fraud")
        self.assertEqual(
            safety_confirmed,
            actual_confirmed,
            f"F10 KPI mismatch: Safety shows {safety_confirmed} confirmed_fraud vs Admin actual {actual_confirmed}!",
        )

    def test_14_bug_f11_release_hold_to_original_must_not_expose_stranger_stk_as_pending(self) -> None:
        owner_h = self._login("owner@moc.vn", "Moni@2026")
        add = self.client.post(
            "/api/v1/cfo/invoices",
            json={
                "supplier_name": "Cà Phê Đà Lạt Roastery",
                "invoice_code": "NL-STRANGER-HOLD",
                "billing_period": "2026-12",
                "amount": 5_000_000,
                "account_number": "998811223344",
                "account_holder": "NGUYEN VAN BAO",
                "bank_name": "MB Bank",
            },
            headers=owner_h,
        )
        self.assertEqual(add.status_code, 201, add.text)
        iid = add.json()["invoice_id"]
        ev_id = add.json()["safety_alert"]["event_id"]

        rel = self.client.post(
            "/api/v1/shield/vendor-action",
            json={"risk_event_id": ev_id, "action": "release_hold_to_original"},
            headers=owner_h,
        )
        self.assertEqual(rel.status_code, 200, rel.text)

        dash = self.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()
        inv_after = next(p for p in dash["payables"] if p["id"] == iid)
        if inv_after["status"] == "pending":
            self.assertEqual(
                inv_after["account_number"],
                "190344556677",
                f"F11 released invoice to pending while keeping stranger STK {inv_after['account_number']}!",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
