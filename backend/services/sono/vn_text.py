"""Chuẩn hóa tiếng Việt và đọc số tiền nói (tám lăm nghìn, một củ hai, hai xị, 85k...)."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import List, Optional, Sequence


def strip_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in nfkd if unicodedata.category(ch) != "Mn")


def norm(text: str) -> str:
    """Chữ thường, bỏ dấu, gộp khoảng trắng."""
    return re.sub(r"\s+", " ", strip_accents(text.lower())).strip()


@dataclass
class Token:
    raw: str       # nguyên văn (giữ dấu)
    n: str         # đã bỏ dấu, chữ thường
    start: int
    end: int


_TOKEN_RE = re.compile(
    r"\d+(?:[.,]\d{3})+(?:k|d|đ)?|\d+(?:tr|k)\d{1,2}|\d+(?:[.,]\d+)?(?:k|tr|d|đ)?|[^\W\d_]+",
    re.UNICODE | re.IGNORECASE,
)


def tokenize(text: str) -> List[Token]:
    return [Token(m.group(0), norm(m.group(0)), m.start(), m.end()) for m in _TOKEN_RE.finditer(text)]


DIGITS = {"khong": 0, "mot": 1, "hai": 2, "ba": 3, "bon": 4, "tu": 4, "nam": 5, "lam": 5, "nham": 5,
          "sau": 6, "bay": 7, "tam": 8, "chin": 9}
TENS_WORDS = {"muoi", "chuc"}
LINK_WORDS = {"linh", "le"}
SCALES = {"nghin": 1_000, "ngan": 1_000, "trieu": 1_000_000, "cu": 1_000_000, "ty": 1_000_000_000}
NUMBER_WORDS = set(DIGITS) | TENS_WORDS | LINK_WORDS | set(SCALES) | {"tram", "ruoi", "xi", "k", "dong"}
MONEY_MARKERS = set(SCALES) | {"xi", "k", "dong"}

_LITERAL_RE = re.compile(r"^(\d+)(tr|k)(\d{1,2})$|^(\d+(?:[.,]\d+)*)(k|tr|d)?$")


def is_number_token(tok: Token) -> bool:
    return tok.n in NUMBER_WORDS or bool(_LITERAL_RE.match(tok.n))


def literal_value(tok: Token) -> Optional[tuple]:
    """'85k' -> (85000, True); '1tr2' -> (1200000, True); '24.000' -> (24000, True). Trả (giá trị, có_đơn_vị)."""
    m = _LITERAL_RE.match(tok.n)
    if not m:
        return None
    if m.group(1) is not None:
        whole, unit, frac = int(m.group(1)), m.group(2), m.group(3)
        scale = 1_000_000 if unit == "tr" else 1_000
        return int(round((whole + int(frac) / (10 ** len(frac))) * scale)), True
    body, suffix = m.group(4), m.group(5)
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", body):
        value = float(body.replace(".", "").replace(",", ""))
        has_unit = True
    else:
        value = float(body.replace(",", "."))
        has_unit = False
    if suffix == "k":
        return int(round(value * 1_000)), True
    if suffix == "tr":
        return int(round(value * 1_000_000)), True
    if suffix == "d":
        return int(round(value)), True
    return int(round(value)), has_unit or value >= 1000


def _parse_group(words: Sequence[str]) -> Optional[tuple]:
    """Đọc cụm < 1000 (không chứa nghìn/triệu). Trả (giá trị, độ_chi_tiết_cuối) hoặc None.

    độ_chi_tiết_cuối: 'tram' nếu dừng ở hàng trăm (để hiểu 'trăm hai' = 120, 'trăm rưỡi' = 150).
    """
    if not words:
        return None
    if len(words) == 1 and words[0].isdigit() and int(words[0]) < 1000:
        return int(words[0]), "done"  # '6 triệu', '250 nghìn'
    hundreds = tens = ones = None
    i, w = 0, list(words)
    # hàng trăm
    if len(w) >= 2 and w[0] in DIGITS and w[1] == "tram":
        hundreds, i = DIGITS[w[0]], 2
    elif w[0] == "tram":
        hundreds, i = 1, 1
    rest = w[i:]
    if hundreds is not None and not rest:
        return hundreds * 100, "tram"
    if hundreds is not None and rest == ["ruoi"]:
        return hundreds * 100 + 50, "done"
    if hundreds is not None and rest and rest[0] in LINK_WORDS:
        if len(rest) == 2 and rest[1] in DIGITS:
            return hundreds * 100 + DIGITS[rest[1]], "done"
        return None
    if hundreds is not None and len(rest) == 1 and rest[0] in DIGITS:
        # 'một trăm hai' = 120 (cách nói tắt)
        return hundreds * 100 + DIGITS[rest[0]] * 10, "done"
    # hàng chục và đơn vị
    if not rest:
        return None
    if rest[0] in TENS_WORDS:
        tens, rest = 1, rest[1:]
    elif len(rest) >= 2 and rest[0] in DIGITS and rest[1] in TENS_WORDS:
        tens, rest = DIGITS[rest[0]], rest[2:]
    elif len(rest) == 2 and rest[0] in DIGITS and rest[1] in DIGITS:
        # 'tám lăm' = 85, 'năm tư' = 54, 'hai hai' = 22
        tens, ones, rest = DIGITS[rest[0]], DIGITS[rest[1]], []
    elif len(rest) == 1 and rest[0] in DIGITS:
        ones, rest = DIGITS[rest[0]], []
    else:
        return None
    if rest:
        if len(rest) == 1 and rest[0] in DIGITS:
            ones = DIGITS[rest[0]]
        elif len(rest) == 1 and rest[0] == "ruoi" and tens is not None and ones is None:
            ones = 5  # 'hai chục rưỡi' = 25
        else:
            return None
    value = (hundreds or 0) * 100 + (tens or 0) * 10 + (ones or 0)
    return value, "done"


@dataclass
class MoneyParse:
    value: int
    explicit_unit: bool


def parse_amount_words(words: Sequence[str]) -> Optional[MoneyParse]:
    """Đọc một cụm số đã bỏ dấu thành số tiền VND. Ngữ cảnh tạp hóa: không có đơn vị thì hiểu là nghìn."""
    w = [x for x in words if x != "dong"]
    explicit = len(w) != len(words)
    if not w:
        return None
    # literal: '85k', '24.000', '36', '1tr2' không hỗ trợ
    if len(w) == 1 and _LITERAL_RE.match(w[0]):
        lit = literal_value(Token(w[0], w[0], 0, 0))
        if lit is None:
            return None
        val, has_unit = lit
        if val <= 0:
            return None
        return MoneyParse(val if has_unit else val * 1000, has_unit or explicit)
    if len(w) == 2 and _LITERAL_RE.match(w[0]) and w[1] in SCALES:
        lit = literal_value(Token(w[0], w[0], 0, 0))
        return MoneyParse(lit[0] * SCALES[w[1]], True) if lit else None
    if w[-1] == "k":
        w, explicit = w[:-1], True
        w = w + ["nghin"]

    total = 0
    i = 0
    group: List[str] = []
    last_scale: Optional[int] = None
    while i < len(w):
        word = w[i]
        if word in SCALES or word == "xi":
            scale = 100_000 if word == "xi" else SCALES[word]
            g = _parse_group(group) if group else (1, "done")
            if g is None:
                return None
            total += g[0] * scale
            last_scale, group, explicit = scale, [], True
            i += 1
            # đuôi sau đơn vị: 'triệu rưỡi', 'củ hai', 'nghìn hai'
            tail = w[i:]
            if tail == ["ruoi"]:
                return MoneyParse(total + scale // 2, True)
            if len(tail) == 1 and tail[0] in DIGITS and scale >= 1000:
                return MoneyParse(total + DIGITS[tail[0]] * scale // 10, True)
            if len(tail) == 1 and tail[0].isdigit() and len(tail[0]) == 1 and scale >= 1000:
                return MoneyParse(total + int(tail[0]) * scale // 10, True)  # '6 triệu 4
            continue
        group.append(word)
        i += 1
    if group:
        g = _parse_group(group)
        if g is None:
            return None
        if last_scale is None:
            # Không có đơn vị: tiền ở tạp hóa luôn >= 1.000đ nên hiểu là nghìn (tránh 'không' -> 0đ).
            if g[0] <= 0:
                return None
            return MoneyParse(g[0] * 1000, explicit)
        total += g[0] * (last_scale // 1000 if last_scale >= 1_000_000 else 1)
    return MoneyParse(total, explicit) if total > 0 else None


def parse_quantity_words(words: Sequence[str]) -> Optional[int]:
    if len(words) == 1 and words[0].isdigit():
        return int(words[0])
    if list(words) == ["chuc"]:
        return 10
    g = _parse_group(list(words))
    return g[0] if g else None


def spoken_vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", ".") + "đ"
