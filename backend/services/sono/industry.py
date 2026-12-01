"""Sổ Nợ hai phía theo nhóm ngành (config/sono_industries.json, khóa trùng Merchant.industry).

Luật sổ nợ (hai bên xác nhận, chỉ tiền thật gạch nợ, nhật ký chống sửa lén) giống nhau ở mọi ngành.
Ngành chỉ đổi: câu chữ, câu mẫu, bảng giá khởi tạo, hạn trả mặc định và cách so giá.
"""
from __future__ import annotations

import calendar
import json
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "sono_industries.json"
DEFAULT_INDUSTRY = "ban_le"
PUBLIC_KEYS = ("title", "debtor_noun", "intro", "link_hint", "samples", "default_due", "price_mode")


@lru_cache(maxsize=1)
def _all() -> Dict[str, Dict[str, Any]]:
    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def profile(industry: Optional[str]) -> Dict[str, Any]:
    """Cấu hình của ngành; ngành lạ thì dùng tạp hóa."""
    profiles = _all()
    code = industry if industry in profiles else DEFAULT_INDUSTRY
    return {"code": code, "price_mode": "exact", **profiles[code]}


def public(industry: Optional[str]) -> Dict[str, Any]:
    p = profile(industry)
    return {"code": p["code"], **{k: p.get(k) for k in PUBLIC_KEYS}}


def default_due_date(industry: Optional[str], today: date) -> Optional[date]:
    """Hạn trả gợi ý khi chủ quán không nói hạn: F&B cuối tháng, dịch vụ 7 ngày, CTV 15 ngày, tạp hóa không đặt."""
    rule = profile(industry).get("default_due")
    if rule == "end_of_month":
        return today.replace(day=calendar.monthrange(today.year, today.month)[1])
    if isinstance(rule, int) and rule > 0:
        return today + timedelta(days=rule)
    return None
