"""Tầng AI: STT/LLM qua adapter, rồi CODE kiểm tra (schema → số tiền → bảng giá → khớp người).

Nguyên tắc "AI hiểu, luật quyết, người bấm": đầu ra của LLM chỉ là đề xuất. Mọi kết quả đều
đi qua `validate_and_enrich`, và không có đường nào từ đây tự ghi nợ hay gạch nợ.

Chọn nhà cung cấp bằng biến môi trường:
  SONO_LLM_PROVIDER = rules (mặc định, offline) | openai_compat
  SONO_LLM_BASE_URL, SONO_LLM_API_KEY, SONO_LLM_MODEL   (cho openai_compat: OpenRouter, OpenAI, ...)
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Literal, Optional, Protocol, Sequence

from pydantic import BaseModel, Field, ValidationError

from backend.core.security import mask_pii

from . import rule_parser
from .vn_text import DIGITS, norm, parse_amount_words, spoken_vnd, tokenize

PROMPT_VERSION = "sono-parse-v2"  # v2: prompt chung cho 4 nhóm ngành


class ParsedItem(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    qty: int = Field(ge=1, le=999)


class LLMParse(BaseModel):
    """Schema cố định LLM phải trả về."""

    action: Literal["ghi_no", "tru_no", "xoa_no", "hoi"]
    debtor_mention: str = Field(default="", max_length=120)
    items: List[ParsedItem] = Field(default_factory=list)
    amount_vnd: Optional[int] = Field(default=None, ge=0, le=200_000_000)
    amount_spoken: str = Field(default="", max_length=80)
    missing: List[Literal["action", "debtor_mention", "amount_vnd", "items"]] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    full_balance: bool = False


LLM_JSON_SCHEMA: Dict[str, Any] = {
    "name": "sono_parse",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["action", "debtor_mention", "items", "amount_vnd", "amount_spoken", "missing",
                     "confidence", "full_balance"],
        "properties": {
            "action": {"type": "string", "enum": ["ghi_no", "tru_no", "xoa_no", "hoi"]},
            "debtor_mention": {"type": "string"},
            "items": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["name", "qty"],
                "properties": {"name": {"type": "string"}, "qty": {"type": "integer"}}}},
            "amount_vnd": {"type": ["integer", "null"]},
            "amount_spoken": {"type": "string"},
            "missing": {"type": "array", "items": {"type": "string",
                                                   "enum": ["action", "debtor_mention", "amount_vnd", "items"]}},
            "confidence": {"type": "number"},
            "full_balance": {"type": "boolean"},
        },
    },
}

SYSTEM_PROMPT = """Bạn chuyển câu nói của chủ quán nhỏ Việt Nam (tạp hóa, quán ăn uống, tiệm dịch vụ, shop online) thành JSON ghi sổ nợ. Chỉ trả JSON đúng schema.
- action: ghi_no (khách lấy/mua chịu, ghi sổ, còn thiếu tiền dịch vụ, cộng tác viên lấy hàng), tru_no (khách trả/đưa/chuyển tiền), xoa_no (chủ quán xóa nợ), hoi (hỏi số nợ hoặc không rõ).
- debtor_mention: nguyên văn cách gọi người nợ, gồm danh xưng (vd "chị KH_1"). Tên người đã được thay bằng mã KH_n, giữ nguyên mã.
- amount_vnd: số tiền VND. Ở quán nhỏ, không nói đơn vị thì hiểu là nghìn: "tám lăm" = 85000, "năm chục" = 50000,
  "một trăm hai" = 120000, "hai trăm rưỡi" = 250000, "một củ hai" = 1200000, "hai xị" = 200000, "lăm/nhăm" = 5, "mốt" = 1, "tư" = 4.
