"""Bộ hiểu câu nói bằng luật, chạy offline. Đây là bản DỰ PHÒNG, không phải AI chính.

Trả về đúng schema mà LLM phải trả (xem `ai.py`), để hai đường đi chung một tầng kiểm tra.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .vn_text import (
    DIGITS,
    MONEY_MARKERS,
    Token,
    is_number_token,
    norm,
    parse_amount_words,
    parse_quantity_words,
    tokenize,
)

HONORIFICS = {"chi", "anh", "co", "chu", "bac", "em", "ba", "ong", "thim", "di", "cau", "mo", "be", "con", "o"}
UNIT_WORDS = {"goi", "chai", "lon", "hop", "bich", "cai", "cay", "ky", "kg", "lit", "loc", "thung", "bao",
              "vi", "tui", "qua", "trai", "hu", "tuyp", "cuon", "ket", "o", "cuc", "chuc", "lang", "lo", "bo"}
CONNECTORS = {"voi", "va", "them", "het", "tong", "cong", "la", "tien"}

# Cụm từ hành động (đã bỏ dấu). Thứ tự quan trọng: kiểm tra xóa/hỏi/trả trước ghi.
ACTION_PATTERNS: List[Tuple[str, List[str]]] = [
    ("xoa_no", [r"\bxoa no\b", r"\bxoa so\b", r"\bbo no\b", r"\bcho luon\b", r"\bkhong lay tien\b"]),
    ("hoi", [r"\bbao nhieu\b", r"\bcon no\b.*\b(bao nhieu|khong|chua)\b", r"\?$", r"\bkiem tra no\b"]),
    ("tru_no", [r"\btra\b", r"\bdua\b", r"\bgui\b", r"\bthanh toan\b", r"\bchuyen\b"]),
    ("ghi_no", [r"\blay\b", r"\bmua\b", r"\bghi\b", r"\bthieu\b", r"\bchiu\b", r"\bno\b"]),
]
# Động từ ngăn cách tên người với phần còn lại.
VERB_WORDS = {"lay", "mua", "tra", "dua", "gui", "thieu", "chuyen", "con", "no", "thanh",
              "ghi"}  # ghi: quán ăn "Chị Mai ghi hai ly...". Không thêm "làm": bỏ dấu thành "lam" = số 5
LEAD_PHRASES = [["ghi", "no", "cho"], ["ghi", "so", "cho"], ["ghi", "cho"], ["ghi", "no"], ["xoa", "no", "cho"],
                ["xoa", "no"], ["xoa", "so", "cho"], ["cho"]]
TRAILING_FILLERS = {"da", "vua", "moi", "nay", "hom", "nua", "cung", "de"}


def _has_accents(text: str) -> bool:
    return norm(text) != re.sub(r"\s+", " ", text.lower()).strip()


def detect_action(text: str) -> Tuple[Optional[str], float]:
    n = norm(text)
    raw = text.lower()
    for action, pats in ACTION_PATTERNS:
        for p in pats:
            if re.search(p, n):
                if action == "tru_no" and p == r"\btra\b" and _has_accents(text) and "trả" not in raw:
                    continue  # 'trà' (đồ uống) chứ không phải 'trả'
                return action, 0.9
    return None, 0.0


def _match_seq(tokens: Sequence[Token], start: int, seq: Sequence[str]) -> bool:
    return all(start + k < len(tokens) and tokens[start + k].n == s for k, s in enumerate(seq))


def _is_honorific_token(tok: Token) -> bool:
    if tok.n not in HONORIFICS:
        return False
    # 'o' chỉ là danh xưng ('o Hoa' miền Trung) khi không phải chữ 'ở/ờ/ớ/ỡ/ợ'.
    if tok.n == "o" and tok.raw.lower() in {"ở", "ờ", "ớ", "ỡ", "ợ"}:
        return False
    return True


def extract_debtor(tokens: List[Token]) -> Tuple[Optional[Tuple[int, int]], str]:
    """Trả (khoảng token [a, b), nguyên văn) của tên người nợ."""
    if not tokens:
        return None, ""
    start = 0
    for phrase in LEAD_PHRASES:
        if _match_seq(tokens, 0, phrase):
            start = len(phrase)
            break
    # Tên bắt đầu bằng danh xưng; nếu đầu câu là động từ thì không có tên.
    if start >= len(tokens) or not _is_honorific_token(tokens[start]):
        return None, ""
    end = start + 1
    while end < len(tokens):
        t = tokens[end]
        if t.n in VERB_WORDS and end > start + 1:
            break
        # Sau 'ghi cho X', tên dừng ở số lượng/đơn vị đầu tiên (nhưng giữ 'tầng hai', 'bảy').
        if start > 0 and end > start + 1 and (t.n in UNIT_WORDS or (is_number_token(t) and end + 1 < len(tokens)
                                                                  and tokens[end + 1].n in UNIT_WORDS)):
            break
        end += 1
    while end > start + 1 and tokens[end - 1].n in TRAILING_FILLERS:
        end -= 1
    span = (start, end)
    raw = " ".join(t.raw for t in tokens[start:end])
    return span, raw


def _number_spans(tokens: List[Token], skip: Set[int]) -> List[Tuple[int, int]]:
    spans, i = [], 0
    while i < len(tokens):
        if i in skip or not is_number_token(tokens[i]):
            i += 1
            continue
        j = i
        while j < len(tokens) and j not in skip and is_number_token(tokens[j]):
            j += 1
        spans.append((i, j))
        i = j
    return spans


def _price_index(price_book: Sequence[Dict[str, Any]]) -> List[Tuple[List[str], Dict[str, Any]]]:
    idx = []
    for item in price_book:
        for alias in [item["name"], *item.get("aliases", [])]:
            idx.append((norm(alias).split(), item))
    idx.sort(key=lambda x: -len(x[0]))  # khớp cụm dài trước
    return idx


def extract_items(tokens: List[Token], skip: Set[int], price_book: Sequence[Dict[str, Any]],
                  number_spans: List[Tuple[int, int]]) -> Tuple[List[Dict[str, Any]], Set[Tuple[int, int]]]:
    """Tìm món hàng và số lượng. Trả (danh sách món, các cụm số đã dùng làm số lượng)."""
    index = _price_index(price_book)
    used_spans: Set[Tuple[int, int]] = set()
    span_by_end = {e: (s, e) for s, e in number_spans}
    items: List[Dict[str, Any]] = []
    claimed: Set[int] = set(skip)
    i = 0
    while i < len(tokens):
        if i in claimed:
            i += 1
            continue
        hit = None
        for words, item in index:
            if all(i + k < len(tokens) and i + k not in claimed and tokens[i + k].n == w for k, w in enumerate(words)):
                hit = (words, item)
                break
        unit_start = i
        if hit is None and tokens[i].n in UNIT_WORDS and i + 1 < len(tokens) and not is_number_token(tokens[i + 1]):
            if tokens[i].n == "bao" and tokens[i + 1].n in {"nhieu", "lau", "xa"}:
                i += 1
                continue
            # đơn vị + món không có trong bảng giá: 'gói thuốc', 'két bia' (thử khớp phần sau đơn vị)
            for words, item in index:
                if all(i + 1 + k < len(tokens) and tokens[i + 1 + k].n == w for k, w in enumerate(words)):
                    hit = ([tokens[i].n, *words], item)
                    unit_start = i + 1  # đơn vị nằm ở unit_start - 1
                    break
            if hit is None:
                j = i + 1
                while j < len(tokens) and j - i <= 2 and tokens[j].n not in CONNECTORS and not is_number_token(tokens[j]) \
                        and tokens[j].n not in VERB_WORDS:
                    j += 1
                if j > i + 1:
                    name = " ".join(t.raw for t in tokens[i:j]).lower()
                    hit = ([t.n for t in tokens[i:j]], {"name": name, "price": None, "unknown": True})
                    unit_start = i + 1
        if hit is None:
            i += 1
            continue
        words, item = hit
        end = i + len(words)
        # số lượng: số ngay trước món, hoặc trước đơn vị đứng trước món
        qty, qspan = 1, None
        before = unit_start
        if before - 1 >= 0 and tokens[before - 1].n in UNIT_WORDS and tokens[before - 1].n != "chuc" and before - 1 not in claimed:
            before -= 1
        if before - 1 >= 0 and tokens[before - 1].n == "chuc" and before - 1 not in claimed:
            # 'chục trứng' / 'hai chục trứng'
            if before - 2 >= 0 and tokens[before - 2].n in DIGITS:
                qty, qspan = DIGITS[tokens[before - 2].n] * 10, (before - 2, before)
            else:
                qty, qspan = 10, (before - 1, before)
        elif before in span_by_end:
            s, e = span_by_end[before]
            q = parse_quantity_words([t.n for t in tokens[s:e]])
            if q is not None and q < 1000 and not any(tokens[k].n in MONEY_MARKERS for k in range(s, e)):
                qty, qspan = q, (s, e)
        if qspan:
            used_spans.add(qspan)
            claimed.update(range(*qspan))
        claimed.update(range(i, end))
        items.append({"name": item["name"], "qty": qty, "unit_price": item.get("price"),
                      "known": not item.get("unknown", False)})
        i = end
    return items, used_spans


def parse_utterance(text: str, price_book: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    tokens = tokenize(text)
    action, conf = detect_action(text)
    debtor_span, debtor_raw = extract_debtor(tokens)
    skip: Set[int] = set(range(*debtor_span)) if debtor_span else set()
    spans = _number_spans(tokens, skip)
    items, qty_spans = extract_items(tokens, skip, price_book, spans)
    if action is None and items:
        action, conf = "ghi_no", 0.6

    amount, spoken = None, ""
    candidates = []
    for s, e in spans:
        if (s, e) in qty_spans:
            continue
        words = [t.n for t in tokens[s:e]]
        mp = parse_amount_words(words)
        if mp is None:
            continue
        # cụm số ngay trước đơn vị/món hàng là số lượng, không phải tiền
        if e < len(tokens) and (tokens[e].n in UNIT_WORDS) and not mp.explicit_unit:
            continue
        candidates.append((mp.explicit_unit, s, mp.value, " ".join(t.raw for t in tokens[s:e])))
    if candidates:
        explicit = [c for c in candidates if c[0]]
        chosen = (explicit or candidates)[-1]
        amount, spoken = chosen[2], chosen[3]

    missing: List[str] = []
    if action is None:
        missing.append("action")
    if not debtor_raw:
        missing.append("debtor_mention")
    full_balance = action == "tru_no" and re.search(r"\b(het|du|sach)\b", norm(text)) is not None and amount is None
    if action in ("ghi_no", "tru_no") and amount is None and not full_balance:
        missing.append("amount_vnd")

    confidence = conf
    if missing:
        confidence = min(confidence, 0.5)
    return {
        "action": action or "hoi",
        "debtor_mention": debtor_raw.lower() if debtor_raw else "",
        "items": [{"name": it["name"], "qty": it["qty"]} for it in items],
        "amount_vnd": amount,
        "amount_spoken": spoken,
        "missing": missing,
        "confidence": round(confidence, 2),
        "full_balance": bool(full_balance),
    }
