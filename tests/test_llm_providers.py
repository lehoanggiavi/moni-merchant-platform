"""Chuỗi nguồn AI: NVIDIA chính, Gemini dự phòng (HTTP giả lập, không gọi mạng)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.services import gemini_client as gc  # noqa: E402


class FakeResp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


def nvidia_msg(content="", tool_calls=None):
    return FakeResp(200, {"choices": [{"message": {"content": content, "tool_calls": tool_calls or []}}]})


GEMINI_JSON = FakeResp(200, {"candidates": [{"content": {"role": "model", "parts": [{"text": '{"direct_answer": "từ Gemini"}'}]}}]})


class ProviderChainTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"NVIDIA_API_KEY": "nv-test", "GEMINI_API_KEY": "gm-test"})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_json_uses_nvidia_first(self):
        calls = []
        def post(url, **kw):
            calls.append(url)
            return nvidia_msg('{"direct_answer": "từ NVIDIA"}')
        with mock.patch.object(gc.httpx, "post", side_effect=post):
            parsed, note = gc.call_gemini_generate_json("sys", "user")
        self.assertEqual(parsed["direct_answer"], "từ NVIDIA")
        self.assertIn("NVIDIA", note)
        self.assertTrue(calls[0].startswith("https://integrate.api.nvidia.com/v1/chat/completions"))
        self.assertEqual(len(calls), 1)  # không gọi Gemini khi NVIDIA đã trả lời

    def test_json_falls_back_to_gemini(self):
        def post(url, **kw):
            return FakeResp(503, {}) if "nvidia" in url else GEMINI_JSON
        with mock.patch.object(gc.httpx, "post", side_effect=post), mock.patch.object(gc.time, "sleep"):
            parsed, note = gc.call_gemini_generate_json("sys", "user")
        self.assertEqual(parsed["direct_answer"], "từ Gemini")
        self.assertIn("dự phòng vì", note)

    def test_no_keys_means_no_ai(self):
        with mock.patch.dict(os.environ, {"NVIDIA_API_KEY": "", "GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}):
            from backend.core.config import get_settings
            self.assertFalse(get_settings().ai_available)
            parsed, _ = gc.call_gemini_generate_json("sys", "user")
            self.assertIsNone(parsed)

    def test_tool_turn_translates_both_ways(self):
        decls = [{"name": "get_tax_summary", "description": "Sổ Thuế", "parameters": {"type": "OBJECT", "properties": {"x": {"type": "STRING"}}}}]
        sent = {}
        def post(url, json=None, **kw):
            sent.update(json)
            return nvidia_msg("", [{"id": "call_9", "type": "function", "function": {"name": "get_tax_summary", "arguments": "{\"x\": \"a\"}"}}])
        with mock.patch.object(gc.httpx, "post", side_effect=post):
            res, _ = gc.call_gemini_tool_turn("sys", [{"role": "user", "parts": [{"text": "thuế?"}]}], decls)
        # Gửi đi: schema đổi sang chữ thường, có tool_choice
        self.assertEqual(sent["tools"][0]["function"]["parameters"]["properties"]["x"]["type"], "string")
        self.assertEqual(sent["messages"][-1], {"role": "user", "content": "thuế?"})
        # Nhận về: định dạng Gemini mà moni_service dùng
        self.assertEqual(res["function_calls"], [{"id": "call_9", "name": "get_tax_summary", "args": {"x": "a"}}])
        self.assertEqual(res["raw_content"]["parts"][0]["functionCall"]["id"], "call_9")
        # Lượt sau: kết quả công cụ (functionResponse) thành message role=tool đúng tool_call_id
        contents = [{"role": "user", "parts": [{"text": "thuế?"}]}, res["raw_content"],
                    {"role": "user", "parts": [{"functionResponse": {"name": "get_tax_summary", "id": "call_9", "response": {"ok": 1}}}]}]
        msgs = gc._gemini_contents_to_openai("sys", contents)
        self.assertEqual(msgs[2]["tool_calls"][0]["id"], "call_9")
        self.assertEqual((msgs[3]["role"], msgs[3]["tool_call_id"]), ("tool", "call_9"))

    def test_embeddings_stick_to_one_provider(self):
        def post(url, json=None, **kw):
            if "nvidia" in url:
                return FakeResp(200, {"data": [{"index": i, "embedding": [1.0, 0.0, 0.5]} for i, _ in enumerate(json["input"])]})
            raise AssertionError("không được gọi Gemini khi NVIDIA nhúng được")
        with mock.patch.object(gc.httpx, "post", side_effect=post):
            docs, prov = gc.embed_texts(["a", "b"], task_type="RETRIEVAL_DOCUMENT")
            q, prov_q = gc.embed_texts(["c"], task_type="RETRIEVAL_QUERY", provider=prov)
        self.assertEqual((prov, prov_q, len(docs), len(q[0])), ("nvidia", "nvidia", 2, 3))

    def test_nemo_uses_fast_model_and_marlin_uses_ultra_model(self):
        from backend.core.config import get_settings

        cfg = get_settings()
        models_sent = []

        def post(url, json=None, **kw):
            models_sent.append(json.get("model"))
            return nvidia_msg('{"direct_answer": "ok"}')

        with mock.patch.object(gc.httpx, "post", side_effect=post):
            res_nemo, _ = gc.call_gemini_tool_turn("sys", [{"role": "user", "parts": [{"text": "số dư?"}]}], [])
            res_marlin, _ = gc.call_gemini_generate_json("sys", "lập kế hoạch", nvidia_model=cfg.nvidia_model)

        self.assertIsNotNone(res_nemo)
        self.assertEqual(res_nemo["model"], cfg.nvidia_fast_model)
        self.assertEqual(models_sent[0], cfg.nvidia_fast_model)
        self.assertIsNotNone(res_marlin)
        self.assertEqual(models_sent[1], cfg.nvidia_model)


if __name__ == "__main__":
    unittest.main()
