"""Chi cố định hằng tháng: khai một lần, tự sinh khoản phải trả cho các kỳ rơi vào 14 ngày tới."""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Any, Dict, List

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.models.entities import Merchant, SupplierInvoice
from backend.models.recurring import RecurringExpense
from backend.services.cfo_service import get_industry_profile

HORIZON_DAYS = 14  # trùng với cửa sổ dự báo dòng tiền


def _code(rec_id: int, d: date) -> str:
    return f"CD-{rec_id}-{d.year}{d.month:02d}"


def _occurrence(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def materialize(db: Session, merchant: Merchant) -> int:
    """Tạo khoản phải trả cho mỗi kỳ chi cố định rơi vào [hôm nay, hôm nay + 14 ngày]. Idempotent theo mã kỳ."""
    today = get_settings().today
    end = today + timedelta(days=HORIZON_DAYS)
    recs = db.query(RecurringExpense).filter(RecurringExpense.merchant_id == merchant.id,
                                             RecurringExpense.active.is_(True)).all()
    created = 0
    for rec in recs:
        y, m = today.year, today.month
        for _ in range(2):  # tháng này và tháng sau là đủ phủ 14 ngày
            d = _occurrence(y, m, rec.day_of_month)
            if today <= d <= end:
                code = _code(rec.id, d)
                exists = db.query(SupplierInvoice).filter(SupplierInvoice.merchant_id == merchant.id,
                                                          SupplierInvoice.invoice_code == code).first()
                if exists is None:
                    db.add(SupplierInvoice(merchant_id=merchant.id, supplier_name=rec.name, invoice_code=code,
                                           amount=float(rec.amount), due_date=d.isoformat(),
                                           expense_group=rec.expense_group, billing_period=f"{d.year}-{d.month:02d}",
                                           note="Chi cố định hằng tháng (tự tạo từ khoản đã khai)", status="pending"))
                    created += 1
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    if created:
        db.commit()
    return created


def _out(rec: RecurringExpense) -> Dict[str, Any]:
    today = get_settings().today
    nxt = _occurrence(today.year, today.month, rec.day_of_month)
    if nxt < today:
        y, m = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
        nxt = _occurrence(y, m, rec.day_of_month)
    return {"id": rec.id, "name": rec.name, "expense_group": rec.expense_group, "amount": float(rec.amount),
            "day_of_month": rec.day_of_month, "next_due": nxt.isoformat()}


def list_recurring(db: Session, merchant: Merchant) -> Dict[str, Any]:
    recs = (db.query(RecurringExpense)
            .filter(RecurringExpense.merchant_id == merchant.id, RecurringExpense.active.is_(True))
            .order_by(RecurringExpense.day_of_month, RecurringExpense.id).all())
    items = [_out(r) for r in recs]
    return {"items": items, "monthly_total": round(sum(i["amount"] for i in items))}


def create_recurring(db: Session, merchant: Merchant, name: str, expense_group: str, amount: float,
                     day_of_month: int) -> Dict[str, Any]:
    groups = {g["code"] for g in get_industry_profile(merchant.industry).get("payable_groups", [])}
    if expense_group not in groups:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Nhóm chi không thuộc ngành của quán.")
    if not 1 <= day_of_month <= 31:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ngày trong tháng từ 1 đến 31.")
    rec = RecurringExpense(merchant_id=merchant.id, name=name.strip(), expense_group=expense_group, amount=float(amount),
                           day_of_month=day_of_month, created_at=get_settings().today.isoformat())
    db.add(rec)
    db.commit()
    db.refresh(rec)
    materialize(db, merchant)
    return list_recurring(db, merchant)


def delete_recurring(db: Session, merchant: Merchant, rec_id: int) -> Dict[str, Any]:
    """Ngừng khoản chi cố định: không tạo kỳ mới; khoản phải trả đã tạo vẫn giữ (có thể đã thanh toán)."""
    rec = db.query(RecurringExpense).filter(RecurringExpense.id == rec_id, RecurringExpense.merchant_id == merchant.id).first()
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy khoản chi cố định.")
    rec.active = False
    db.commit()
    return list_recurring(db, merchant)
