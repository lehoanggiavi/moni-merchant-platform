"""Client LLM dùng chung: NVIDIA NIM là nguồn chính, Google Gemini là dự phòng.

Ba hàm công khai giữ nguyên tên để các module đang gọi không phải sửa:
- call_gemini_generate_json  -> JSON có cấu trúc (copilot, RAG)
- embed_texts_gemini / embed_texts -> vector cho RAG (một nguồn cho cả tài liệu lẫn câu hỏi)
- call_gemini_tool_turn      -> một lượt gọi công cụ cho trợ lý Moni (định dạng contents kiểu Gemini)
Có NVIDIA_API_KEY thì gọi NVIDIA trước; lỗi/hết giờ/sai định dạng thì chuyển sang Gemini (nếu có key)."""
from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import httpx

from backend.core.config import get_settings

_EMBED_CACHE: Dict[Tuple[str, str, int], List[float]] = {}
_EMBED_CACHE_MAX = 1024


def extract_json_object(raw_text: str) -> Optional[Dict[str, Any]]:
    """Extract a JSON dict from raw model text, stripping optional Markdown fences."""
    text = (raw_text or "").strip()
    if not text:
        return None
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except ValueError:
        m = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except ValueError:
            return None


def _normalize_model_id(model_name: str) -> str:
    clean = (model_name or "").strip()
    if clean.startswith("models/"):
        clean = clean[len("models/") :]
    return clean


def _extract_gemini_text(body: Dict[str, Any]) -> str:
    candidates = body.get("candidates") or []
    if not candidates:
        return ""
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    texts: List[str] = []
    for part in parts:
        if isinstance(part, dict) and not part.get("thought") and isinstance(part.get("text"), str):
            texts.append(part["text"])
    return "\n".join(texts).strip()


