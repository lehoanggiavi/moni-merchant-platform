"""Tests for Cashflow Management Hybrid RAG (Google Gemini 3.5 Flash + gemini-embedding-001)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class _MockResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


class CashflowRagTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        db_file = Path(cls._tmpdir.name) / "cashflow_rag_test.db"
        os.environ["MONI_TODAY"] = "2026-11-26"

        import backend.core.database as db_mod
        from backend.services.bootstrap_service import ensure_dev_seed
        from backend.services.sono.seed import ensure_sono_seed

        cls.db_mod = db_mod
        db_mod.reconfigure_database(f"sqlite:///{db_file.as_posix()}")
        db_mod.init_database()
        db = db_mod.SessionLocal()
        try:
            ensure_dev_seed(db)
            ensure_sono_seed(db)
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

    def _clear_gemini_env(self) -> dict:
        keys = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "SONO_LLM_API_KEY", "DASHSCOPE_API_KEY", "QWEN_API_KEY", "OPENAI_API_KEY")
        backup = {k: os.environ.get(k) for k in keys}
        for k in keys:
            os.environ.pop(k, None)
        return backup

    def _restore_env(self, backup: dict) -> None:
        for k, v in backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_01_corpus_builder_pii_masking_and_sono_separation(self) -> None:
        from backend.models.entities import Merchant
        from backend.models.sono import SnDebt, SnRelationship
        from backend.services.cashflow_rag_service import build_cashflow_corpus
        from backend.services.sono import ledger as sono_ledger

        db = self.db_mod.SessionLocal()
        try:
            retail = db.query(Merchant).filter(Merchant.id == "taphoa_giahung").first()
            self.assertIsNotNone(retail)

            # Seed two-sided Sổ Nợ entries (1 confirmed, 1 one_sided) for taphoa_giahung
            rel = SnRelationship(
                merchant_id=retail.id,
                customer_id=None,
                merchant_alias="Chú Tư 0912345678",
                status="unlinked",
                head_hash=sono_ledger.GENESIS_HASH,
                head_seq=0,
            )
            db.add(rel)
            db.flush()
            db.add(
                SnDebt(
                    relationship_id=rel.id,
                    items="[]",
                    amount=1_200_000,
                    paid=200_000,
                    status="confirmed_locked",
                    note="Nợ đã khớp",
                    due_date="2026-11-29",
                    created_at="2026-11-26T08:00:00Z",
                )
            )
            db.add(
                SnDebt(
                    relationship_id=rel.id,
                    items="[]",
                    amount=850_000,
                    paid=0,
                    status="one_sided",
                    note="Chưa xác nhận",
                    due_date="2026-11-30",
                    created_at="2026-11-26T09:00:00Z",
                )
            )
            db.commit()

            chunks, dash = build_cashflow_corpus(db, retail)
            by_id = {c.chunk_id: c for c in chunks}
            self.assertIn("merchant_core_summary", by_id)
            self.assertIn("merchant_forecast_14d", by_id)
            self.assertIn("merchant_sono_two_way", by_id)

            sono_txt = by_id["merchant_sono_two_way"].text
            self.assertIn("1,000,000đ", sono_txt)
            self.assertIn("850,000đ", sono_txt)
            # Tên gọi (kèm SĐT) của khách không rời máy chủ: chỉ gửi mã tạm, bảng tra ngược giữ lại để hiển thị
            self.assertNotIn("0912345678", sono_txt)
            self.assertNotIn("Chú Tư", sono_txt)
            self.assertRegex(sono_txt, r"Sổ khách #\d+")
            self.assertIn("Chú Tư 0912345678", dash["_rag_pseudonyms"].values())
            all_text = "\n".join(c.text for c in chunks)
            for code, name in dash["_rag_pseudonyms"].items():
                self.assertNotIn(name, all_text)

            # Service shop includes escrow deposit chunk; Online COD includes COD batches chunk
            spa = db.query(Merchant).filter(Merchant.id == "spa_anyen").first()
            spa_chunks, _ = build_cashflow_corpus(db, spa)
            self.assertIn("merchant_escrow_deposits", {c.chunk_id for c in spa_chunks})

            cod = db.query(Merchant).filter(Merchant.id == "shop_linhcod").first()
            cod_chunks, _ = build_cashflow_corpus(db, cod)
            self.assertIn("merchant_cod_batches", {c.chunk_id for c in cod_chunks})
        finally:
            db.close()

    def test_02_hybrid_retrieval_lexical_ranking(self) -> None:
        from backend.models.entities import Merchant
        from backend.services.cashflow_rag_service import build_cashflow_corpus, retrieve_cashflow_chunks

        backup = self._clear_gemini_env()
        db = self.db_mod.SessionLocal()
        try:
            cod = db.query(Merchant).filter(Merchant.id == "shop_linhcod").first()
            chunks, _ = build_cashflow_corpus(db, cod)
            top_cod, mode = retrieve_cashflow_chunks("Tiền COD sàn TikTok khi nào về ví?", chunks, top_k=4)
            self.assertEqual(mode, "lexical_only")
            self.assertEqual(top_cod[0]["chunk_id"], "merchant_core_summary")
            self.assertIn("merchant_cod_batches", [s["chunk_id"] for s in top_cod])

            moc = db.query(Merchant).filter(Merchant.id == "cafe_moc").first()
            moc_chunks, _ = build_cashflow_corpus(db, moc)
            top_tax, _ = retrieve_cashflow_chunks("Hóa đơn chi tiền mặt 5 triệu theo nghị định thuế 2026 lưu ý gì?", moc_chunks, top_k=4)
            self.assertIn("kb_tax_cashflow", [s["chunk_id"] for s in top_tax])
        finally:
            db.close()
            self._restore_env(backup)

    def test_03_rag_status_offline_fallback_and_rbac(self) -> None:
        from backend.api.v1.cfo import ask_cfo_rag_endpoint, read_cfo_rag_status
        from backend.core.security import require_roles
        from backend.models.entities import AuditLog
        from backend.schemas.cfo import CashflowRagRequest

        backup = self._clear_gemini_env()
        db = self.db_mod.SessionLocal()
        try:
            owner_u = self._get_user(db, "owner@moc.vn")
            staff_u = self._get_user(db, "staff@moc.vn")
            consumer_u = self._get_user(db, "user@momo.vn")

            owner_guard = require_roles("owner")
            for denied_user in (staff_u, consumer_u):
                with self.assertRaises(HTTPException) as ctx:
                    owner_guard(current_user=denied_user)
                self.assertEqual(ctx.exception.status_code, 403)

            st = read_cfo_rag_status(user=owner_u, db=db)
            self.assertTrue(st["ok"])
            self.assertFalse(st["has_api_key"])
            self.assertEqual(st["model"], "gemini-3.5-flash")
            self.assertGreater(st["corpus"]["total_chunks"], 5)

            res = ask_cfo_rag_endpoint(
                payload=CashflowRagRequest(question="Tiền thảnh thơi hiện tại bao nhiêu và có nên quét Túi Thần Tài không?"),
                user=owner_u,
                db=db,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["engine_mode"], "local_rag_fallback")
            self.assertEqual(res["embedding_mode"], "lexical_only")
            self.assertIn("[S1]", res["answer"])
            self.assertGreaterEqual(len(res["sources"]), 2)

            audit = db.query(AuditLog).filter(AuditLog.action == "CFO_RAG_LOCAL_RAG_FALLBACK").first()
            self.assertIsNotNone(audit)
        finally:
            db.close()
            self._restore_env(backup)

    def test_04_gemini_3_5_flash_rag_and_plan_verification(self) -> None:
        from backend.api.v1.cfo import add_invoice, ask_cfo_rag_endpoint, read_cfo_rag_status
        from backend.api.v1.copilot import ask_copilot
        from backend.schemas.cfo import CashflowRagRequest, PayableCreateRequest
        from backend.schemas.copilot import CopilotAskRequest
        from backend.services import gemini_client

        backup = self._clear_gemini_env()
        os.environ["GEMINI_API_KEY"] = "test-google-key"
        os.environ["GEMINI_MODEL"] = "gemini-3.5-flash"
        os.environ["GEMINI_EMBEDDING_MODEL"] = "gemini-embedding-001"
        gemini_client._EMBED_CACHE.clear()

        db = self.db_mod.SessionLocal()
        try:
            moc_owner = self._get_user(db, "owner@moc.vn")
            # Add a large payable so RAG can propose a real deficit-solving plan verified by simulator
            inv_res = add_invoice(
                payload=PayableCreateRequest(
                    supplier_name="Máy Xay Hạt Công Nghiệp",
                    amount=180_000_000,
                    expense_group="mat_bang",
                ),
                user=moc_owner,
                db=db,
            )
            big_inv_id = inv_res["invoice_id"]

            st = read_cfo_rag_status(user=moc_owner, db=db)
            self.assertTrue(st["has_api_key"])
            self.assertEqual(st["model"], "gemini-3.5-flash")

            recorded_calls = []

            def fake_post(url: str, headers=None, json=None, timeout=None):
                recorded_calls.append({"url": url, "headers": headers or {}, "json": json or {}})
                if url.endswith(":batchEmbedContents"):
                    reqs = (json or {}).get("requests", [])
                    vecs = []
                    for r in reqs:
                        txt = r["content"]["parts"][0]["text"].lower()
                        # Give higher semantic overlap to deficit/payable/ttt terms
                        v = [
                            1.0 if ("âm" in txt or "thiếu" in txt or "hụt" in txt or "máy xay" in txt) else 0.1,
                            1.0 if ("túi thần tài" in txt or "giãn" in txt) else 0.2,
                            0.4,
                        ]
                        vecs.append({"values": v})
                    return _MockResponse(200, {"embeddings": vecs})

                if "generateContent" in url:
                    if "Snapshot tài chính thật" in json["contents"][0]["parts"][0]["text"]:
                        # Copilot structured call
                        out_json = {
                            "direct_answer": "Cần rút Túi Thần Tài và giãn hóa đơn Máy Xay.",
                            "diagnosis": "Âm quỹ do hóa đơn Máy Xay 180tr.",
                            "options": [
                                {
                                    "option_id": "opt_gemini",
                                    "title": "Rút Túi TT + Giãn Máy Xay",
                                    "summary": "0đ lãi vay.",
                                    "steps": [
                                        {"priority": 1, "action_type": "withdraw_ttt", "amount": 42_000_000, "deadline": "Hôm nay", "why": "Rút Túi TT"},
                                        {"priority": 2, "action_type": "reschedule_invoice", "target_id": big_inv_id, "defer_days": 18, "deadline": "Trước hạn", "why": "Giãn 18 ngày"},
                                    ],
                                }
                            ],
                        }
                    else:
                        out_json = {
                            "answer": "Dòng tiền 14 ngày tới bị âm do hóa đơn Máy Xay 180,000,000đ [S1][S2]. Nên rút Túi Thần Tài và giãn hạn hóa đơn này [S3].",
                            "key_metrics": ["Túi Thần Tài: 42,000,000đ", "Hóa đơn lớn nhất: 180,000,000đ"],
                            "action_recommendations": ["Rút 42,000,000đ từ Túi Thần Tài [S1].", "Giãn hạn hóa đơn Máy Xay +18 ngày [S2]."],
                            "suggested_plan": {
                                "title": "Gỡ âm quỹ với Gemini 3.5 Flash RAG",
                                "summary": "Rút Túi Thần Tài kết hợp giãn hóa đơn.",
                                "steps": [
                                    {"priority": 1, "action_type": "withdraw_ttt", "amount": 42_000_000, "deadline": "Hôm nay", "why": "0đ lãi"},
                                    {"priority": 2, "action_type": "reschedule_invoice", "target_id": big_inv_id, "defer_days": 18, "deadline": "Trước hạn", "why": "Tránh âm quỹ"},
                                ],
                            },
                            "follow_up_questions": ["Nếu chia kỳ trả 30% thì sao?"],
                        }
                    return _MockResponse(
                        200,
                        {"candidates": [{"content": {"parts": [{"text": json_lib.dumps(out_json, ensure_ascii=False)}]}}]},
                    )
                return _MockResponse(404, {})

            json_lib = json
            with patch("backend.services.gemini_client.httpx.post", side_effect=fake_post):
                rag_res = ask_cfo_rag_endpoint(
                    payload=CashflowRagRequest(question="Làm sao xử lý hụt tiền 14 ngày tới?"),
                    user=moc_owner,
                    db=db,
                )
                copilot_res = ask_copilot(
                    payload=CopilotAskRequest(question="Xử lý âm quỹ giúp tôi"),
                    user=moc_owner,
                    db=db,
                )

            self.assertEqual(rag_res["engine_mode"], "gemini_rag")
            self.assertEqual(rag_res["model"], "gemini-3.5-flash")
            self.assertEqual(rag_res["embedding_mode"], "gemini_embedding")
            self.assertTrue(rag_res["retrieval_stats"]["vector_used"])
            self.assertIn("[S1]", rag_res["answer"])
            self.assertIsNotNone(rag_res["verified_plan"])
            self.assertTrue(rag_res["verified_plan"]["simulation"]["solves_deficit"])
            self.assertGreaterEqual(rag_res["verified_plan"]["simulation"]["after"]["min_projected_wallet"], 0.0)

            self.assertEqual(copilot_res["engine_mode"], "gemini_structured")
            self.assertTrue(copilot_res["options"][0]["simulation"]["solves_deficit"])

            embed_calls = [c for c in recorded_calls if ":batchEmbedContents" in c["url"]]
            gen_calls = [c for c in recorded_calls if ":generateContent" in c["url"]]
            self.assertGreaterEqual(len(embed_calls), 2)
            self.assertEqual(embed_calls[0]["headers"].get("x-goog-api-key"), "test-google-key")
            self.assertIn("/models/gemini-embedding-001:batchEmbedContents", embed_calls[0]["url"])
            self.assertEqual(gen_calls[0]["headers"].get("x-goog-api-key"), "test-google-key")
            self.assertIn("/models/gemini-3.5-flash:generateContent", gen_calls[0]["url"])
            self.assertEqual(gen_calls[0]["json"]["generationConfig"]["thinkingConfig"]["thinkingLevel"], "LOW")
        finally:
            db.close()
            self._restore_env(backup)
            gemini_client._EMBED_CACHE.clear()

    def test_05_gemini_429_and_bad_json_graceful_fallback(self) -> None:
        from backend.api.v1.cfo import ask_cfo_rag_endpoint
        from backend.schemas.cfo import CashflowRagRequest
        from backend.services import gemini_client

        backup = self._clear_gemini_env()
        os.environ["GEMINI_API_KEY"] = "test-google-key"
        gemini_client._EMBED_CACHE.clear()
        db = self.db_mod.SessionLocal()
        try:
            moc_owner = self._get_user(db, "owner@moc.vn")

            def fail_post(url: str, headers=None, json=None, timeout=None):
                return _MockResponse(429, {"error": "rate_limited"})

            with patch("backend.services.gemini_client.httpx.post", side_effect=fail_post), patch("backend.services.gemini_client.time.sleep"):
                res = ask_cfo_rag_endpoint(
                    payload=CashflowRagRequest(question="Tiền thảnh thơi còn bao nhiêu?"),
                    user=moc_owner,
                    db=db,
                )
            self.assertTrue(res["ok"])
            self.assertEqual(res["engine_mode"], "local_rag_fallback")
            self.assertEqual(res["embedding_mode"], "lexical_only")
            self.assertIn("HTTP 429", res["status_note"])
            self.assertIn("[S1]", res["answer"])
        finally:
            db.close()
            self._restore_env(backup)
            gemini_client._EMBED_CACHE.clear()

    def test_07_customer_names_never_reach_gemini_and_come_back_in_answer(self) -> None:
        """Tên khách (nợ một phía + Sổ Nợ hai phía) bị thay bằng mã tạm khi gọi Gemini, rồi hiện lại cho chủ quán."""
        from backend.api.v1.cfo import ask_cfo_rag_endpoint
        from backend.schemas.cfo import CashflowRagRequest
        from backend.services import gemini_client
        from backend.services.cashflow_rag_service import build_cashflow_corpus

        backup = self._clear_gemini_env()
        os.environ["GEMINI_API_KEY"] = "test-google-key"
        gemini_client._EMBED_CACHE.clear()
        db = self.db_mod.SessionLocal()
        try:
            owner = self._get_user(db, "taphoa@giahung.vn")
            from backend.models.entities import Merchant

            retail = db.query(Merchant).filter(Merchant.id == "taphoa_giahung").first()
            _, dash = build_cashflow_corpus(db, retail)
            pseudo = dash["_rag_pseudonyms"]
            self.assertTrue(pseudo, "cần có ít nhất một khách nợ để kiểm tra")
            code, name = next(iter(pseudo.items()))

            sent = []

            def fake_post(url, headers=None, json=None, timeout=None):
                sent.append(json_lib.dumps(json or {}, ensure_ascii=False))
                if url.endswith(":batchEmbedContents"):
                    return _MockResponse(200, {"embeddings": [{"values": [0.3, 0.2, 0.1]} for _ in json["requests"]]})
                answer = {"answer": f"{code} còn nợ, nên nhắc thu [S1].", "key_metrics": [], "action_recommendations": [f"Nhắc {code} [S1]."],
                          "suggested_plan": None, "follow_up_questions": []}
                return _MockResponse(200, {"candidates": [{"content": {"parts": [{"text": json_lib.dumps(answer, ensure_ascii=False)}]}}]})

            json_lib = json
            with patch("backend.services.gemini_client.httpx.post", side_effect=fake_post):
                res = ask_cfo_rag_endpoint(
                    payload=CashflowRagRequest(question=f"{name} còn nợ bao nhiêu, có nên nhắc không?"),
                    user=owner, db=db)
            self.assertTrue(sent)
            for body in sent:
                for real_name in pseudo.values():
                    self.assertNotIn(real_name, body)
            self.assertEqual(res["engine_mode"], "gemini_rag")
            self.assertIn(name, res["answer"])
            self.assertNotIn(code, res["answer"])
            self.assertIn(name, res["action_recommendations"][0])
        finally:
            db.close()
            self._restore_env(backup)

    def test_08_follow_up_chip_cannot_break_out_of_onclick(self) -> None:
        app_js = (Path(__file__).resolve().parent.parent / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("onclick='askCashflowRag(${JSON.stringify", app_js)
        self.assertIn('onclick="askCashflowRag(${esc(JSON.stringify(fq))})"', app_js)

    def test_06_frontend_contains_cfo_rag_ui(self) -> None:
        app_js = (ROOT_DIR / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
        for token in ("/api/v1/cfo/rag/status", "/api/v1/cfo/rag/ask", "renderCashflowRagSection", "askCashflowRag"):
            self.assertIn(token, app_js)


if __name__ == "__main__":
    unittest.main()
