"""Kiểm thử Sổ Nợ Hai Phía: parser, bảng chuyển trạng thái, luồng HTTP, phân quyền, chống sửa lén."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.services.sono import ai, clock, ledger, realtime  # noqa: E402
from backend.services.sono.rule_parser import parse_utterance  # noqa: E402
from backend.services.sono.seed import CONSENT_WORDING, PRICE_BOOK  # noqa: E402
from backend.services.sono.vn_text import norm, parse_amount_words  # noqa: E402

FIXTURE = ROOT_DIR / "tests" / "fixtures" / "utterances_30.json"
API = "/api/v1/sono"


class ParserTests(unittest.TestCase):
    def test_fixture_accuracy(self):
        cases = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
        wrong = []
        for c in cases:
            r = parse_utterance(c["text"], PRICE_BOOK)
            got = (r["action"], norm(r["debtor_mention"]), r["amount_vnd"])
            exp = (c["action"], norm(c["debtor"] or ""), c["amount"])
            if got != exp:
                wrong.append((c["text"], got, exp))
            if "items" in c:
                self.assertEqual({i["name"]: i["qty"] for i in r["items"]}, c["items"], c["text"])
        self.assertEqual(wrong, [], f"{len(cases) - len(wrong)}/{len(cases)} đúng")

    def test_number_words(self):
        cases = {
            "tám lăm nghìn": 85_000, "tám lăm": 85_000, "năm chục": 50_000, "một trăm hai": 120_000,
            "hai trăm rưỡi": 250_000, "một củ hai": 1_200_000, "hai xị": 200_000, "một trăm linh năm": 105_000,
            "hai mốt nghìn": 21_000, "năm tư nghìn": 54_000, "hai triệu rưỡi": 2_500_000, "85k": 85_000,
            "24.000": 24_000, "mười lăm ngàn": 15_000, "một triệu hai trăm nghìn": 1_200_000,
            "hai nghìn rưỡi": 2_500,
        }
        for text, value in cases.items():
            mp = parse_amount_words(norm(text).split())
            self.assertIsNotNone(mp, text)
            self.assertEqual(mp.value, value, text)

    def test_price_check_asks_on_digit_swap(self):
        aliases = [{"id": 1, "alias": "chị Hoa đầu hẻm"}]
        r = ai.parse_text("Chị Hoa đầu hẻm lấy hai gói mì với chai dầu, năm tám nghìn", PRICE_BOOK, aliases)
        self.assertEqual(r["price_check"]["expected_vnd"], 85_000)
        self.assertEqual(r["price_check"]["status"], "mismatch")
        self.assertTrue(any("58.000đ hay 85.000đ" in q for q in r["questions"]), r["questions"])
        self.assertFalse(r["ready"])

    def test_ready_when_everything_matches(self):
        aliases = [{"id": 7, "alias": "chị Hoa đầu hẻm"}, {"id": 8, "alias": "chị Hoa bán rau"}]
        r = ai.parse_text("Chị Hoa đầu hẻm lấy hai gói mì với chai dầu, tám lăm nghìn", PRICE_BOOK, aliases)
        self.assertTrue(r["ready"], r["questions"])
        self.assertEqual(r["debtor"]["relationship_id"], 7)
        amb = ai.parse_text("Chị Hoa lấy hai gói mì mười hai nghìn", PRICE_BOOK, aliases)
        self.assertEqual(amb["debtor"]["status"], "ambiguous")
        self.assertFalse(amb["ready"])

    def test_llm_output_is_checked_by_code(self):
        class Liar:
            name = "fake_llm"

            def __init__(self, out):
                self.out, self.seen = out, None

            def parse(self, text, price_book):
                self.seen = text
                return self.out

        base = {"action": "ghi_no", "debtor_mention": "chị KH_1 đầu hẻm", "items": [], "missing": [],
                "confidence": 0.9, "full_balance": False}
        # LLM đọc sai số: code đọc lại cụm số và hỏi lại.
        p = Liar({**base, "amount_vnd": 58_000, "amount_spoken": "tám lăm nghìn"})
        r = ai.parse_text("Chị Hoa đầu hẻm lấy đồ tám lăm nghìn, số 0987665412", PRICE_BOOK,
                          [{"id": 1, "alias": "chị Hoa đầu hẻm"}], provider=p)
        self.assertIn("Hoa", r["debtor_mention"])  # tên được trả lại sau khi che
        self.assertNotIn("Hoa", p.seen)            # tên không bị gửi ra ngoài
        self.assertNotIn("0987665412", p.seen)     # số điện thoại không bị gửi ra ngoài
        self.assertEqual(r["amount_conflict"], {"llm": 58_000, "code": 85_000})
        self.assertFalse(r["ready"])
        # LLM bịa số tiền không có trong câu.
        r2 = ai.parse_text("Chị Hoa đầu hẻm lấy đồ", PRICE_BOOK, [], provider=Liar(
            {**base, "amount_vnd": 90_000, "amount_spoken": "chín chục"}))
        self.assertIsNone(r2["amount_vnd"])
        # LLM cắt cụt tên ("cô Lan" thay vì "cô Lan bán rau"): tên sổ có trong câu thắng.
        two_lans = [{"id": 1, "alias": "cô Lan"}, {"id": 2, "alias": "cô Lan bán rau"}]
        r5 = ai.parse_text("Ghi cho cô Lan bán rau một ký gạo hai hai nghìn", PRICE_BOOK, two_lans, provider=Liar(
            {**base, "debtor_mention": "cô KH_1", "amount_vnd": 22_000, "amount_spoken": "hai hai nghìn"}))
        self.assertEqual(r5["debtor"]["relationship_id"], 2)
        # LLM bịa người nợ từ mã giữ chỗ khi câu không có tên.
        r4 = ai.parse_text("Lấy hai lon bia ba mươi sáu nghìn", PRICE_BOOK, [], provider=Liar(
            {**base, "debtor_mention": "chị KH_1", "amount_vnd": 36_000, "amount_spoken": "ba mươi sáu nghìn"}))
        self.assertEqual(r4["debtor"]["status"], "missing")
        self.assertFalse(r4["ready"])
        # LLM trả sai schema.
        r3 = ai.parse_text("abc", PRICE_BOOK, [], provider=Liar({"action": "chuyen_tien"}))
        self.assertFalse(r3["ok"])

    def test_masking_keeps_amounts_and_items(self):
        cases = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
        for c in cases:
            r = parse_utterance(c["text"], PRICE_BOOK)
            masked, mapping = ai.mask_names(c["text"], [{"id": 1, "alias": "chị Hoa đầu hẻm"}])
            if r["amount_spoken"]:
                self.assertIn(r["amount_spoken"], masked, c["text"])
            self.assertEqual(parse_utterance(masked, PRICE_BOOK)["items"], r["items"], c["text"])
            if c["debtor"]:
                name = c["debtor"].split()[1]
                self.assertEqual(norm(mapping.get("KH_1", "")), norm(name), c["text"])
                self.assertIn(f"{c['debtor'].split()[0]} kh_1", masked.lower(), c["text"])
                self.assertEqual(ai.unmask(masked, mapping), c["text"])

    def test_provider_failure_falls_back_to_rules(self):
        class Broken:
            name = "broken"

            def parse(self, text, price_book):
                raise TimeoutError("network")

        r = ai.parse_text("Anh Hùng trả năm chục", PRICE_BOOK, [], provider=Broken())
        self.assertEqual(r["provider"], "rules(fallback)")
        self.assertEqual(r["amount_vnd"], 50_000)


class TransitionTableTests(unittest.TestCase):
    STATES = [None, "one_sided", "pending_confirm", "disputed", "confirmed_locked", "partially_paid", "settled",
              "forgiven"]

    def _payload(self, t):
        return {"debt.created": {"amount": 1000, "linked": True}, "debt.amended": {"amount": 2000, "linked": True},
                "payment.applied": {"amount": 100}, "cash.received": {"amount": 100},
                "debt.snoozed": {"until": "2026-12-30"}, "debt.disputed": {"reason": "x"}}.get(t, {})

    def test_every_state_and_event(self):
        for t, allowed in ledger.ALLOWED_FROM.items():
            for st in self.STATES:
                s = ledger.DebtState(id=1, status=st, amount=1000 if st else 0)
                if st in allowed:
                    ledger.reduce(s, t, self._payload(t), "2026-11-29T00:00:00")
                else:
                    with self.assertRaises(ledger.TransitionError, msg=f"{t} từ {st}"):
                        ledger.reduce(s, t, self._payload(t), "2026-11-29T00:00:00")

    def test_payment_rules(self):
        s = ledger.DebtState(id=1, status="confirmed_locked", amount=1000)
        s = ledger.reduce(s, "payment.applied", {"amount": 400}, "t1")
        self.assertEqual((s.status, s.paid), ("partially_paid", 400))
        with self.assertRaises(ledger.TransitionError):
            ledger.reduce(s, "payment.applied", {"amount": 601}, "t2")
        s = ledger.reduce(s, "payment.applied", {"amount": 600}, "t2")
        self.assertEqual(s.status, "settled")
        # Sửa đổi sau khi khóa: phải xác nhận lại; không được thấp hơn số đã trả.
        s2 = ledger.DebtState(id=2, status="partially_paid", amount=1000, paid=500)
        with self.assertRaises(ledger.TransitionError):
            ledger.reduce(s2, "debt.amended", {"amount": 400, "linked": True}, "t")
        s2 = ledger.reduce(s2, "debt.amended", {"amount": 900, "linked": True}, "t")
        self.assertEqual(s2.status, "pending_confirm")
        self.assertEqual(ledger.reduce(s2, "debt.confirmed", {}, "t").status, "partially_paid")


class SonoApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        import backend.core.database as db_mod

        db_mod.reconfigure_database(f"sqlite:///{(Path(cls._tmp.name) / 'sono.db').as_posix()}")
        from backend.main import create_app

        cls.client = TestClient(create_app())
        cls.client.__enter__()  # chạy lifespan: tạo bảng + seed
        cls.tok = {e: cls._login(e) for e in ("coba@sono.vn", "hoa@sono.vn", "tuan@sono.vn", "lan@sono.vn")}
        r = cls.client.post("/api/v1/auth/register", json={
            "email": "other@shop.vn", "password": "Password123", "full_name": "Chủ khác",
            "merchant_name": "Tiệm Khác", "industry": "ban_le", "city": "HN"})
        cls.tok["other"] = r.json()["access_token"]

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        import backend.core.database as db_mod

        db_mod.engine.dispose()
        cls._tmp.cleanup()

    @classmethod
    def _login(cls, email):
        r = cls.client.post("/api/v1/auth/login", json={"email": email, "password": "Moni@2026"})
        assert r.status_code == 200, r.text
        return r.json()["access_token"]

    def h(self, who, **extra):
        return {"Authorization": f"Bearer {self.tok[who]}", **extra}

    def call(self, method, path, who, expect=200, **kw):
        r = self.client.request(method, API + path, headers=self.h(who, **kw.pop("headers", {})), **kw)
        if expect is not None:
            self.assertEqual(r.status_code, expect, f"{method} {path}: {r.text}")
        return r.json()

    def book(self):
        return {r["alias"]: r for r in self.call("GET", "/merchant/book", "coba@sono.vn")["relationships"]}

    # ---- luồng chính: nói → ghi → liên kết → xác nhận → quét QR trả gộp → tự gạch
    def test_10_full_flow(self):
        parsed = self.call("POST", "/debts/parse", "coba@sono.vn",
                           json={"text": "Anh Tuấn xe ôm lấy hai lon bia, ba sáu nghìn"})
        self.assertTrue(parsed["ready"], parsed["questions"])
        rel_id = parsed["debtor"]["relationship_id"]
        self.assertEqual(self.book()["anh Tuấn xe ôm"]["relationship_id"], rel_id)

        created = self.call("POST", "/debts", "coba@sono.vn", headers={"Idempotency-Key": "d-tuan-1"}, json={
            "relationship_id": rel_id, "amount": parsed["amount_vnd"], "items": parsed["items"],
            "source_text": "Anh Tuấn xe ôm lấy hai lon bia, ba sáu nghìn"})
        self.assertEqual(created["debt"]["status"], "one_sided")  # khách chưa liên kết ví
        again = self.call("POST", "/debts", "coba@sono.vn", headers={"Idempotency-Key": "d-tuan-1"}, json={
            "relationship_id": rel_id, "amount": 36000})
        self.assertEqual(again["debt"]["id"], created["debt"]["id"])

        # Khách chưa liên kết thì không thấy gì.
        self.assertEqual(self.call("GET", "/me/debts", "tuan@sono.vn")["books"], [])
        code = self.call("POST", f"/relationships/{rel_id}/link-code", "coba@sono.vn")["code"]
        self.call("POST", "/me/links", "tuan@sono.vn", expect=422,
                  json={"code": code, "agree": False, "wording_version": "link-v1"})
        linked = self.call("POST", "/me/links", "tuan@sono.vn",
                           json={"code": code, "agree": True, "wording_version": "link-v1"})
        self.call("POST", "/me/links", "lan@sono.vn", expect=404,  # mã dùng một lần
                  json={"code": code, "agree": True, "wording_version": "link-v1"})
        self.call("POST", f"/relationships/{rel_id}/link-code", "coba@sono.vn", expect=409)

        books = self.call("GET", "/me/debts", "tuan@sono.vn")["books"]
        self.assertEqual(len(books), 1)
        self.assertTrue(books[0]["shop_verified"])
        self.assertEqual(books[0]["match_code"], linked["match_code"])
        statuses = sorted(d["status"] for d in books[0]["debts"])
        self.assertEqual(statuses, ["pending_confirm", "pending_confirm"])  # cả dòng seed 54k
        d_new = created["debt"]["id"]
        d_old = next(d["id"] for d in books[0]["debts"] if d["id"] != d_new)

        # Dòng chưa xác nhận không được gộp vào thanh toán.
        self.assertIsNone(self.call("POST", "/checkout/quote", "tuan@sono.vn",
                                    json={"merchant_id": "taphoa_coba", "purchase_amount": 20000})["suggestion"])
        self.call("POST", "/sim/payments", "tuan@sono.vn", expect=409, json={
            "merchant_id": "taphoa_coba", "purchase_amount": 0, "amount": 36000,
            "debt_allocations": [{"debt_id": d_new, "amount": 36000}]})

        c1 = self.call("POST", f"/debts/{d_new}/confirm", "tuan@sono.vn")
        self.call("POST", f"/debts/{d_old}/confirm", "tuan@sono.vn")
        self.call("POST", f"/debts/{d_new}/confirm", "tuan@sono.vn", expect=409)  # đã khóa
        self.assertEqual(c1["debt"]["status"], "confirmed_locked")

        quote = self.call("POST", "/checkout/quote", "tuan@sono.vn",
                          json={"merchant_id": "taphoa_coba", "purchase_amount": 20000})
        self.assertEqual(quote["suggestion"]["amount"], 20000 + 36000 + 54000)

        realtime.recent.clear()
        bad = {"merchant_id": "taphoa_coba", "purchase_amount": 20000, "amount": 1,
               "debt_allocations": quote["suggestion"]["debt_allocations"]}
        self.call("POST", "/sim/payments", "tuan@sono.vn", expect=422, json=bad)
        pay_body = {**bad, "amount": quote["suggestion"]["amount"]}
        pay = self.call("POST", "/sim/payments", "tuan@sono.vn", headers={"Idempotency-Key": "pay-1"}, json=pay_body)
        self.assertEqual(sorted(pay["settled_debt_ids"]), sorted([d_new, d_old]))
        replay = self.call("POST", "/sim/payments", "tuan@sono.vn", headers={"Idempotency-Key": "pay-1"}, json=pay_body)
        self.assertEqual(replay["wallet_txn_ref"], pay["wallet_txn_ref"])

        # Sổ hai bên cùng gạch, cùng mã khớp sổ; realtime đã đẩy tới cả hai phía.
        tuan_book = self.book()["anh Tuấn xe ôm"]
        self.assertEqual(tuan_book["balance_confirmed"], 0)
        self.assertEqual(tuan_book["match_code"], pay["match_code"])
        chans = {m["channel"] for m in realtime.recent if m.get("event") == "payment.applied"}
        self.assertEqual(chans, {"merchant:taphoa_coba", f"customer:{self._cust_id('tuan@sono.vn')}"})
        self.assertTrue(any(m.get("event") == "payment.received" for m in realtime.recent))

        v = self.call("GET", f"/debts/{d_new}/verify", "tuan@sono.vn")
        self.assertTrue(v["ok"], v["problems"])
        self.assertEqual(v["match_code"], pay["match_code"])

        # Khách không thấy câu nói gốc của chủ quán.
        evs = self.call("GET", f"/relationships/{rel_id}/events", "tuan@sono.vn")["events"]
        self.assertFalse(any("source" in e["payload"] for e in evs))

    def _cust_id(self, email):
        from backend.core.database import SessionLocal
        from backend.models.entities import User
        from backend.models.sono import SnCustomer

        db = SessionLocal()
        try:
            u = db.query(User).filter(User.email == email).one()
            return db.query(SnCustomer).filter(SnCustomer.user_id == u.id).one().id
        finally:
            db.close()

    # ---- phân quyền chéo
    def test_20_cross_tenant_access_is_denied(self):
        hoa_debt = self.book()["chị Hoa đầu hẻm"]["debts"][0]["id"]
        hoa_rel = self.book()["chị Hoa đầu hẻm"]["relationship_id"]
        for path, method, body in [(f"/debts/{hoa_debt}/confirm", "POST", None),
                                   (f"/debts/{hoa_debt}/dispute", "POST", {"reason": "x"}),
                                   (f"/debts/{hoa_debt}/verify", "GET", None),
                                   (f"/relationships/{hoa_rel}/events", "GET", None)]:
            self.call(method, path, "lan@sono.vn", expect=404, json=body)
        for path, body in [(f"/debts/{hoa_debt}/amend", {"amount": 1000}),
                           (f"/debts/{hoa_debt}/cash-received", {"amount": 1000}),
                           (f"/relationships/{hoa_rel}/link-code", None)]:
            self.call("POST", path, "other", expect=404, json=body)
        self.call("GET", f"/debts/{hoa_debt}/verify", "other", expect=404)
        # Sai vai trò
        self.call("POST", "/debts/parse", "hoa@sono.vn", expect=403, json={"text": "x"})
        self.call("POST", f"/debts/{hoa_debt}/confirm", "coba@sono.vn", expect=403)
        self.call("POST", "/sim/payments", "coba@sono.vn", expect=403,
                  json={"merchant_id": "taphoa_coba", "purchase_amount": 1, "amount": 1})
        # Khách không trả nợ hộ người khác qua QR
        self.call("POST", "/sim/payments", "lan@sono.vn", expect=404, json={
            "merchant_id": "taphoa_coba", "purchase_amount": 0, "amount": 1000,
            "debt_allocations": [{"debt_id": hoa_debt, "amount": 1000}]})

    # ---- ảnh "đã chuyển" không gạch được nợ
    def test_30_screenshot_claim_never_changes_state(self):
        before = self.book()["chị Hoa đầu hẻm"]
        r = self.call("POST", "/claims/screenshot", "coba@sono.vn", json={"claimed_amount": 85000})
        self.assertEqual(r["verdict"], "no_money")
        self.assertFalse(r["debt_state_changed"])
        after = self.book()["chị Hoa đầu hẻm"]
        self.assertEqual(before, after)
        pay = self.call("POST", "/sim/payments", "hoa@sono.vn",
                        json={"merchant_id": "taphoa_coba", "purchase_amount": 85000, "amount": 85000})
        r2 = self.call("POST", "/claims/screenshot", "coba@sono.vn",
                       json={"claimed_amount": 85000, "claimed_ref": pay["wallet_txn_ref"]})
        self.assertEqual(r2["verdict"], "money_received")
        self.assertEqual(self.book()["chị Hoa đầu hẻm"], after)

    # ---- nhắc nợ: cần đồng ý, tôn trọng hẹn, giới hạn tần suất
    def test_40_reminder_rules(self):
        rel = self.book()["chị Hoa đầu hẻm"]
        debt_id = rel["debts"][0]["id"]
        self.call("POST", f"/debts/{debt_id}/remind", "coba@sono.vn", expect=403)
        w = CONSENT_WORDING["reminders"]["version"]
        self.call("POST", "/consents", "hoa@sono.vn", expect=422,
                  json={"relationship_id": rel["relationship_id"], "scope": "reminders", "agree": True,
                        "wording_version": "old"})
        consent = self.call("POST", "/consents", "hoa@sono.vn", json={
            "relationship_id": rel["relationship_id"], "scope": "reminders", "agree": True, "wording_version": w})
        r = self.call("POST", f"/debts/{debt_id}/remind", "coba@sono.vn")
        self.assertIn("nhắc nhẹ", r["message"])
        self.call("POST", f"/debts/{debt_id}/remind", "coba@sono.vn", expect=429)
        # 4 ngày sau, khách hẹn ngày trả -> không nhắc
        real_now = clock.now()
        clock.set_now(lambda: real_now + timedelta(days=4))
        try:
            until = (real_now + timedelta(days=10)).date().isoformat()
            self.call("POST", f"/debts/{debt_id}/snooze", "hoa@sono.vn", json={"until": until})
            self.call("POST", f"/debts/{debt_id}/remind", "coba@sono.vn", expect=409)
        finally:
            clock.set_now(None)
        self.call("DELETE", f"/consents/{consent['consent_id']}", "hoa@sono.vn")
        self.call("POST", f"/debts/{debt_id}/remind", "coba@sono.vn", expect=403)

    # ---- tranh chấp → sửa → xác nhận lại; tiền mặt; xóa nợ cần xác thực lại
    def test_50_dispute_amend_cash_forgive(self):
        rel = self.book()["chị Hoa đầu hẻm"]
        d = self.call("POST", "/debts", "coba@sono.vn", json={
            "relationship_id": rel["relationship_id"], "amount": 58000})["debt"]
        self.assertEqual(d["status"], "pending_confirm")
        self.call("POST", f"/debts/{d['id']}/dispute", "hoa@sono.vn",
                  json={"reason": "Em lấy 85 nghìn chứ không phải 58", "proposed_amount": 85000})
        self.call("POST", f"/debts/{d['id']}/remind", "coba@sono.vn", expect=409)
        am = self.call("POST", f"/debts/{d['id']}/amend", "coba@sono.vn", json={"amount": 85000, "reason": "đọc nhầm"})
        self.assertEqual(am["debt"]["status"], "pending_confirm")
        self.call("POST", f"/debts/{d['id']}/confirm", "hoa@sono.vn")
        cash = self.call("POST", f"/debts/{d['id']}/cash-received", "coba@sono.vn", json={"amount": 5000})
        self.assertEqual(cash["debt"]["status"], "partially_paid")
        seen = self.call("GET", f"/relationships/{rel['relationship_id']}/events", "hoa@sono.vn")["events"]
        self.assertTrue(any(e["type"] == "cash.received" for e in seen))  # khách thấy tiền mặt
        self.call("POST", f"/debts/{d['id']}/forgive", "coba@sono.vn", expect=401, json={"password": "sai"})
        f = self.call("POST", f"/debts/{d['id']}/forgive", "coba@sono.vn", json={"password": "Moni@2026"})
        self.assertEqual(f["debt"]["status"], "forgiven")
        self.assertTrue(self.call("GET", f"/debts/{d['id']}/verify", "coba@sono.vn")["ok"])

    # ---- ứng vốn: chỉ mô phỏng, không tính dòng một phía
    def test_60_capital_offer_is_simulation(self):
        before = self.call("GET", "/merchant/capital-offer", "coba@sono.vn")
        self.call("POST", "/debts", "coba@sono.vn", json={"new_alias": "chú Bảy", "amount": 999000})
        r = self.call("GET", "/merchant/capital-offer", "coba@sono.vn")
        self.assertTrue(r["simulation_only"])
        self.assertFalse(r["eligible"])
        self.assertEqual(r["confirmed_credit_sales"], before["confirmed_credit_sales"])  # một phía không tính

    def test_65_revoked_book_cannot_move_to_another_wallet(self):
        d = self.call("POST", "/debts", "coba@sono.vn", json={"new_alias": "anh Long", "amount": 40000})
        rel_id = d["debt"]["relationship_id"]
        code = self.call("POST", f"/relationships/{rel_id}/link-code", "coba@sono.vn")["code"]
        link = {"agree": True, "wording_version": "link-v1"}
        self.call("POST", "/me/links", "lan@sono.vn", json={"code": code, **link})
        self.call("POST", f"/debts/{d['debt']['id']}/confirm", "lan@sono.vn")
        consents = self.call("GET", f"/relationships/{rel_id}/events", "lan@sono.vn")["events"]
        cid = next(e["payload"]["consent_id"] for e in consents if e["type"] == "relationship.linked")
        self.call("DELETE", f"/consents/{cid}", "lan@sono.vn")
        code2 = self.call("POST", f"/relationships/{rel_id}/link-code", "coba@sono.vn")["code"]
        self.call("POST", "/me/links", "hoa@sono.vn", expect=409, json={"code": code2, **link})
        self.call("GET", f"/relationships/{rel_id}/events", "hoa@sono.vn", expect=404)

    def test_66_link_code_bruteforce_is_throttled(self):
        link = {"agree": True, "wording_version": "link-v1"}
        codes = [self.call("POST", "/me/links", "tuan@sono.vn", expect=None, json={"code": f"{n:06d}", **link})
                 for n in range(7)]
        self.assertIn("Nhập sai quá nhiều", json.dumps(codes, ensure_ascii=False))

    # ---- realtime: chủ quán nhận sự kiện ngay khi khách xác nhận
    def test_70_websocket_pushes_to_merchant(self):
        rel = self.book()["chị Hoa đầu hẻm"]
        d = self.call("POST", "/debts", "coba@sono.vn", json={"relationship_id": rel["relationship_id"],
                                                              "amount": 12000})["debt"]
        with self.client.websocket_connect(f"{API}/ws?token={self.tok['coba@sono.vn']}") as ws:
            self.assertEqual(ws.receive_json()["event"], "subscribed")
            self.call("POST", f"/debts/{d['id']}/confirm", "hoa@sono.vn")
            msg = ws.receive_json()
            self.assertEqual((msg["event"], msg["debt_id"], msg["status"]), ("debt.confirmed", d["id"], "confirmed_locked"))
            self.assertEqual(len(msg["match_code"]), 6)
        with self.assertRaises(Exception):
            with self.client.websocket_connect(f"{API}/ws?token=bad") as ws:
                ws.receive_json()

    # ---- quán mới bật Sổ Nợ; khách thấy danh sách quán để quét QR
    def test_80_enable_and_shops(self):
        self.call("GET", "/merchant/book", "other", expect=404)
        r = self.call("POST", "/merchant/enable", "other")
        self.assertEqual(r["shop_name"], "Tiệm Khác")
        self.assertEqual(self.call("POST", "/merchant/enable", "other")["wallet_id"], r["wallet_id"])
        self.assertEqual(self.call("GET", "/merchant/book", "other")["relationships"], [])
        shops = {s["merchant_id"] for s in self.call("GET", "/shops", "hoa@sono.vn")}
        self.assertTrue({"taphoa_coba", r["merchant_id"]} <= shops)
        self.call("GET", "/shops", "coba@sono.vn", expect=403)

    # ---- nhật ký chống sửa lén
    def test_90_tamper_is_detected(self):
        from sqlalchemy import text

        from backend.core.database import SessionLocal

        rel = self.book()["chị Hoa đầu hẻm"]
        debt_id = rel["debts"][0]["id"]
        self.assertTrue(self.call("GET", f"/debts/{debt_id}/verify", "coba@sono.vn")["ok"])
        db = SessionLocal()
        try:
            with self.assertRaises(Exception):  # trigger chặn sửa
                db.execute(text("UPDATE sn_debt_events SET payload = '{}' WHERE id = 1"))
            db.rollback()
            db.execute(text("DROP TRIGGER sn_debt_events_no_update"))
            ev_id = db.execute(text("SELECT id FROM sn_debt_events WHERE type='debt.created' AND debt_id=:d"),
                               {"d": debt_id}).scalar()
            db.execute(text("UPDATE sn_debt_events SET payload = REPLACE(payload, '85000', '8500') WHERE id = :i"),
                       {"i": ev_id})
            db.commit()
        finally:
            db.close()
        v = self.call("GET", f"/debts/{debt_id}/verify", "hoa@sono.vn")
        self.assertFalse(v["ok"])
        self.assertTrue(any("bị sửa" in p for p in v["problems"]), v["problems"])


if __name__ == "__main__":
    unittest.main()
