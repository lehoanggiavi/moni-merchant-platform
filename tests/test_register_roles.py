"""Đăng ký theo vai: chủ quán chọn ngành, nhân viên vào bằng mã mời, khách hàng tự đăng ký. Vai do server quyết."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

A = "/api/v1/auth"


class RegisterRolesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        import backend.core.database as db_mod

        db_mod.reconfigure_database(f"sqlite:///{(Path(cls._tmp.name) / 'roles.db').as_posix()}")
        from backend.main import create_app

        cls.client = TestClient(create_app())
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        import backend.core.database as db_mod

        db_mod.engine.dispose()
        cls._tmp.cleanup()

    def post(self, path, body, token=None, expect=None):
        h = {"Authorization": f"Bearer {token}"} if token else {}
        r = self.client.post(A + path, json=body, headers=h)
        if expect is not None:
            self.assertEqual(r.status_code, expect, r.text)
        return r

    def owner(self, email, industry):
        r = self.post("/register", {"email": email, "password": "Moni@2026", "full_name": "Chủ Thử",
                                    "merchant_name": f"Quán {industry}", "industry": industry}, expect=201)
        return r.json()["access_token"], r.json()["user"]

    def test_01_owner_picks_industry_and_bad_industry_rejected(self):
        for ind in ("ban_le", "an_uong", "dich_vu", "online_cod"):
            tok, user = self.owner(f"o.{ind}@t.vn", ind)
            self.assertEqual(user["role"], "owner")
            dash = self.client.get("/api/v1/cfo/dashboard", headers={"Authorization": f"Bearer {tok}"}).json()
            self.assertEqual(dash["profile"]["code"], ind)
        self.post("/register", {"email": "x@t.vn", "password": "Moni@2026", "full_name": "Chủ Thử",
                                "merchant_name": "Quán X", "industry": "casino"}, expect=422)

    def test_02_consumer_register_and_client_cannot_pick_role(self):
        r = self.post("/register-consumer", {"email": "khach.moi@t.vn", "password": "Moni@2026",
                                             "full_name": "Khách Mới", "role": "admin"}, expect=201)
        self.assertEqual(r.json()["user"]["role"], "consumer")  # 'role' gửi lên bị bỏ qua
        self.assertIsNone(r.json()["user"]["merchant_id"])
        tok = r.json()["access_token"]
        home = self.client.get("/api/v1/consumer/home", headers={"Authorization": f"Bearer {tok}"})
        self.assertEqual(home.status_code, 200)
        # Khách mới có ví Sổ Nợ ngay để nhập mã liên kết ở quầy
        me = self.client.get("/api/v1/sono/me/debts", headers={"Authorization": f"Bearer {tok}"})
        self.assertEqual(me.status_code, 200)
        self.post("/register-consumer", {"email": "khach.moi@t.vn", "password": "Moni@2026", "full_name": "Trùng"},
                  expect=409)

    def test_03_staff_invite_single_use_bound_to_shop(self):
        tok, _ = self.owner("o.cafe@t.vn", "an_uong")
        code = self.post("/staff-invites", {}, token=tok, expect=201).json()["code"]
        r = self.post("/register-staff", {"email": "nv1@t.vn", "password": "Moni@2026", "full_name": "Nhân Viên Một",
                                          "invite_code": code.lower()}, expect=201)
        self.assertEqual(r.json()["user"]["role"], "staff")
        shop = self.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()["merchant_id"]
        self.assertEqual(r.json()["user"]["merchant_id"], shop)
        # dùng lại mã: bị từ chối
        self.post("/register-staff", {"email": "nv2@t.vn", "password": "Moni@2026", "full_name": "Nhân Viên Hai",
                                      "invite_code": code}, expect=404)
        # nhân viên không tạo được mã mời; ngành chủ tự đứng quầy không mời được
        self.post("/staff-invites", {}, token=r.json()["access_token"], expect=403)
        tok_bl, _ = self.owner("o.taphoa@t.vn", "ban_le")
        self.post("/staff-invites", {}, token=tok_bl, expect=400)

    def test_04_expired_invite_and_bruteforce_limited(self):
        tok, _ = self.owner("o.spa@t.vn", "dich_vu")
        code = self.post("/staff-invites", {}, token=tok, expect=201).json()["code"]
        import backend.core.database as db_mod
        from backend.models.accounts import StaffInvite

        db = db_mod.SessionLocal()
        try:
            db.query(StaffInvite).filter(StaffInvite.code == code).update({"expires_at": "2000-01-01T00:00:00+00:00"})
            db.commit()
        finally:
            db.close()
        body = {"email": "nv.spa@t.vn", "password": "Moni@2026", "full_name": "Nhân Viên Spa", "invite_code": code}
        self.post("/register-staff", body, expect=404)
        for _ in range(4):
            self.post("/register-staff", {**body, "invite_code": "SAIMA123"}, expect=404)
        self.post("/register-staff", {**body, "invite_code": "SAIMA123"}, expect=429)


if __name__ == "__main__":
    unittest.main()