def _gemini_generate_json(
    system_prompt: str,
    user_prompt: str,
    *,
    model: Optional[str] = None,
    temperature: float = 0.2,
    thinking_level: str = "LOW",
    timeout: float = 20.0,
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Call Google Gemini generateContent REST API and parse a JSON object response."""
    cfg = get_settings()
    api_key = cfg.gemini_api_key
    target_model = _normalize_model_id(model or cfg.gemini_model)
    if not api_key:
        return None, "Chưa cấu hình GEMINI_API_KEY / GOOGLE_API_KEY."

    url = f"{cfg.gemini_base_url}/models/{target_model}:generateContent"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}

    def _build_payload(include_thinking: bool) -> Dict[str, Any]:
        gen_cfg: Dict[str, Any] = {
            "temperature": temperature,
            "responseMimeType": "application/json",
        }
        if include_thinking and thinking_level:
            gen_cfg["thinkingConfig"] = {
                "thinkingLevel": thinking_level,
                "includeThoughts": False,
            }
        return {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": gen_cfg,
        }

    try:
        use_thinking = bool(thinking_level)
        resp: Optional[httpx.Response] = None
        for attempt in range(2):
            resp = httpx.post(
                url,
                headers=headers,
                json=_build_payload(use_thinking),
                timeout=timeout,
            )
            if resp.status_code == 400 and use_thinking and attempt == 0:
                use_thinking = False
                continue
            if resp.status_code in (429, 500, 503) and attempt == 0:
                time.sleep(1.0)
                continue
            break

        if resp is None:
            return None, f"Không nhận được phản hồi từ Gemini ({target_model})."
        if resp.status_code != 200:
            return None, f"Gemini API ({target_model}) trả HTTP {resp.status_code}."

        raw_text = _extract_gemini_text(resp.json())
        parsed = extract_json_object(raw_text)
        if parsed is None:
            return None, f"Gemini ({target_model}) trả JSON chưa đúng định dạng."
        return parsed, f"Đang chạy {target_model} (Google Gemini API)."
    except Exception as exc:
        return None, f"Không kết nối được Gemini API ({type(exc).__name__})."


def _gemini_embed(
    texts: Sequence[str],
    *,
    task_type: str = "RETRIEVAL_DOCUMENT",
    output_dimensionality: int = 768,
    model: Optional[str] = None,
    timeout: float = 15.0,
) -> Optional[List[List[float]]]:
    """Embed texts via Google Gemini batchEmbedContents with bounded in-memory caching."""
    cfg = get_settings()
    api_key = cfg.gemini_api_key
    if not api_key or not texts:
        return None

    embed_model = _normalize_model_id(model or cfg.gemini_embedding_model)
    full_model = f"models/{embed_model}"
    url = f"{cfg.gemini_base_url}/{full_model}:batchEmbedContents"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}

    results: List[Optional[List[float]]] = [None] * len(texts)
    missing: List[Tuple[int, Tuple[str, str, int], str]] = []

    for idx, raw in enumerate(texts):
        clean = (raw or "").strip()
        digest = hashlib.sha256(f"{task_type}:{clean}".encode("utf-8")).hexdigest()
        cache_key = (embed_model, digest, output_dimensionality)
        cached = _EMBED_CACHE.get(cache_key)
        if cached is not None:
            results[idx] = cached
        else:
            missing.append((idx, cache_key, clean))

    if missing:
        try:
            for start in range(0, len(missing), 80):
                batch = missing[start : start + 80]
                req_items = [
                    {
                        "model": full_model,
                        "content": {"parts": [{"text": text}]},
                        "taskType": task_type,
                        "outputDimensionality": output_dimensionality,
                    }
                    for _, _, text in batch
                ]
                resp: Optional[httpx.Response] = None
                for attempt in range(2):
                    resp = httpx.post(
                        url,
                        headers=headers,
                        json={"requests": req_items},
                        timeout=timeout,
                    )
                    if resp.status_code in (429, 500, 503) and attempt == 0:
                        time.sleep(0.8)
                        continue
                    break
                if resp is None or resp.status_code != 200:
                    return None
                embeddings = resp.json().get("embeddings") or []
                if len(embeddings) != len(batch):
                    return None
                for (orig_idx, cache_key, _), emb_obj in zip(batch, embeddings):
                    vec = emb_obj.get("values")
                    if not isinstance(vec, list) or not vec:
                        return None
                    float_vec = [float(x) for x in vec]
                    if len(_EMBED_CACHE) >= _EMBED_CACHE_MAX:
                        _EMBED_CACHE.pop(next(iter(_EMBED_CACHE)))
                    _EMBED_CACHE[cache_key] = float_vec
                    results[orig_idx] = float_vec
        except Exception:
            return None

    return [vec for vec in results if vec is not None] if all(v is not None for v in results) else None


def _gemini_tool_turn(
    system_prompt: str,
    contents: List[Dict[str, Any]],
    function_declarations: List[Dict[str, Any]],
    *,
    model: Optional[str] = None,
    temperature: float = 0.2,
    thinking_level: str = "LOW",
    timeout: float = 20.0,
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Call Google Gemini generateContent with multi-turn function calling, preserving thoughtSignature."""
    cfg = get_settings()
    api_key = cfg.gemini_api_key
    target_model = _normalize_model_id(model or cfg.moni_model)
    if not api_key:
        return None, "Chưa cấu hình GEMINI_API_KEY / GOOGLE_API_KEY."

    url = f"{cfg.gemini_base_url}/models/{target_model}:generateContent"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}

    def _build_payload(include_thinking: bool) -> Dict[str, Any]:
        gen_cfg: Dict[str, Any] = {"temperature": temperature}
        if include_thinking and thinking_level:
            gen_cfg["thinkingConfig"] = {
                "thinkingLevel": thinking_level,
                "includeThoughts": False,
            }
        payload: Dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": gen_cfg,
        }
        if function_declarations:
            payload["tools"] = [{"functionDeclarations": function_declarations}]
            payload["toolConfig"] = {"functionCallingConfig": {"mode": "AUTO"}}
        return payload

    try:
        use_thinking = bool(thinking_level)
        resp: Optional[httpx.Response] = None
        for attempt in range(2):
            resp = httpx.post(
                url,
                headers=headers,
                json=_build_payload(use_thinking),
                timeout=timeout,
            )
            if resp.status_code == 400 and use_thinking and attempt == 0:
                use_thinking = False
                continue
            if resp.status_code in (429, 500, 503) and attempt == 0:
                time.sleep(0.8)
                continue
            break

        if resp is None:
            return None, f"Không nhận được phản hồi từ Gemini ({target_model})."
        if resp.status_code != 200:
            return None, f"Gemini API ({target_model}) trả HTTP {resp.status_code}."

        body = resp.json()
        candidates = body.get("candidates") or []
        if not candidates:
            return None, f"Gemini ({target_model}) không trả candidate."

        content = candidates[0].get("content") or {}
        parts = content.get("parts") or []
        function_calls: List[Dict[str, Any]] = []
        for idx, part in enumerate(parts):
            if isinstance(part, dict) and isinstance(part.get("functionCall"), dict):
                fc = part["functionCall"]
                function_calls.append(
                    {
                        "id": str(fc.get("id") or f"call_{idx}"),
                        "name": str(fc.get("name") or ""),
                        "args": fc.get("args") if isinstance(fc.get("args"), dict) else {},
                    }
                )

        return (
            {
                "model": target_model,
                "raw_content": {
                    "role": str(content.get("role") or "model"),
                    "parts": parts,
                },
                "parts": parts,
                "function_calls": function_calls,
                "text": _extract_gemini_text(body),
                "usage": body.get("usageMetadata") or {},
            },
            f"Đang chạy {target_model} (Google Gemini API).",
        )
    except Exception as exc:
        return None, f"Không kết nối được Gemini API ({type(exc).__name__})."