- amount_spoken: đúng cụm từ chỉ số tiền trong câu. Không được tự tính tổng từ giá món hàng.
- Số đứng trước món hàng là số lượng, không phải tiền. "chục trứng" = 10 quả.
- full_balance = true khi khách "trả hết" mà không nói số tiền.
- missing: liệt kê trường không có trong câu. Không đoán.
Ví dụ: "Chị Hoa đầu hẻm lấy hai gói mì với chai dầu, tám lăm nghìn" ->
{"action":"ghi_no","debtor_mention":"chị KH_1 đầu hẻm","items":[{"name":"gói mì","qty":2},{"name":"chai dầu","qty":1}],
"amount_vnd":85000,"amount_spoken":"tám lăm nghìn","missing":[],"confidence":0.9,"full_balance":false}"""


class ParseProvider(Protocol):
    name: str

    def parse(self, text: str, price_book: Sequence[Dict[str, Any]]) -> Dict[str, Any]: ...


class RuleProvider:
    name = "rules"

    def parse(self, text: str, price_book: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        return rule_parser.parse_utterance(text, price_book)


class OpenAICompatProvider:
    """Một lần gọi Chat Completions, JSON schema cố định, temperature 0, kèm cache câu trùng."""

    name = "openai_compat"
    _cache: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    _cache_max = 256

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 8.0):
        self.base_url, self.api_key, self.model, self.timeout = base_url.rstrip("/"), api_key, model, timeout

    def parse(self, text: str, price_book: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        import hashlib
        import time

        import httpx

        pb_hash = hashlib.sha256(json.dumps(list(price_book), sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]
        cache_key = (self.model, pb_hash, text.strip())
        cached = self._cache.get(cache_key)
        if cached is not None:
            return json.loads(json.dumps(cached))

        body = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": 1024,  # đủ cho model có thinking tokens không bị cắt JSON
            "response_format": {"type": "json_schema", "json_schema": LLM_JSON_SCHEMA},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
        }
        for attempt in range(2):  # thử lại 1 lần khi bị giới hạn tần suất / quá tải
            resp = httpx.post(f"{self.base_url}/chat/completions", json=body, timeout=self.timeout,
                              headers={"Authorization": f"Bearer {self.api_key}"})
            if resp.status_code in (429, 500, 503) and attempt == 0:
                time.sleep(1.5)
                continue
            resp.raise_for_status()
            parsed = json.loads(resp.json()["choices"][0]["message"]["content"])
            if len(self._cache) >= self._cache_max:
                self._cache.pop(next(iter(self._cache)))
            self._cache[cache_key] = parsed
            return json.loads(json.dumps(parsed))
        raise RuntimeError("unreachable")


def get_provider() -> ParseProvider:
    kind = os.environ.get("SONO_LLM_PROVIDER", "rules").strip().lower()
    if kind == "openai_compat":
        return OpenAICompatProvider(
            os.environ.get("SONO_LLM_BASE_URL", "https://api.openai.com/v1"),
            os.environ.get("SONO_LLM_API_KEY", ""),
            os.environ.get("SONO_LLM_MODEL", "gemini-3.5-flash-lite"),
            timeout=float(os.environ.get("SONO_LLM_TIMEOUT", "15")),
        )
    return RuleProvider()


# ---------------- Che PII trước khi gửi ra ngoài ----------------
def mask_names(text: str, aliases: Sequence[Dict[str, Any]] = ()) -> tuple[str, Dict[str, str]]:
    """Thay tên người nợ bằng KH_n và che số điện thoại/tài khoản. Trả (văn bản, bảng tra ngược).

    Chỉ che token tên ngay sau danh xưng trong cụm người nợ (lấy từ bộ luật) và tên trong các sổ đã có,
    để không bao giờ đụng vào số lượng/số tiền như "ba lon bia", "ba mươi nghìn".
    """
    tokens = tokenize(text)
    targets = set()
    span, _ = rule_parser.extract_debtor(tokens)
    if span and span[1] - span[0] >= 2:
        targets.add(span[0] + 1)
        # Che thêm họ/tên đệm viết hoa nối tiếp (vd 'Chị Nguyễn Thị Hoa' -> KH_1 KH_2 KH_3).
        for idx in range(span[0] + 2, span[1]):
            raw_tok = tokens[idx].raw
            if raw_tok and raw_tok[0].isupper() and tokens[idx].n not in DIGITS:
                targets.add(idx)
            else:
                break
    known = set()
    for a in aliases:
        core = [t for t in norm(a["alias"]).split() if t not in rule_parser.HONORIFICS]
        if core and core[0] not in DIGITS:  # tên trùng chữ số (Ba, Bảy, Tư) chỉ che qua cụm người nợ
            known.add(core[0])
    for i in range(1, len(tokens)):
        if rule_parser._is_honorific_token(tokens[i - 1]) and tokens[i].n in known:
            targets.add(i)
    mapping: Dict[str, str] = {}
    by_name: Dict[str, str] = {}
    pieces, pos = [], 0
    for i in sorted(targets):
        tok = tokens[i]
        key = by_name.get(tok.raw) or f"KH_{len(mapping) + 1}"
        by_name[tok.raw], mapping[key] = key, tok.raw
        pieces.append(text[pos:tok.start] + key)
        pos = tok.end
    pieces.append(text[pos:])
    return mask_pii("".join(pieces)), mapping


def unmask(text: str, mapping: Dict[str, str]) -> str:
    # Mã dài trước: 'KH_10' phải được thay trước 'KH_1'.
    for key in sorted(mapping, key=len, reverse=True):
        text = text.replace(key, mapping[key])
    return text


# ---------------- Kiểm tra bằng code ----------------
def _digit_swap(a: int, b: int) -> bool:
    """85.000 vs 58.000: hai số nghìn đảo chữ số cho nhau."""
    sa, sb = str(a // 1000), str(b // 1000)
    return a % 1000 == 0 and b % 1000 == 0 and len(sa) == 2 and sa[::-1] == sb and sa != sb


def price_check(items: Sequence[Dict[str, Any]], amount: Optional[int],
                price_book: Sequence[Dict[str, Any]], mode: str = "exact") -> Dict[str, Any]:
    """mode="exact": số tiền phải gần tổng bảng giá (±15%). mode="max" (dịch vụ ghi phần CÒN THIẾU):
    thấp hơn giá là bình thường, chỉ hỏi lại khi vượt giá quá 15%."""
    by_alias: Dict[str, Dict[str, Any]] = {}
    for p in price_book:
        for alias in [p["name"], *p.get("aliases", [])]:
            by_alias[norm(alias)] = p
    priced, unknown, expected = [], [], 0
    for it in items:
        p = by_alias.get(norm(it["name"]))
        if p is None:
            unknown.append(it["name"])
            continue
        line = p["price"] * it["qty"]
        expected += line
        priced.append({"name": p["name"], "qty": it["qty"], "unit_price": p["price"], "line_total": line})
    result: Dict[str, Any] = {"priced_items": priced, "unknown_items": unknown,
                              "expected_vnd": expected if priced and not unknown else None,
                              "status": "no_price_data", "question": None}
    exp = result["expected_vnd"]
    if exp is None or amount is None:
        return result
    diff = abs(amount - exp) / exp
    if diff <= 0.15 or (mode == "max" and amount < exp):
        result["status"] = "ok"
    else:
        result["status"] = "mismatch"
        if _digit_swap(amount, exp):
            result["question"] = (f"{spoken_vnd(amount)} hay {spoken_vnd(exp)}? Theo bảng giá quán là "
                                  f"{spoken_vnd(exp)}.")
        else:
            result["question"] = (f"Số tiền {spoken_vnd(amount)} lệch bảng giá ({spoken_vnd(exp)}). "
                                  f"Cậu xác nhận lại giúp nhé?")
    return result


def resolve_debtor(mention: str, aliases: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Khớp cách gọi với các sổ của quán. Chỉ dùng tên quán tự đặt, không dùng danh bạ."""
    if not mention:
        return {"status": "missing", "candidates": [], "relationship_id": None}
    m_tokens = norm(mention).split()
    m_core = [t for t in m_tokens if t not in rule_parser.HONORIFICS]
    scored = []
    for a in aliases:
        a_tokens = norm(a["alias"]).split()
        a_core = [t for t in a_tokens if t not in rule_parser.HONORIFICS]
        if not m_core or not a_core:
            continue
        if m_tokens == a_tokens:
            score = 1.0
        else:
            overlap = len(set(m_core) & set(a_core))
            if overlap == 0 or m_core[0] != a_core[0]:  # tên chính phải trùng
                continue
            score = overlap / max(len(set(m_core) | set(a_core)), 1)
            if m_tokens[0] == a_tokens[0]:
                score += 0.1
        scored.append({"relationship_id": a["id"], "alias": a["alias"], "score": round(min(score, 1.0), 2)})
    scored.sort(key=lambda x: -x["score"])
    if not scored:
        return {"status": "new", "candidates": [], "relationship_id": None}
    top = scored[0]
    second = scored[1]["score"] if len(scored) > 1 else 0.0
    if top["score"] >= 0.99 or (top["score"] >= 0.5 and top["score"] - second >= 0.25):
        return {"status": "resolved", "candidates": scored[:3], "relationship_id": top["relationship_id"]}
    return {"status": "ambiguous", "candidates": scored[:3], "relationship_id": None,
            "question": " hay ".join(c["alias"] for c in scored[:3]) + "?"}


