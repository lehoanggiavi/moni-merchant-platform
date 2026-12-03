"""Đồng bộ doanh thu từ máy POS (KiotViet, Sapo...) bằng file CSV xuất ra: không phải nhập tay ở quầy.

- Nhận diện cột theo tên thường gặp (không phân biệt hoa thường/dấu): mã đơn, thời gian, tổng tiền, phương thức.
- Mỗi đơn thành một bút doanh thu bán hàng (pos_sale) theo đúng kênh thanh toán; đơn trùng mã thì bỏ qua.
- Ví chỉ cộng với đơn QR/ví điện tử (giống đơn thu ở quầy); tiền mặt, thẻ, chuyển khoản ngân hàng không vào ví.
Kết nối API trực tiếp với KiotViet/Sapo chưa làm: đây là nhập file."""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.models.entities import LedgerEntry, User
from backend.services.audit_service import write_audit_log

MAX_BYTES = 1_000_000
MAX_ROWS = 3000
COLS = {
    "code": ("ma hoa don", "ma don", "ma don hang", "ma hd", "so hoa don", "invoice", "order id", "code"),
    "time": ("thoi gian", "ngay ban", "ngay", "thoi gian tao", "created", "date", "time"),
    "amount": ("khach can tra", "khach da tra", "tong tien", "thanh tien", "tong cong", "total", "amount"),
    "method": ("phuong thuc thanh toan", "phuong thuc", "hinh thuc thanh toan", "thanh toan", "payment", "method"),
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").strip().lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d")


def _channel(method: str) -> str:
    m = _norm(method)
    if any(k in m for k in ("tien mat", "cash")):
        return "cash"
    if any(k in m for k in ("momo", "vi ", "vi dien tu", "qr", "zalopay", "vnpay")) or m == "vi":
        return "momo_qr"
    if any(k in m for k in ("the", "card", "pos the", "visa", "master")):
        return "card"
    if any(k in m for k in ("chuyen khoan", "ngan hang", "bank", "ck")):
        return "bank_transfer"
    return "cash"


def _amount(raw: str) -> Optional[float]:
    digits = re.sub(r"[^\d]", "", raw or "")
    return float(digits) if digits else None


def _when(raw: str, today: date) -> Tuple[str, str]:
    raw = (raw or "").strip()
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw, fmt)
            return dt.date().isoformat(), dt.strftime("%H:%M")
        except ValueError:
            continue
    return today.isoformat(), "12:00"


def _map_headers(headers: List[str]) -> Dict[str, int]:
    found: Dict[str, int] = {}
    normed = [_norm(h) for h in headers]
    for key, names in COLS.items():
        for i, h in enumerate(normed):
            if h in names or any(h.startswith(n) for n in names):
                found.setdefault(key, i)
                break
    return found


def import_pos_csv(db: Session, user: User, merchant_id: str, content: str, source: str = "POS") -> Dict[str, Any]:
    from backend.models.entities import Merchant

    if not content or len(content.encode("utf-8")) > MAX_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File tối đa 1 MB.")
    merchant = db.query(Merchant).filter(Merchant.id == merchant_id).first()
    if merchant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy cửa hàng.")
    text = content.lstrip("﻿")
    try:
        dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    if len(rows) < 2:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "File không có đơn nào.")
    cols = _map_headers(rows[0])
    if "amount" not in cols:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "Không thấy cột tổng tiền (ví dụ 'Khách cần trả', 'Tổng tiền'). Kiểm tra file xuất từ POS.")
    today = get_settings().today
    src = re.sub(r"[^\w .-]", "", source)[:30] or "POS"
    imported, skipped, errors = 0, 0, []
    totals: Dict[str, float] = {}
    for n, row in enumerate(rows[1:MAX_ROWS + 1], start=2):
        if not any(c.strip() for c in row):
            continue
        get = lambda k: row[cols[k]].strip() if k in cols and cols[k] < len(row) else ""  # noqa: E731
        amt = _amount(get("amount"))
        if not amt:
            errors.append(f"Dòng {n}: thiếu số tiền")
            continue
        code = get("code") or f"dong-{n}"
        note = f"{src} · {code}"
        if db.query(LedgerEntry.id).filter(LedgerEntry.merchant_id == merchant.id, LedgerEntry.note == note).first():
            skipped += 1
            continue
        ch = _channel(get("method"))
        d, hhmm = _when(get("time"), today)
        if ch == "momo_qr":
            merchant.wallet_balance = float(merchant.wallet_balance) + amt
        db.add(LedgerEntry(merchant_id=merchant.id, entry_date=d, entry_time=hhmm, direction="in", amount=amt,
                           channel=ch, counterparty="Khách tại quầy", note=note, flow_type="sales_rev",
                           category="pos_sale", device_id="POS_IMPORT", created_by_user_id=user.id))
        imported += 1
        totals[ch] = totals.get(ch, 0.0) + amt
    db.commit()
    write_audit_log(db, user.email, user.role, "POS_CSV_IMPORT", "/api/v1/staff/pos-import", 200, merchant.id,
                    f"Đồng bộ {imported} đơn từ {src}, bỏ qua {skipped} đơn trùng")
    return {"ok": True, "imported": imported, "skipped_duplicates": skipped, "errors": errors[:10],
            "totals": {k: round(v) for k, v in totals.items()}, "total": round(sum(totals.values()))}


def sample_csv() -> str:
    """File mẫu kiểu KiotViet (để demo): 12 đơn hôm nay, đủ các phương thức thanh toán."""
    today = get_settings().today
    rows = [("Mã hóa đơn", "Thời gian", "Khách cần trả", "Phương thức thanh toán")]
    plan = [(65000, "Tiền mặt"), (185000, "Ví MoMo"), (45000, "Tiền mặt"), (120000, "Chuyển khoản"),
            (78000, "Ví MoMo"), (250000, "Thẻ"), (35000, "Tiền mặt"), (95000, "Ví MoMo"),
            (150000, "Chuyển khoản"), (60000, "Tiền mặt"), (210000, "Ví MoMo"), (88000, "Tiền mặt")]
    for i, (amt, method) in enumerate(plan, start=1):
        t = datetime.combine(today, datetime.min.time()) + timedelta(hours=7, minutes=37 * i)
        rows.append((f"HD{today.strftime('%y%m%d')}{i:03d}", t.strftime("%d/%m/%Y %H:%M"), f"{amt:,}".replace(",", "."), method))
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()
