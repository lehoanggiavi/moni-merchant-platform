"""Isolated Staff POS service connecting directly into Merchant CFO Wallet & Safety Shield."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.idempotency import lookup_idempotent_response, save_idempotent_response
from backend.models.entities import LedgerEntry, Merchant, RiskEvent, User
from backend.schemas.staff import StaffRefundCreateRequest, StaffSaleCreateRequest
from backend.services.audit_service import write_audit_log
from backend.services.cfo_service import get_industry_profile
from backend.services.safety_service import evaluate_and_record_refund


def _get_staff_merchant(db: Session, user: User) -> Merchant:
    if not user.merchant_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tài khoản chưa gắn cửa hàng.")
    merchant = db.query(Merchant).filter(Merchant.id == user.merchant_id).first()
    if merchant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy cửa hàng.")
    prof = get_industry_profile(merchant.industry)
    if not prof["features"].get("staff_pos_enabled", False) and user.role == "staff":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cửa hàng này không bật chế độ Nhân viên POS.",
        )
    return merchant


def get_staff_shift(db: Session, user: User) -> Dict[str, Any]:
    merchant = _get_staff_merchant(db, user)
    today_iso = get_settings().today.isoformat()

    # Strictly scoped: ONLY today's shift orders & refunds (NO wallet balance, NO TTT, NO Vay Nhanh, NO Tax!)
    orders = (
        db.query(LedgerEntry)
        .filter(
            LedgerEntry.merchant_id == merchant.id,
            LedgerEntry.entry_date == today_iso,
            LedgerEntry.direction == "in",
            LedgerEntry.flow_type == "sales_rev",
        )
        .order_by(LedgerEntry.id.desc())
        .limit(20)
        .all()
    )
    refunds = (
        db.query(LedgerEntry)
        .filter(
            LedgerEntry.merchant_id == merchant.id,
            LedgerEntry.entry_date == today_iso,
            LedgerEntry.is_refund.is_(True),
        )
        .order_by(LedgerEntry.id.desc())
        .limit(12)
        .all()
    )
    blocked_notices = (
        db.query(RiskEvent)
        .filter(
            RiskEvent.merchant_id == merchant.id,
            RiskEvent.scenario == "refund_audit",
            RiskEvent.decision == "HOLD",
        )
        .order_by(RiskEvent.id.desc())
        .limit(5)
        .all()
    )

    refunded_by_order: Dict[int, float] = {}
    all_order_ids = [o.id for o in orders]
    if all_order_ids:
        all_order_refunds = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.merchant_id == merchant.id,
                LedgerEntry.is_refund.is_(True),
                LedgerEntry.original_entry_id.in_(all_order_ids),
            )
            .all()
        )
        for r in all_order_refunds:
            if r.original_entry_id is not None:
                refunded_by_order[r.original_entry_id] = refunded_by_order.get(r.original_entry_id, 0.0) + float(r.amount)

    qr_total = sum(float(o.amount) for o in orders if o.channel == "momo_qr")
    cash_total = sum(float(o.amount) for o in orders if o.channel == "cash")
    refund_total = sum(float(r.amount) for r in refunds)

    return {
        "merchant": {
            "id": merchant.id,
            "name": merchant.name,
            "industry": merchant.industry,
            "refund_lock": bool(merchant.refund_lock),
        },
        "shift_date": today_iso,
        "summary": {
            "orders_count": len(orders),
            "qr_total": qr_total,
            "cash_total": cash_total,
            "refund_total": refund_total,
        },
        "orders": [
            {
                "id": o.id,
                "entry_time": o.entry_time,
                "amount": float(o.amount),
                "refunded_amount": refunded_by_order.get(o.id, 0.0),
                "remaining_refundable": max(0.0, float(o.amount) - refunded_by_order.get(o.id, 0.0)),
                "channel": o.channel,
                "counterparty": o.counterparty,
                "account_number": o.account_number,
                "note": o.note,
                "shift_name": o.shift_name,
                "already_refunded": (float(o.amount) - refunded_by_order.get(o.id, 0.0)) <= 1.0,
            }
            for o in orders
        ],
        "refunds": [
            {
                "id": r.id,
                "entry_time": r.entry_time,
                "amount": float(r.amount),
                "channel": r.channel,
                "account_number": r.account_number,
                "original_entry_id": r.original_entry_id,
                "refund_reason": r.refund_reason,
                "needs_confirm": bool(r.needs_confirm),
            }
            for r in refunds
        ],
        "blocked_notices": [
            {"id": b.id, "title": b.title, "summary": b.summary}
            for b in blocked_notices
        ],
    }


def record_staff_sale(db: Session, user: User, payload: StaffSaleCreateRequest) -> Dict[str, Any]:
    merchant = _get_staff_merchant(db, user)
    today_iso = get_settings().today.isoformat()
    amt = float(payload.amount)
    now_hhmm = datetime.now().strftime("%H:%M")

    acct = payload.account_number.strip()
    if payload.channel == "momo_qr" and not acct:
        acct = "MOMO-0907778899"

    if payload.channel == "momo_qr":
        merchant.wallet_balance = float(merchant.wallet_balance) + amt

    entry = LedgerEntry(
        merchant_id=merchant.id,
        entry_date=today_iso,
        entry_time=now_hhmm,
        direction="in",
        amount=amt,
        channel=payload.channel,
        counterparty=payload.counterparty.strip() or "Khách tại quầy",
        account_number=acct,
        account_holder="KHACH QUAY POS" if payload.channel == "momo_qr" else "",
        note=payload.note.strip() or "Đơn thu ngân POS",
        flow_type="sales_rev",
        category="pos_sale",
        shift_name=payload.shift_name,
        device_id=payload.device_id,
        created_by_user_id=user.id,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)

    ch_label = "Loa Thần Tài VietQR" if payload.channel == "momo_qr" else "Tiền mặt tại quầy"
    msg = f"Ting ting! Đã thu {amt:,.0f}đ ({ch_label}) — Sổ Chủ quán đã cập nhật tức thì."
    write_audit_log(db, user.email, user.role, "STAFF_POS_SALE", "/api/v1/staff/sales", 201, merchant.id, msg)
    return {"ok": True, "order_id": entry.id, "message": msg, "shift": get_staff_shift(db, user)}


def submit_staff_refund(
    db: Session,
    user: User,
    payload: StaffRefundCreateRequest,
    idempotency_key: str = "",
) -> Dict[str, Any]:
    merchant = _get_staff_merchant(db, user)
    idem_key = idempotency_key.strip() if isinstance(idempotency_key, str) else ""
    scope = f"staff_refund:{merchant.id}"
    if idem_key:
        cached = lookup_idempotent_response(db, idem_key, scope)
        if cached is not None and isinstance(cached.get("body"), dict) and "ok" in cached["body"]:
            return cached["body"]

    res = evaluate_and_record_refund(
        db=db,
        merchant=merchant,
        user=user,
        amount=float(payload.amount),
        refund_channel=payload.refund_channel,
        dest_account_number=payload.dest_account_number,
        dest_account_holder=payload.dest_account_holder,
        original_entry_id=payload.original_entry_id,
        refund_reason=payload.refund_reason,
        shift_name=payload.shift_name,
        device_id=payload.device_id,
        entry_time=payload.entry_time,
        idempotency_key=idem_key,
        idempotency_scope=scope,
    )
    if "_idempotent_replay" in res:
        return res["_idempotent_replay"]

    full_resp = {**res, "shift": get_staff_shift(db, user)}
    if idem_key:
        save_idempotent_response(db, idem_key, scope, 200, full_resp)
    return full_resp