# ============================================================== NVIDIA NIM (OpenAI-compatible)
_NV_EMBED_CACHE: Dict[Tuple[str, str], List[float]] = {}


def _nvidia_chat(messages: List[Dict[str, Any]], *, tools: Optional[List[Dict[str, Any]]] = None,
                 temperature: float = 0.2, max_tokens: int = 1500, timeout: float = 25.0,
                 model: Optional[str] = None) -> Tuple[Optional[Dict[str, Any]], str]:
    cfg = get_settings()
    if not cfg.nvidia_api_key:
        return None, "Chưa cấu hình NVIDIA_API_KEY."
    nv_model = model or cfg.nvidia_model
    body: Dict[str, Any] = {
        "model": nv_model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens,
        # Tắt suy luận: trả lời trong vài giây thay vì ~40s, chất lượng tiếng Việt vẫn tốt (đã đo)
        "chat_template_kwargs": {"enable_thinking": False},
    }
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    try:
        resp = None
        for attempt in range(2):
            resp = httpx.post(f"{cfg.nvidia_base_url}/chat/completions",
                              headers={"Authorization": f"Bearer {cfg.nvidia_api_key}"}, json=body, timeout=timeout)
            if resp.status_code in (429, 500, 502, 503) and attempt == 0:
                time.sleep(0.8)
                continue
            break
        if resp is None or resp.status_code != 200:
            return None, f"NVIDIA ({nv_model}) trả HTTP {getattr(resp, 'status_code', '?')}."
        choices = resp.json().get("choices") or []
        if not choices:
            return None, f"NVIDIA ({nv_model}) không trả kết quả."
        return choices[0].get("message") or {}, f"Đang chạy {nv_model} (NVIDIA NIM)."
    except Exception as exc:
        return None, f"Không kết nối được NVIDIA ({type(exc).__name__})."


