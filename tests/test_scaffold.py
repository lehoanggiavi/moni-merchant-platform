"""Fast synchronous verification suite for Moni Merchant Platform scaffold."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class ScaffoldTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        db_file = Path(cls._tmpdir.name) / "scaffold_test.db"
        os.environ["MONI_TODAY"] = "2026-11-26"

        import backend.core.database as db_mod
        from backend.services.bootstrap_service import ensure_dev_seed

        db_mod.reconfigure_database(f"sqlite:///{db_file.as_posix()}")
        db_mod.init_database()
        db = db_mod.SessionLocal()
        try:
            ensure_dev_seed(db)
        finally:
            db.close()

        from backend.main import create_app

        cls.app = create_app()

    @classmethod
    def tearDownClass(cls) -> None:
        import backend.core.database as db_mod

        db_mod.engine.dispose()
        cls._tmpdir.cleanup()

    def test_01_openapi_and_clean_momo_mobile_frontend(self) -> None:
        schema = self.app.openapi()
        paths = schema.get("paths", {})
        for expected in (
            "/healthz",
            "/api/v1/system/modules",
            "/api/v1/auth/login",
            "/api/v1/auth/register",
            "/api/v1/cfo/status",
            "/api/v1/staff/status",
            "/api/v1/admin/status",
            "/api/v1/admin/risk-events",
        ):
            self.assertIn(expected, paths)

        html = (ROOT_DIR / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Moni Merchant", html)
        self.assertNotIn("Trạng thái Khung &amp; Kiểm tra RBAC", html)
        self.assertNotIn("companion-panel", html)
        self.assertNotIn("adminStage", html)
        self.assertNotIn("admin@momo.vn", html)
        self.assertIn("moni_user_jwt", html)

        admin_html = (ROOT_DIR / "frontend" / "admin.html").read_text(encoding="utf-8")
        self.assertIn("moni_admin_jwt", admin_html)
        self.assertIn("MoMo M4B", admin_html)

    def test_02_auth_seed_logins_and_me(self) -> None:
        from backend.api.v1.auth import get_me, login
        from backend.core.database import SessionLocal
        from backend.core.security import get_current_user
        from backend.schemas.common import LoginRequest

        db = SessionLocal()
        try:
            for email, pwd, expected_role in (
                ("owner@moc.vn", "Moni@2026", "owner"),
                ("staff@moc.vn", "Moni@2026", "staff"),
                ("user@momo.vn", "Moni@2026", "consumer"),
                ("admin@momo.vn", "Admin@2026", "admin"),
            ):
                tok_resp = login(LoginRequest(email=email, password=pwd), db)
                self.assertEqual(tok_resp.user.role, expected_role)
                creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=tok_resp.access_token)
                user_obj = get_current_user(creds=creds, db=db)
                me = get_me(current_user=user_obj, db=db)
                self.assertEqual(me.role, expected_role)

            with self.assertRaises(HTTPException) as ctx:
                login(LoginRequest(email="owner@moc.vn", password="wrong"), db)
            self.assertEqual(ctx.exception.status_code, 401)
        finally:
            db.close()

    def test_03_register_new_merchant_and_audit_log(self) -> None:
        from backend.api.v1.auth import register_merchant_owner
        from backend.core.database import SessionLocal
        from backend.models.entities import AuditLog
        from backend.schemas.common import RegisterRequest

        db = SessionLocal()
        try:
            req = RegisterRequest(
                email="banhmi@test.vn",
                password="Password123",
                full_name="Lê Minh Hoàng",
                merchant_name="Bánh Mì Sài Gòn",
                industry="an_uong",
                city="TP.HCM",
            )
            res = register_merchant_owner(req, db)
            self.assertEqual(res.user.role, "owner")
            self.assertEqual(res.user.merchant_name, "Bánh Mì Sài Gòn")
            self.assertTrue(res.access_token)

            with self.assertRaises(HTTPException) as dup_ctx:
                register_merchant_owner(req, db)
            self.assertEqual(dup_ctx.exception.status_code, 409)

            cnt = db.query(AuditLog).filter(AuditLog.actor_email == "banhmi@test.vn").count()
            self.assertEqual(cnt, 1)
        finally:
            db.close()

    def test_04_strict_rbac_guards_and_skeleton_stubs(self) -> None:
        from backend.api.v1.admin import admin_status
        from backend.api.v1.cfo import cfo_status
        from backend.api.v1.copilot import copilot_status
        from backend.api.v1.staff import staff_status
        from backend.api.v1.tax_2026 import read_tax_summary, save_tax_filing, tax_status
        from backend.core.database import SessionLocal
        from backend.core.security import get_current_user, require_roles
        from backend.models.entities import User

        db = SessionLocal()
        try:
            with self.assertRaises(HTTPException) as unauth:
                get_current_user(creds=None, db=db)
            self.assertEqual(unauth.exception.status_code, 401)

            owner_u = db.query(User).filter(User.email == "owner@moc.vn").first()
            staff_u = db.query(User).filter(User.email == "staff@moc.vn").first()
            admin_u = db.query(User).filter(User.email == "admin@momo.vn").first()

            owner_guard = require_roles("owner")
            admin_guard = require_roles("admin")
            staff_guard = require_roles("staff", "owner")

            # Staff cannot access Owner CFO or MoMo Admin
            with self.assertRaises(HTTPException) as e1:
                owner_guard(current_user=staff_u)
            self.assertEqual(e1.exception.status_code, 403)

            with self.assertRaises(HTTPException) as e2:
                admin_guard(current_user=staff_u)
            self.assertEqual(e2.exception.status_code, 403)

            # Owner cannot access MoMo Admin
            with self.assertRaises(HTTPException) as e3:
                admin_guard(current_user=owner_u)
            self.assertEqual(e3.exception.status_code, 403)

            # Authorized checks
            self.assertEqual(cfo_status(user=owner_guard(current_user=owner_u)).state, "ready")
            self.assertEqual(staff_status(user=staff_guard(current_user=staff_u)).state, "ready")
            self.assertEqual(admin_status(user=admin_guard(current_user=admin_u)).state, "ready")
            self.assertEqual(copilot_status(user=owner_guard(current_user=owner_u)).state, "ready")

            from backend.api.v1.admin import read_admin_overview
            adm_ov = read_admin_overview(user=admin_guard(current_user=admin_u), db=db)
            self.assertIn("risk_events", adm_ov)
            self.assertIn("ml_benchmark", adm_ov)

            # Tax 2026 module is now ready with live summary & 01/CNKD draft filing
            self.assertEqual(tax_status(user=owner_u).state, "ready")
            tax_sum = read_tax_summary(user=owner_u, db=db)
            self.assertIn("annualized_revenue_est", tax_sum)
            self.assertIn("threshold", tax_sum)
            tax_draft = save_tax_filing(payload=None, user=owner_u, db=db)
            self.assertTrue(tax_draft["ok"])
            self.assertEqual(tax_draft["filing"]["form_code"], "01/CNKD")
        finally:
            db.close()

    def test_05_pii_masking_and_idempotency_roundtrip(self) -> None:
        from backend.core.database import SessionLocal
        from backend.core.idempotency import lookup_idempotent_response, save_idempotent_response
        from backend.core.security import mask_pii

        masked = mask_pii("Chuyển 0987665412 hoặc email test@shop.vn tới 190388112233")
        self.assertNotIn("0987665412", masked)
        self.assertNotIn("190388112233", masked)
        self.assertNotIn("test@shop.vn", masked)
        self.assertIn("[EMAIL_MASKED]", masked)

        db = SessionLocal()
        try:
            self.assertIsNone(lookup_idempotent_response(db, "idem-001", "cfo_sweep"))
            save_idempotent_response(db, "idem-001", "cfo_sweep", 200, {"ok": True, "amount": 5000000})
            hit = lookup_idempotent_response(db, "idem-001", "cfo_sweep")
            self.assertIsNotNone(hit)
            self.assertEqual(hit["status_code"], 200)
            self.assertEqual(hit["body"]["amount"], 5000000)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
