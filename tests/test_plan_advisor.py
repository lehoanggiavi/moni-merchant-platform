"""Moni cố vấn: chỉ góp ý; phương án được chọn phải là phương án có thật; AI lỗi thì báo rõ, không bịa."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

OPTS = [{"option_id": "opt_1", "title": "Giãn hóa đơn", "summary": "a", "steps": [],
         "simulation": {"solves_deficit": True, "before": {"min_projected_wallet": -1}, "after": {"min_projected_wallet": 5}}},
        {"option_id": "opt_2", "title": "Vay nhanh", "summary": "b", "steps": [], "simulation": {}}]


class PlanAdvisorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        import backend.core.database as db_mod

        db_mod.reconfigure_database(f"sqlite:///{(Path(cls._tmp.name) / 'adv.db').as_posix()}")
        from backend.main import create_app

        cls.client = TestClient(create_app())
        cls.client.__enter__()
        r = cls.client.post("/api/v1/auth/login", json={"email": "owner@moc.vn", "password": "Moni@2026"})
        cls.h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        import backend.core.database as db_mod

        db_mod.engine.dispose()
        cls._tmp.cleanup()

    def _advise(self, reply, options=OPTS):
        msg = {"content": json.dumps(reply, ensure_ascii=False)} if reply is not None else None
        with mock.patch("backend.services.advisor_service._nvidia_chat", return_value=(msg, "")), \
             mock.patch("backend.services.advisor_service._gemini_generate_json", return_value=(None, "")), \
             mock.patch("backend.services.advisor_service.get_settings") as gs:
            gs.return_value.nvidia_api_key = "x"
            gs.return_value.gemini_api_key = ""
            return self.client.post("/api/v1/copilot/advise", headers=self.h,
                                    json={"question": "Tuần tới có đủ tiền không?", "options": options}).json()

    def test_recommends_existing_option_only(self):
        ok = self._advise({"recommended_option_id": "opt_1", "verdict": "Chọn giãn hóa đơn.", "risks": ["r1", "r2", "r3", "r4"], "check_before": ["c1"]})
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["recommended_option_id"], "opt_1")
        self.assertEqual(len(ok["risks"]), 3)
        fake = self._advise({"recommended_option_id": "opt_99", "verdict": "Chọn phương án khác."})
        self.assertIsNone(fake["recommended_option_id"])

    def test_ai_down_says_so(self):
        r = self._advise(None)
        self.assertFalse(r["ok"])
        self.assertIn("tự chọn", r["reason"])

    def test_foreign_conversation_not_read(self):
        from backend.services import advisor_service

        with mock.patch.object(advisor_service, "_recent_chat", wraps=advisor_service._recent_chat) as rc:
            self.client.post("/api/v1/copilot/advise", headers=self.h,
                             json={"question": "abc", "options": [], "conversation_id": "khong-ton-tai"})
        self.assertFalse(rc.called)  # không có phương án -> dừng sớm
        import backend.core.database as db_mod
        from backend.models.entities import Merchant, User

        with db_mod.SessionLocal() as db:
            m = db.query(Merchant).first()
            u = db.query(User).filter(User.email == "owner@moc.vn").first()
            self.assertEqual(advisor_service._recent_chat(db, m, u, "khong-ton-tai"), [])


if __name__ == "__main__":
    unittest.main()
