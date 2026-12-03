"""DEMO_RESET_ENABLED ngoài dev: chỉ chủ quán mẫu đã đăng nhập, chỉ đặt lại quán của chính mình."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials


class DemoResetOwnerOnlyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        os.environ["MONI_TODAY"] = "2026-11-26"
        import backend.core.database as db_mod
        from backend.services.bootstrap_service import ensure_dev_seed

        cls.db_mod = db_mod
        db_mod.reconfigure_database(f"sqlite:///{(Path(cls._tmpdir.name) / 'reset.db').as_posix()}")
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

    def setUp(self) -> None:
        self._env = {k: os.environ.get(k) for k in ("APP_ENV", "DEMO_RESET_ENABLED", "JWT_SECRET_KEY")}
        os.environ["APP_ENV"] = "production"
        os.environ["JWT_SECRET_KEY"] = "x" * 40

    def tearDown(self) -> None:
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _creds(self, email: str) -> HTTPAuthorizationCredentials:
        from backend.core.security import create_access_token

        role, mid = {"owner@moc.vn": ("owner", "cafe_moc"), "staff@moc.vn": ("staff", "cafe_moc")}[email]
        return HTTPAuthorizationCredentials(scheme="Bearer", credentials=create_access_token(email, role, mid))

    def _call(self, mid, creds):
        from backend.api.v1.router import ResetDemoRequest, reset_demo_endpoint

        db = self.db_mod.SessionLocal()
        try:
            return reset_demo_endpoint(payload=ResetDemoRequest(merchant_id=mid), db=db, creds=creds)
        finally:
            db.close()

    def test_flag_off_still_forbidden(self) -> None:
        os.environ.pop("DEMO_RESET_ENABLED", None)
        from backend.api.v1.router import read_system_env

        self.assertFalse(read_system_env()["demo_reset_enabled"])
        with self.assertRaises(HTTPException) as ctx:
            self._call("cafe_moc", self._creds("owner@moc.vn"))
        self.assertEqual(ctx.exception.status_code, 403)

    def test_flag_on_owner_only_own_shop(self) -> None:
        os.environ["DEMO_RESET_ENABLED"] = "1"
        from backend.api.v1.router import read_system_env

        self.assertTrue(read_system_env()["demo_reset_enabled"])
        with self.assertRaises(HTTPException) as ctx:  # chưa đăng nhập
            self._call("cafe_moc", None)
        self.assertEqual(ctx.exception.status_code, 401)
        for mid, email in (("taphoa_giahung", "owner@moc.vn"), (None, "owner@moc.vn"), ("cafe_moc", "staff@moc.vn")):
            with self.assertRaises(HTTPException) as ctx:  # quán khác, đặt lại tất cả, nhân viên
                self._call(mid, self._creds(email))
            self.assertEqual(ctx.exception.status_code, 403, (mid, email))
        res = self._call("cafe_moc", self._creds("owner@moc.vn"))
        self.assertTrue(res.get("ok", True))


    def test_reset_clears_judge_created_records(self) -> None:
        from datetime import datetime
        from backend.models.entities import TaxFiling
        from backend.models.recurring import RecurringExpense
        from backend.models.tax import TaxOpeningRevenue
        from backend.services.bootstrap_service import reset_demo_data

        db = self.db_mod.SessionLocal()
        try:
            db.add(RecurringExpense(merchant_id="cafe_moc", name="QA lương", expense_group="mat_bang", amount=9_000_000, day_of_month=5, created_at="2026-11-26T00:00:00"))
            db.add(TaxOpeningRevenue(merchant_id="cafe_moc", year=2026, month=1, amount=50_000_000, updated_at="2026-11-26T00:00:00"))
            db.commit()
            reset_demo_data(db, "cafe_moc")
            for model in (RecurringExpense, TaxOpeningRevenue, TaxFiling):
                self.assertEqual(db.query(model).filter(model.merchant_id == "cafe_moc").count(), 0, model.__name__)
        finally:
            db.close()

if __name__ == "__main__":
    unittest.main()