def call_gemini_generate_json(
    system_prompt: str,
    user_prompt: str,
    *,
    model: Optional[str] = None,
    nvidia_model: Optional[str] = None,
    temperature: float = 0.2,
    thinking_level: str = "LOW",
    timeout: float = 20.0,
) -> Tuple[Optional[Dict[str, Any]], str]:
    """JSON có cấu trúc: NVIDIA trước, Gemini dự phòng."""
    cfg = get_settings()
    nv_note = ""
    target_nv = (nvidia_model or cfg.nvidia_fast_model).strip()
    if cfg.nvidia_api_key:
        msg, nv_note = _nvidia_chat([{"role": "system", "content": system_prompt + "\nChỉ trả về một đối tượng JSON hợp lệ."},
                                     {"role": "user", "content": user_prompt}], temperature=temperature, timeout=timeout,
                                    model=target_nv)
        parsed = extract_json_object((msg or {}).get("content") or "") if msg is not None else None
        if parsed is not None:
            return parsed, nv_note
        if msg is not None:
            nv_note = f"NVIDIA ({target_nv}) trả JSON chưa đúng định dạng."
        if not cfg.gemini_api_key:
            return None, nv_note
    parsed, note = _gemini_generate_json(system_prompt, user_prompt, model=model, temperature=temperature,
                                         thinking_level=thinking_level, timeout=timeout)
    if nv_note and parsed is not None:
        note = f"{note} (dự phòng vì: {nv_note})"
    return parsed, note


def _nvidia_embed(texts: Sequence[str], task_type: str, timeout: float = 15.0) -> Optional[List[List[float]]]:
    cfg = get_settings()
    if not cfg.nvidia_api_key or not texts:
        return None
    input_type = "query" if "QUERY" in (task_type or "").upper() else "passage"
    out: List[Optional[List[float]]] = []
    missing = []
    for t in texts:
        key = (input_type, hashlib.sha256((t or "").strip().encode("utf-8")).hexdigest())
        v = _NV_EMBED_CACHE.get(key)
        out.append(v)
        if v is None:
            missing.append((len(out) - 1, key, (t or "").strip() or " "))
    try:
        for start in range(0, len(missing), 50):
            batch = missing[start:start + 50]
            resp = httpx.post(f"{cfg.nvidia_base_url}/embeddings", headers={"Authorization": f"Bearer {cfg.nvidia_api_key}"},
                              json={"model": cfg.nvidia_embedding_model, "input": [b[2] for b in batch],
                                    "input_type": input_type, "encoding_format": "float", "truncate": "END"},
                              timeout=timeout)
            if resp.status_code != 200:
                return None
            data = sorted(resp.json().get("data") or [], key=lambda d: d.get("index", 0))
            if len(data) != len(batch):
                return None
            for (idx, key, _), d in zip(batch, data):
                vec = [float(x) for x in d.get("embedding") or []]
                if not vec:
                    return None
                if len(_NV_EMBED_CACHE) >= _EMBED_CACHE_MAX:
                    _NV_EMBED_CACHE.pop(next(iter(_NV_EMBED_CACHE)))
                _NV_EMBED_CACHE[key] = vec
                out[idx] = vec
    except Exception:
        return None
    return out if all(v is not None for v in out) else None  # type: ignore[return-value]


def embed_texts(texts: Sequence[str], *, task_type: str = "RETRIEVAL_DOCUMENT",
                provider: Optional[str] = None) -> Tuple[Optional[List[List[float]]], str]:
    """Trả (vectors, nguồn). Truyền provider của lần nhúng tài liệu khi nhúng câu hỏi, để hai bên cùng một mô hình
    (vector NVIDIA và Gemini khác số chiều, không so được với nhau)."""
    cfg = get_settings()
    if provider in (None, "nvidia") and cfg.nvidia_api_key:
        vecs = _nvidia_embed(texts, task_type)
        if vecs is not None or provider == "nvidia":
            return vecs, "nvidia"
    if provider in (None, "gemini") and cfg.gemini_api_key:
        return _gemini_embed(texts, task_type=task_type), "gemini"
    return None, provider or ""


def embed_texts_gemini(texts: Sequence[str], *, task_type: str = "RETRIEVAL_DOCUMENT", **kw: Any) -> Optional[List[List[float]]]:
    """Giữ tương thích tên cũ: chỉ dùng Gemini."""
    return _gemini_embed(texts, task_type=task_type, **kw)


# ---- Chuyển định dạng Gemini (contents/functionDeclarations) <-> OpenAI (messages/tools) ----
def _lower_schema_types(schema: Any) -> Any:
    if isinstance(schema, dict):
        return {k: (v.lower() if k == "type" and isinstance(v, str) else _lower_schema_types(v)) for k, v in schema.items()}
    if isinstance(schema, list):
        return [_lower_schema_types(x) for x in schema]
    return schema


