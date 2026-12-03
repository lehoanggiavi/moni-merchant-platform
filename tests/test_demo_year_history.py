"""The demo history covers the current year without duplicating money or user data."""
from datetime import date, timedelta
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class DemoYearHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._clock = patch.dict(os.environ, {"MONI_TODAY": "2026-12-03"})
        cls._clock.start()
        import backend.core.database as database
        database.reconfigure_database(f"sqlite:///{(Path(cls._tmp.name) / 'year.db').as_posix()}")
        from backend.main import create_app
        cls.client = TestClient(create_app())
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        import backend.core.database as database
        database.engine.dispose()
        cls._clock.stop()
        cls._tmp.cleanup()

    def test_01_full_calendar_idempotence_and_current_wallet(self):
        import backend.core.database as database
        from backend.models.entities import LedgerEntry, Merchant
        from backend.services.bootstrap_service import DEMO_MERCHANT_IDS, ensure_dev_seed

        start, end = date(2026, 1, 1), date(2026, 12, 3)
        expected = {(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)}
        with database.SessionLocal() as db:
            for mid in DEMO_MERCHANT_IDS:
                rows = db.query(LedgerEntry).filter_by(merchant_id=mid).all()
                sales_dates = {r.entry_date for r in rows if r.flow_type == "sales_rev" and r.direction == "in"}
                self.assertTrue(expected.issubset(sales_dates), mid)
                self.assertTrue(all(r.entry_date <= end.isoformat() for r in rows))
                self.assertTrue(all(r.amount > 0 for r in rows))
            before = db.query(LedgerEntry).count()
            wallets = {m.id: m.wallet_balance for m in db.query(Merchant).all()}
            ids = {r.id for r in db.query(LedgerEntry).all()}
            ensure_dev_seed(db)
            self.assertEqual(db.query(LedgerEntry).count(), before)
            self.assertEqual({r.id for r in db.query(LedgerEntry).all()}, ids)
            self.assertEqual({m.id: m.wallet_balance for m in db.query(Merchant).all()}, wallets)

        token = self.client.post("/api/v1/auth/login", json={"email": "owner@moc.vn", "password": "Moni@2026"}).json()["access_token"]
        response = self.client.get("/api/v1/tax/summary", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(response.status_code, 200)
        summary = response.json()
        self.assertEqual(summary["projection"]["data_since"], "2026-01-01")
        self.assertEqual(summary["projection"]["missing_months"], [])
        self.assertTrue(all(q["revenue"] > 0 for q in summary["quarters"]))

    def test_02_opening_months_custom_shops_and_scoped_reset(self):
        import backend.core.database as database
        from backend.models.entities import LedgerEntry, Merchant
        from backend.models.tax import TaxOpeningRevenue
        from backend.services.bootstrap_service import ensure_dev_seed, reset_demo_data

        with database.SessionLocal() as db:
            db.add(Merchant(id="custom_history_test", name="Quán tự mở", owner_name="Chủ quán", industry="an_uong"))
            db.query(LedgerEntry).filter(LedgerEntry.merchant_id == "cafe_moc", LedgerEntry.entry_date.like("2026-01-%")).delete(synchronize_session=False)
            db.add(TaxOpeningRevenue(merchant_id="cafe_moc", year=2026, month=1, amount=50_000_000, note="Sổ giấy", updated_at="2026-12-03"))
            db.commit()
            ensure_dev_seed(db)
            self.assertEqual(db.query(LedgerEntry).filter_by(merchant_id="custom_history_test").count(), 0)
            self.assertEqual(db.query(LedgerEntry).filter(LedgerEntry.merchant_id == "cafe_moc", LedgerEntry.entry_date.like("2026-01-%")).count(), 0)
            other_ids = {e.id for e in db.query(LedgerEntry).filter_by(merchant_id="spa_anyen")}
            reset_demo_data(db, "taphoa_giahung")
            self.assertEqual({e.id for e in db.query(LedgerEntry).filter_by(merchant_id="spa_anyen")}, other_ids)
            self.assertIsNotNone(db.query(LedgerEntry).filter_by(merchant_id="taphoa_giahung", entry_date="2026-01-01").first())