def validate_and_enrich(raw: Dict[str, Any], text: str, price_book: Sequence[Dict[str, Any]],
                        aliases: Sequence[Dict[str, Any]], price_mode: str = "exact") -> Dict[str, Any]:
    questions: List[str] = []
    try:
        parsed = LLMParse.model_validate(raw)
    except ValidationError as exc:
        return {"ok": False, "error": "llm_schema_invalid", "detail": exc.errors(include_url=False),
                "questions": ["Tớ chưa hiểu câu này, cậu nói lại hoặc gõ chữ giúp nhé?"]}

    out = parsed.model_dump()
    # 1) Số tiền: đọc lại cụm "amount_spoken" bằng code; LLM và code phải khớp nhau.
    if parsed.amount_spoken:
        spoken_tokens = [t.n for t in tokenize(parsed.amount_spoken)]
        mp = parse_amount_words(spoken_tokens)
        if mp is not None and parsed.amount_vnd is not None and mp.value != parsed.amount_vnd:
            questions.append(f"Cậu nói \"{parsed.amount_spoken}\" là {spoken_vnd(mp.value)} hay "
                             f"{spoken_vnd(parsed.amount_vnd)}?")
            out["amount_conflict"] = {"llm": parsed.amount_vnd, "code": mp.value}
        if parsed.amount_spoken.lower() not in text.lower() and norm(parsed.amount_spoken) not in norm(text):
            questions.append("Số tiền không có trong câu nói, cậu đọc lại số tiền giúp nhé?")
            out["amount_vnd"] = None
    elif parsed.amount_vnd is not None and parsed.action in ("ghi_no", "tru_no"):
        questions.append("Tớ không thấy số tiền trong câu, cậu đọc lại số tiền giúp nhé?")
        out["amount_vnd"] = None

    # 2) Bảng giá
    pc = price_check([i.model_dump() for i in parsed.items], out["amount_vnd"], price_book, mode=price_mode)
    out["price_check"] = pc
    if pc["question"]:
        questions.append(pc["question"])
    if out["amount_vnd"] is None and parsed.action == "ghi_no":
        if pc["expected_vnd"]:
            out["suggested_amount_vnd"] = pc["expected_vnd"]
            questions.append(f"Theo bảng giá là {spoken_vnd(pc['expected_vnd'])}, đúng không?")
        elif "amount_vnd" not in out["missing"]:
            out["missing"].append("amount_vnd")

    # 3) Khớp người. Tên sổ xuất hiện nguyên văn trong câu thắng cách LLM cắt tên
    #    (vd LLM trả "cô Lan" trong khi câu nói là "cô Lan bán rau").
    padded = f" {norm(text)} "
    in_text = [a for a in aliases if f" {norm(a['alias'])} " in padded]
    if in_text:
        best = max(in_text, key=lambda a: len(norm(a["alias"])))
        res = {"status": "resolved", "relationship_id": best["id"], "via": "alias_in_text",
               "candidates": [{"relationship_id": best["id"], "alias": best["alias"], "score": 1.0}]}
        if norm(parsed.debtor_mention) != norm(best["alias"]):
            out["debtor_mention_llm"] = parsed.debtor_mention
            out["debtor_mention"] = best["alias"]
    else:
        res = resolve_debtor(parsed.debtor_mention, aliases)
    out["debtor"] = res
    if res["status"] == "missing":
        questions.append("Ghi cho ai vậy cậu?")
    elif res["status"] == "ambiguous":
        questions.append(res["question"])
    elif res["status"] == "new" and parsed.action == "ghi_no":
        questions.append(f"\"{parsed.debtor_mention}\" là khách mới, tạo sổ mới nhé?")

    # 4) Hỏi đúng trường còn thiếu
    asks = {"action": "Cậu muốn ghi nợ, trừ nợ hay xóa nợ?", "amount_vnd": "Bao nhiêu tiền vậy cậu?"}
    for f in out["missing"]:
        if f in asks and asks[f] not in questions:
            questions.append(asks[f])

    out["questions"] = questions
    out["ready"] = not questions and parsed.action in ("ghi_no", "tru_no", "xoa_no")
    out["ok"] = True
    return out


