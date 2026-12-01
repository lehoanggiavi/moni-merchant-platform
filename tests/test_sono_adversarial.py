"""Adversarial regression tests for Sổ Nợ Hai Phía (parser, PII masking, ledger tamper, payment/RBAC/isolation)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from datetime import timedelta
from fastapi.testclient import TestClient
from sqlalchemy import text

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.security import create_access_token, hash_password
from backend.models.entities import LedgerEntry, Merchant, User
from backend.models.sono import SnCustomer, SnDebt, SnDemoSession, SnMerchantProfile, SnPayment
from backend.services.sono import ai, clock, ledger, rule_parser, vn_text


class _DummyHttpResp:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict:
        return self._payload


class ParserAndPrivacyAdversarialTests(unittest.TestCase):
    def test_spoken_vnd_shorthand_formats(self) -> None:
        pb = [{"name": "gói mì", "aliases": ["mì"], "price": 5000}]
        self.assertEqual(vn_text.literal_value(vn_text.tokenize("1tr2")[0]), (1_200_000, True))
        self.assertEqual(vn_text.literal_value(vn_text.tokenize("2k5")[0]), (2_500, True))
        self.assertEqual(vn_text.literal_value(vn_text.tokenize("1,5tr")[0]), (1_500_000, True))
        self.assertEqual(vn_text.literal_value(vn_text.tokenize("85.000đ")[0]), (85_000, True))
        self.assertEqual(rule_parser.parse_utterance("Chị Lan lấy hai trăm năm mươi nghìn", pb)["amount_vnd"], 250_000)
        self.assertEqual(rule_parser.parse_utterance("Chị Lan lấy thùng bia 1tr2", pb)["amount_vnd"], 1_200_000)
        self.assertIsNone(rule_parser.parse_utterance("Chị Lan còn nợ không rõ", pb)["amount_vnd"])

    def test_query_question_and_non_honorific_o_are_handled_cleanly(self) -> None:
        pb = [
            {"name": "gói mì", "aliases": ["mì"], "price": 5000},
            {"name": "bao gạo", "aliases": ["gạo"], "price": 180000},
        ]
        parsed_q = rule_parser.parse_utterance("Chị Hoa đầu hẻm còn nợ bao nhiêu?", pb)
        self.assertEqual(parsed_q["action"], "hoi")
        self.assertEqual(parsed_q["items"], [])
        self.assertIn("hoa", parsed_q["debtor_mention"])

        parsed_o = rule_parser.parse_utterance("Cho ở ngoài lấy hai gói mì 12k", pb)
        self.assertEqual(parsed_o["action"], "ghi_no")
        self.assertEqual(parsed_o["amount_vnd"], 12_000)
        self.assertNotIn("ngoai", vn_text.norm(parsed_o["debtor_mention"]))

    def test_mask_names_hides_multi_word_name_and_roundtrips(self) -> None:
        raw = "Chị Nguyễn Thị Hoa lấy hai gói mì 12k"
        masked, mapping = ai.mask_names(raw)
        for pii_tok in ("Nguyễn", "Thị", "Hoa"):
            self.assertNotIn(pii_tok, masked)
        self.assertEqual(ai.unmask(masked, mapping), raw)

    def test_openai_compat_provider_caches_repeated_queries_and_sets_token_budget(self) -> None:
        ai.OpenAICompatProvider._cache.clear()
        calls = []

        def fake_post(url, headers=None, json=None, timeout=None):
            calls.append((url, json))
            content = (
                '{"action":"ghi_no","debtor_mention":"chị KH_1","items":[{"name":"gói mì","qty":2}],'
                '"amount_vnd":12000,"amount_spoken":"12k","missing":[],"confidence":0.95,"full_balance":false}'
            )
            return _DummyHttpResp(200, {"choices": [{"message": {"content": content}}]})

        provider = ai.OpenAICompatProvider("https://example.test/v1", "test-key", "gemini-3.5-flash")
        price_book = [{"name": "gói mì", "aliases": ["mì"], "price": 5000}]
        with patch("httpx.post", side_effect=fake_post):
            first = provider.parse("Chị KH_1 lấy hai gói mì 12k", price_book)
            second = provider.parse("Chị KH_1 lấy hai gói mì 12k", price_book)
            self.assertEqual(len(calls), 1)
            self.assertGreaterEqual(calls[0][1]["max_tokens"], 1024)
            self.assertEqual(first["amount_vnd"], 12_000)
            self.assertEqual(second["amount_vnd"], 12_000)

            third = provider.parse(
                "Chị KH_1 lấy hai gói mì 12k",
                [{"name": "gói mì", "aliases": ["mì"], "price": 6000}],
            )
            self.assertEqual(len(calls), 2)
            self.assertEqual(third["amount_vnd"], 12_000)


class SonoApiAdversarialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        db_file = Path(cls._tmpdir.name) / "sono_adv_test.db"
        os.environ["MONI_TODAY"] = "2026-11-26"

        import backend.core.database as db_mod
        from backend.main import create_app

        cls.db_mod = db_mod
        db_mod.reconfigure_database(f"sqlite:///{db_file.as_posix()}")
        cls._client_cm = TestClient(create_app())
        cls.client = cls._client_cm.__enter__()

        cls.pwd = "AdvTestPass#123"
        db = db_mod.SessionLocal()
        try:
            for mid, name, owner in (
                ("m_adv_a", "Tạp Hóa Adv A", "Cô Mai"),
                ("m_adv_b", "Tạp Hóa Adv B", "Chú Ba"),
                ("m_adv_demo", "Tạp Hóa Demo Riêng", "Demo Chủ"),
            ):
                if not db.query(Merchant).filter(Merchant.id == mid).first():
                    db.add(Merchant(id=mid, name=name, owner_name=owner, wallet_balance=1_000_000.0))
            db.flush()

            users_spec = [
                ("owner_a@adv.vn", "Cô Mai", "owner", "m_adv_a", 0.0),
                ("staff_a@adv.vn", "Nhân viên Quầy", "staff", "m_adv_a", 0.0),
                ("owner_b@adv.vn", "Chú Ba", "owner", "m_adv_b", 0.0),
                ("cust1@adv.vn", "Khách Một", "consumer", None, 2_000_000.0),
                ("cust2@adv.vn", "Khách Hai", "consumer", None, 2_000_000.0),
                ("cust_tamper@adv.vn", "Khách Tamper", "consumer", None, 2_000_000.0),
                ("demo_cust@adv.vn", "Khách Demo", "consumer", None, 2_000_000.0),
            ]
            created_users = {}
            for email, full_name, role, mid, pbal in users_spec:
                u = User(
                    email=email,
                    full_name=full_name,
                    password_hash=hash_password(cls.pwd),
                    role=role,
                    merchant_id=mid,
                    personal_balance=pbal,
                    is_active=True,
                )
                db.add(u)
                db.flush()
                created_users[email] = u

            for mid, wid, shop_name in (
                ("m_adv_a", "MW-ADVA01", "Tạp Hóa Adv A"),
                ("m_adv_b", "MW-ADVB01", "Tạp Hóa Adv B"),
                ("m_adv_demo", "MW-ADVDEMO", "Tạp Hóa Demo Riêng"),
            ):
                db.add(
                    SnMerchantProfile(
                        merchant_id=mid,
                        wallet_id=wid,
                        shop_name=shop_name,
                        verified=True,
                        price_book=json.dumps([{"name": "gói mì", "aliases": ["mì"], "price": 5000}], ensure_ascii=False),
                    )
                )

            for email, wid, dname in (
                ("cust1@adv.vn", "CW-ADV001", "Khách Một"),
                ("cust2@adv.vn", "CW-ADV002", "Khách Hai"),
                ("cust_tamper@adv.vn", "CW-ADV003", "Khách Tamper"),
                ("demo_cust@adv.vn", "CW-ADVDEMO", "Khách Demo"),
            ):
                db.add(SnCustomer(user_id=created_users[email].id, wallet_id=wid, display_name=dname))

            db.flush()
            db.add(
                SnDemoSession(
                    id="demoadv1",
                    merchant_id="m_adv_demo",
                    accounts=json.dumps({"customer1": "demo_cust@adv.vn"}),
                    customer_user_ids=json.dumps([created_users["demo_cust@adv.vn"].id]),
                    client_key="",
                    created_at=clock.now_iso(),
                )
            )
            db.commit()

            cls.tokens = {
                email: create_access_token(email, u.role, u.merchant_id) for email, u in created_users.items()
            }
        finally:
            db.close()

    @classmethod
    def tearDownClass(cls) -> None:
        clock.set_now(None)
        cls._client_cm.__exit__(None, None, None)
        cls.db_mod.engine.dispose()
        cls._tmpdir.cleanup()

    def setUp(self) -> None:
        clock.set_now(None)

    def api(self, method: str, path: str, actor_email: str, json_body=None, expect_status=None, headers=None):
        hdrs = {"Authorization": f"Bearer {self.tokens[actor_email]}"}
        if headers:
            hdrs.update(headers)
        r = self.client.request(method, f"/api/v1/sono{path}", json=json_body, headers=hdrs)
        if expect_status is not None:
            self.assertEqual(r.status_code, expect_status, f"{method} {path} -> {r.status_code}: {r.text}")
        return r

    def _link_wording_version(self) -> str:
        return self.api("GET", "/consents/wording", "cust1@adv.vn", expect_status=200).json()["link_ledger"]["version"]

    def _create_and_link_debt(self, alias: str, amount: int, customer_email: str = "cust1@adv.vn", note: str = ""):
        existing_books = self.api("GET", "/me/debts", customer_email, expect_status=200).json()["books"]
        linked = next((b for b in existing_books if b["merchant_id"] == "m_adv_a"), None)
        if linked is not None:
            created = self.api(
                "POST",
                "/debts",
                "owner_a@adv.vn",
                {
                    "relationship_id": linked["relationship_id"],
                    "amount": amount,
                    "items": [{"name": "gói mì", "qty": 2}],
                    "note": note,
                },
                expect_status=200,
            ).json()["debt"]
            return linked["relationship_id"], created["id"]

        created = self.api(
            "POST",
            "/debts",
            "owner_a@adv.vn",
            {"new_alias": alias, "amount": amount, "items": [{"name": "gói mì", "qty": 2}], "note": note},
            expect_status=200,
        ).json()["debt"]
        rel_id = created["relationship_id"]
        code = self.api("POST", f"/relationships/{rel_id}/link-code", "owner_a@adv.vn", expect_status=200).json()["code"]
        self.api(
            "POST",
            "/me/links",
            customer_email,
            {"code": code, "agree": True, "wording_version": self._link_wording_version()},
            expect_status=200,
        )
        return rel_id, created["id"]

    def test_tampering_note_and_dispute_proposed_amount_and_event_triggers(self) -> None:
        rel_id, debt_id = self._create_and_link_debt("Chị Tamper", 80_000, customer_email="cust_tamper@adv.vn", note="Mua sáng")
        self.api(
            "POST",
            f"/debts/{debt_id}/dispute",
            "cust_tamper@adv.vn",
            {"reason": "Nhầm số lượng", "proposed_amount": 50_000},
            expect_status=200,
        )
        ok_before = self.api("GET", f"/debts/{debt_id}/verify", "owner_a@adv.vn", expect_status=200).json()
        self.assertTrue(ok_before["ok"], ok_before)

        db = self.db_mod.SessionLocal()
        try:
            # 1) DB trigger must reject UPDATE/DELETE on sn_debt_events
            with self.assertRaises(Exception):
                db.execute(
                    text("UPDATE sn_debt_events SET actor='hacker' WHERE relationship_id=:r"),
                    {"r": rel_id},
                )
            db.rollback()
            with self.assertRaises(Exception):
                db.execute(text("DELETE FROM sn_debt_events WHERE relationship_id=:r"), {"r": rel_id})
            db.rollback()

            # 2) Projection tampering on note or dispute_proposed_amount must be caught by verify
            db.execute(text("UPDATE sn_debts SET note='Sửa lén' WHERE id=:d"), {"d": debt_id})
            db.commit()
        finally:
            db.close()

        tampered_note = self.api("GET", f"/debts/{debt_id}/verify", "owner_a@adv.vn", expect_status=200).json()
        self.assertFalse(tampered_note["ok"])
        self.assertTrue(any("khác kết quả" in p for p in tampered_note["problems"]), tampered_note)

        db = self.db_mod.SessionLocal()
        try:
            db.execute(
                text("UPDATE sn_debts SET note='Mua sáng', dispute_proposed_amount=10000 WHERE id=:d"),
                {"d": debt_id},
            )
            db.commit()
        finally:
            db.close()

        tampered_prop = self.api("GET", f"/debts/{debt_id}/verify", "owner_a@adv.vn", expect_status=200).json()
        self.assertFalse(tampered_prop["ok"])
        self.assertTrue(any("khác kết quả" in p for p in tampered_prop["problems"]), tampered_prop)

    def test_payment_atomic_rejections_and_no_double_counting(self) -> None:
        _, debt_pending = self._create_and_link_debt("Chị PayCheck", 60_000)

        db = self.db_mod.SessionLocal()
        try:
            u_before = db.query(User).filter(User.email == "cust1@adv.vn").one().personal_balance
            m_before = db.query(Merchant).filter(Merchant.id == "m_adv_a").one().wallet_balance
            pay_cnt_before = db.query(SnPayment).count()
            led_cnt_before = db.query(LedgerEntry).count()
        finally:
            db.close()

        # Paying unconfirmed pending_confirm debt -> 409, zero DB side effects
        self.api(
            "POST",
            "/sim/payments",
            "cust1@adv.vn",
            {
                "merchant_id": "m_adv_a",
                "purchase_amount": 10_000,
                "debt_allocations": [{"debt_id": debt_pending, "amount": 60_000}],
                "amount": 70_000,
            },
            expect_status=409,
        )

        # Confirm debt then try overpayment + insufficient personal_balance + duplicate allocation
        self.api("POST", f"/debts/{debt_pending}/confirm", "cust1@adv.vn", expect_status=200)
        self.api(
            "POST",
            "/sim/payments",
            "cust1@adv.vn",
            {
                "merchant_id": "m_adv_a",
                "purchase_amount": 0,
                "debt_allocations": [{"debt_id": debt_pending, "amount": 65_000}],
                "amount": 65_000,
            },
            expect_status=409,
        )
        self.api(
            "POST",
            "/sim/payments",
            "cust1@adv.vn",
            {
                "merchant_id": "m_adv_a",
                "purchase_amount": 10_000,
                "debt_allocations": [
                    {"debt_id": debt_pending, "amount": 30_000},
                    {"debt_id": debt_pending, "amount": 30_000},
                ],
                "amount": 70_000,
            },
            expect_status=422,
        )
        self.api(
            "POST",
            "/sim/payments",
            "cust1@adv.vn",
            {
                "merchant_id": "m_adv_a",
                "purchase_amount": 5_000_000,
                "debt_allocations": [],
                "amount": 5_000_000,
            },
            expect_status=409,
        )

        db = self.db_mod.SessionLocal()
        try:
            self.assertEqual(db.query(User).filter(User.email == "cust1@adv.vn").one().personal_balance, u_before)
            self.assertEqual(db.query(Merchant).filter(Merchant.id == "m_adv_a").one().wallet_balance, m_before)
            self.assertEqual(db.query(SnPayment).count(), pay_cnt_before)
            self.assertEqual(db.query(LedgerEntry).count(), led_cnt_before)
        finally:
            db.close()

        # Pay debt only (purchase_amount=0) -> ONLY debt_collection entry, NO general revenue entry
        res = self.api(
            "POST",
            "/sim/payments",
            "cust1@adv.vn",
            {
                "merchant_id": "m_adv_a",
                "purchase_amount": 0,
                "debt_allocations": [{"debt_id": debt_pending, "amount": 60_000}],
                "amount": 60_000,
            },
            expect_status=200,
        ).json()
        self.assertEqual(res["settled_debt_ids"], [debt_pending])

        db = self.db_mod.SessionLocal()
        try:
            new_entries = db.query(LedgerEntry).filter(LedgerEntry.note.contains(res["wallet_txn_ref"])).all()
            self.assertEqual(len(new_entries), 1)
            self.assertEqual(new_entries[0].category, "debt_collection")
            self.assertEqual(new_entries[0].amount, 60_000.0)
        finally:
            db.close()

    def test_partial_cash_unconfirmed_and_mixed_timestamps_in_capital_and_remind(self) -> None:
        one_sided = self.api(
            "POST",
            "/debts",
            "owner_b@adv.vn",
            {"new_alias": "Anh Một Phía", "amount": 100_000, "items": []},
            expect_status=200,
        ).json()["debt"]
        partial = self.api(
            "POST",
            f"/debts/{one_sided['id']}/cash-received",
            "owner_b@adv.vn",
            {"amount": 40_000},
            expect_status=200,
        ).json()["debt"]
        # Cash partial payment on unconfirmed debt keeps status 'one_sided' while reducing balance
        self.assertEqual(partial["status"], "one_sided")
        self.assertEqual(partial["paid"], 40_000)
        self.assertEqual(partial["balance"], 60_000)
        self.assertFalse(partial["counts_for_capital"])

        # Confirmed debt with naive ISO timestamp must not raise TypeError in capital-offer or remind
        rel_id, debt_id = self._create_and_link_debt("Chị Capital Naive", 45_000)
        self.api("POST", f"/debts/{debt_id}/confirm", "cust1@adv.vn", expect_status=200)
        remind_wording = self.api("GET", "/consents/wording", "cust1@adv.vn", expect_status=200).json()["reminders"]
        book = next(
            b
            for b in self.api("GET", "/me/debts", "cust1@adv.vn", expect_status=200).json()["books"]
            if b["relationship_id"] == rel_id
        )
        if not book["reminders_consent_id"]:
            self.api(
                "POST",
                "/consents",
                "cust1@adv.vn",
                {
                    "relationship_id": book["relationship_id"],
                    "scope": "reminders",
                    "agree": True,
                    "wording_version": remind_wording["version"],
                },
                expect_status=200,
            )
        self.api("POST", f"/debts/{debt_id}/remind", "owner_a@adv.vn", expect_status=200)

        db = self.db_mod.SessionLocal()
        try:
            d_obj = db.query(SnDebt).filter(SnDebt.id == debt_id).one()
            d_obj.last_reminded_at = clock.now().replace(tzinfo=None).isoformat()
            d_obj.created_at = (clock.now() - timedelta(days=5)).replace(tzinfo=None).isoformat()  # naive ISO
            db.commit()
        finally:
            db.close()

        # Remind with naive last_reminded_at -> clean 429 (no TypeError)
        self.api("POST", f"/debts/{debt_id}/remind", "owner_a@adv.vn", expect_status=429)

        # Settle via sim payment so settled_at is aware UTC while created_at is naive -> capital-offer returns 200
        self.api(
            "POST",
            "/sim/payments",
            "cust1@adv.vn",
            {
                "merchant_id": "m_adv_a",
                "purchase_amount": 0,
                "debt_allocations": [{"debt_id": debt_id, "amount": 45_000}],
                "amount": 45_000,
            },
            expect_status=200,
        )
        cap_a = self.api("GET", "/merchant/capital-offer", "owner_a@adv.vn", expect_status=200).json()
        self.assertTrue(cap_a["simulation_only"])
        cap_b = self.api("GET", "/merchant/capital-offer", "owner_b@adv.vn", expect_status=200).json()
        self.assertEqual(cap_b["confirmed_credit_sales"], 0)

    def test_revoke_and_relink_lifecycle_and_anti_hijack(self) -> None:
        # Customer 2 gets a clean debt + link on merchant_a
        rel_id, confirmed_id = self._create_and_link_debt("Anh Revoke", 75_000, customer_email="cust2@adv.vn")
        self.api("POST", f"/debts/{confirmed_id}/confirm", "cust2@adv.vn", expect_status=200)
        second_pending = self.api(
            "POST",
            "/debts",
            "owner_a@adv.vn",
            {"relationship_id": rel_id, "amount": 25_000, "items": []},
            expect_status=200,
        ).json()["debt"]["id"]

        books = self.api("GET", "/me/debts", "cust2@adv.vn", expect_status=200).json()["books"]
        target_book = next(b for b in books if b["relationship_id"] == rel_id)
        self.api("DELETE", f"/consents/{target_book['link_consent_id']}", "cust2@adv.vn", expect_status=200)

        # Revoked relationship disappears from cust2, pending debt reverts to one_sided
        books_after = self.api("GET", "/me/debts", "cust2@adv.vn", expect_status=200).json()["books"]
        self.assertFalse(any(b["relationship_id"] == rel_id for b in books_after))

        mbook = self.api("GET", "/merchant/book", "owner_a@adv.vn", expect_status=200).json()["relationships"]
        rel_view = next(r for r in mbook if r["relationship_id"] == rel_id)
        self.assertEqual(rel_view["link_status"], "revoked")
        pending_view = next(d for d in rel_view["debts"] if d["id"] == second_pending)
        self.assertEqual(pending_view["status"], "one_sided")

        # Merchant issues new link-code: cust1 CANNOT hijack cust2's old ledger (409), cust2 CAN re-link (200)
        new_code = self.api("POST", f"/relationships/{rel_id}/link-code", "owner_a@adv.vn", expect_status=200).json()["code"]
        wording_ver = self._link_wording_version()
        self.api(
            "POST",
            "/me/links",
            "cust1@adv.vn",
            {"code": new_code, "agree": True, "wording_version": wording_ver},
            expect_status=409,
        )
        self.api(
            "POST",
            "/me/links",
            "cust2@adv.vn",
            {"code": new_code, "agree": True, "wording_version": wording_ver},
            expect_status=200,
        )
        verify_res = self.api("GET", f"/debts/{confirmed_id}/verify", "cust2@adv.vn", expect_status=200).json()
        self.assertTrue(verify_res["ok"], verify_res)

    def test_staff_rbac_cross_tenant_and_demo_session_isolation(self) -> None:
        # Staff CAN parse, read book, create debt, issue link-code; CANNOT cash/amend/forgive/remind/capital
        self.api("POST", "/debts/parse", "staff_a@adv.vn", {"text": "Chị Lan lấy 2 gói mì 10k"}, expect_status=200)
        self.api("GET", "/merchant/book", "staff_a@adv.vn", expect_status=200)
        staff_debt = self.api(
            "POST",
            "/debts",
            "staff_a@adv.vn",
            {"new_alias": "Khách Của Staff", "amount": 20_000, "items": []},
            expect_status=200,
        ).json()["debt"]
        rel_id, debt_id = staff_debt["relationship_id"], staff_debt["id"]
        self.api("POST", f"/relationships/{rel_id}/link-code", "staff_a@adv.vn", expect_status=200)

        self.api("POST", f"/debts/{debt_id}/cash-received", "staff_a@adv.vn", {"amount": 5_000}, expect_status=403)
        self.api("POST", f"/debts/{debt_id}/amend", "staff_a@adv.vn", {"amount": 15_000}, expect_status=403)
        self.api(
            "POST",
            f"/debts/{debt_id}/forgive",
            "staff_a@adv.vn",
            {"password": self.pwd, "reason": "test"},
            expect_status=403,
        )
        self.api("POST", f"/debts/{debt_id}/remind", "staff_a@adv.vn", expect_status=403)
        self.api("GET", "/merchant/capital-offer", "staff_a@adv.vn", expect_status=403)

        # Cross-tenant owner_b cannot inspect/touch merchant_a's debt (404)
        self.api("GET", f"/debts/{debt_id}/verify", "owner_b@adv.vn", expect_status=404)
        self.api("POST", f"/relationships/{rel_id}/link-code", "owner_b@adv.vn", expect_status=404)

        # Demo-session isolation: demo_cust cannot quote/pay m_adv_a; cust1 cannot quote/pay m_adv_demo
        demo_shops = self.api("GET", "/shops", "demo_cust@adv.vn", expect_status=200).json()
        self.assertEqual([s["merchant_id"] for s in demo_shops], ["m_adv_demo"])
        self.api(
            "POST",
            "/checkout/quote",
            "demo_cust@adv.vn",
            {"merchant_id": "m_adv_a", "purchase_amount": 15_000},
            expect_status=404,
        )
        self.api(
            "POST",
            "/sim/payments",
            "demo_cust@adv.vn",
            {"merchant_id": "m_adv_a", "purchase_amount": 15_000, "debt_allocations": [], "amount": 15_000},
            expect_status=404,
        )
        self.api(
            "POST",
            "/checkout/quote",
            "cust1@adv.vn",
            {"merchant_id": "m_adv_demo", "purchase_amount": 15_000},
            expect_status=404,
        )
        self.api(
            "POST",
            "/sim/payments",
            "cust1@adv.vn",
            {"merchant_id": "m_adv_demo", "purchase_amount": 15_000, "debt_allocations": [], "amount": 15_000},
            expect_status=404,
        )

    def test_link_code_bruteforce_rate_limit(self) -> None:
        # Use a dedicated relationship-less failure streak on cust2 via bogus 6-digit codes
        wording_ver = self._link_wording_version()
        db = self.db_mod.SessionLocal()
        try:
            cust2_id = db.query(SnCustomer).join(User).filter(User.email == "cust2@adv.vn").one().id
        finally:
            db.close()

        from backend.api.v1 import sono as sono_api

        sono_api._link_failures.pop(cust2_id, None)
        try:
            for i in range(sono_api.LINK_MAX_FAILS):
                self.api(
                    "POST",
                    "/me/links",
                    "cust2@adv.vn",
                    {"code": f"99999{i}", "agree": True, "wording_version": wording_ver},
                    expect_status=404,
                )
            self.api(
                "POST",
                "/me/links",
                "cust2@adv.vn",
                {"code": "888888", "agree": True, "wording_version": wording_ver},
                expect_status=429,
            )
        finally:
            sono_api._link_failures.pop(cust2_id, None)


class UnmaskOrderTests(unittest.TestCase):
    def test_kh10_is_not_eaten_by_kh1(self):
        from backend.services.sono.ai import unmask

        mapping = {f"KH_{i}": f"Ten{i}" for i in range(1, 12)}
        self.assertEqual(unmask("KH_1 KH_10 KH_11", mapping), "Ten1 Ten10 Ten11")


if __name__ == "__main__":
    unittest.main()
