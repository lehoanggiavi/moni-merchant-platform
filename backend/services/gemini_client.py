"""Shared Google Gemini REST client (gemini-3.5-flash generation & gemini-embedding-001)."""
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


def call_gemini_generate_json(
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


def embed_texts_gemini(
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