def parse_text(text: str, price_book: Sequence[Dict[str, Any]], aliases: Sequence[Dict[str, Any]],
               provider: Optional[ParseProvider] = None, price_mode: str = "exact") -> Dict[str, Any]:
    provider = provider or get_provider()
    mapping: Dict[str, str] = {}
    send_text = text
    if provider.name != "rules":
        send_text, mapping = mask_names(text, aliases)
    try:
        raw = provider.parse(send_text, price_book)
    except Exception as exc:  # mạng lỗi, timeout, JSON hỏng: rơi về bộ luật
        raw = RuleProvider().parse(text, price_book)
        code = getattr(getattr(exc, "response", None), "status_code", None)
        raw["_fallback_reason"] = f"{type(exc).__name__}{f' {code}' if code else ''}"
        provider_used = "rules(fallback)"
    else:
        provider_used = provider.name
    if mapping and isinstance(raw, dict):
        for k in ("debtor_mention", "amount_spoken"):
            if isinstance(raw.get(k), str):
                raw[k] = unmask(raw[k], mapping)
        for it in raw.get("items") or []:
            if isinstance(it, dict) and isinstance(it.get("name"), str):
                it["name"] = unmask(it["name"], mapping)
    if isinstance(raw, dict) and "KH_" in str(raw.get("debtor_mention", "")):
        # LLM bịa người nợ từ mã giữ chỗ (vd chép từ ví dụ trong prompt): coi như thiếu tên.
        raw["debtor_mention"] = ""
        raw["missing"] = sorted(set(raw.get("missing") or []) | {"debtor_mention"})
    fallback = raw.pop("_fallback_reason", None)
    result = validate_and_enrich(raw, text, price_book, aliases, price_mode=price_mode)
    result["provider"] = provider_used
    result["prompt_version"] = PROMPT_VERSION
    if fallback:
        result["fallback_reason"] = fallback
    return result