def _gemini_tools_to_openai(decls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [{"type": "function", "function": {"name": d.get("name", ""), "description": d.get("description", ""),
                                              "parameters": _lower_schema_types(d.get("parameters") or {"type": "object", "properties": {}})}}
            for d in decls or []]


def _gemini_contents_to_openai(system_prompt: str, contents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    msgs: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    pending_ids: List[str] = []
    for ci, c in enumerate(contents or []):
        parts = c.get("parts") or []
        texts = [p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str) and not p.get("thought")]
        calls = [p["functionCall"] for p in parts if isinstance(p, dict) and isinstance(p.get("functionCall"), dict)]
        resps = [p["functionResponse"] for p in parts if isinstance(p, dict) and isinstance(p.get("functionResponse"), dict)]
        if c.get("role") == "model":
            m: Dict[str, Any] = {"role": "assistant", "content": "\n".join(texts)}
            if calls:
                tcs = []
                for pi, fc in enumerate(calls):
                    cid = str(fc.get("id") or f"call_{ci}_{pi}")
                    tcs.append({"id": cid, "type": "function",
                                "function": {"name": fc.get("name", ""), "arguments": json.dumps(fc.get("args") or {}, ensure_ascii=False)}})
                m["tool_calls"] = tcs
                pending_ids = [t["id"] for t in tcs]
            msgs.append(m)
        elif resps:
            for fr in resps:
                cid = str(fr.get("id") or (pending_ids.pop(0) if pending_ids else "call_0"))
                if fr.get("id") and cid in pending_ids:
                    pending_ids.remove(cid)
                msgs.append({"role": "tool", "tool_call_id": cid,
                             "content": json.dumps(fr.get("response"), ensure_ascii=False, default=str)})
        else:
            msgs.append({"role": "user", "content": "\n".join(texts)})
    return msgs


def call_gemini_tool_turn(
    system_prompt: str,
    contents: List[Dict[str, Any]],
    function_declarations: List[Dict[str, Any]],
    *,
    model: Optional[str] = None,
    temperature: float = 0.2,
    thinking_level: str = "LOW",
    timeout: float = 20.0,
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Một lượt gọi công cụ: NVIDIA trước, Gemini dự phòng. Kết quả luôn theo định dạng Gemini mà moni_service dùng,
    nên có thể đổi nguồn giữa các lượt mà lịch sử hội thoại vẫn đúng."""
    cfg = get_settings()
    nv_note = ""
    if cfg.nvidia_api_key:
        nemo_nv_model = cfg.nvidia_fast_model
        msg, nv_note = _nvidia_chat(_gemini_contents_to_openai(system_prompt, contents),
                                    tools=_gemini_tools_to_openai(function_declarations) or None,
                                    temperature=temperature, timeout=timeout,
                                    model=nemo_nv_model)
        if msg is not None:
            text = (msg.get("content") or "").strip()
            calls = []
            for i, tc in enumerate(msg.get("tool_calls") or []):
                fn = tc.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except ValueError:
                    args = {}
                calls.append({"id": str(tc.get("id") or f"call_{i}"), "name": str(fn.get("name") or ""),
                              "args": args if isinstance(args, dict) else {}})
            if text or calls:
                parts: List[Dict[str, Any]] = ([{"text": text}] if text else []) + \
                    [{"functionCall": {"id": c["id"], "name": c["name"], "args": c["args"]}} for c in calls]
                return ({"model": nemo_nv_model, "raw_content": {"role": "model", "parts": parts}, "parts": parts,
                         "function_calls": calls, "text": text, "usage": {}}, nv_note)
            nv_note = f"NVIDIA ({nemo_nv_model}) trả lời rỗng."
        if not cfg.gemini_api_key:
            return None, nv_note
    res, note = _gemini_tool_turn(system_prompt, contents, function_declarations, model=model,
                                  temperature=temperature, thinking_level=thinking_level, timeout=timeout)
    if nv_note and res is not None:
        note = f"{note} (dự phòng vì: {nv_note})"
    return res, note
