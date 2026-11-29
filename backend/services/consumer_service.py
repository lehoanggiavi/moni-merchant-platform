"""Consumer User service connecting personal MoMo Wallet live to Merchant CFO & Escrow."""
from __future__ import annotations

from datetime import timedelta
from typing import Any, Dict

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.models.entities import CustomerDebt, CustomerDeposit, LedgerEntry, Merchant, User
from backend.schemas.consumer import QrPayRequest, ServiceDepositRequest
from backend.services.audit_service import write_audit_log
from backend.services.cfo_service import get_industry_profile, sync_escrow_from_deposits


def get_consumer_home(db: Session, user: User) -> Dict[str, Any]:
    merchants = db.query(Merchant).order_by(Merchant.id.asc()).all()
    merchant_map = {m.id: m for m in merchants}
    shops = []
    for m in merchants:
        prof = get_industry_profile(m.industry)
        shops.append({
            "id": m.id,
            "name": m.name,
            "owner_name": m.owner_name,
            "industry": m.industry,
            "industry_label": prof["short_label"],
            "city": m.city,
            "features": prof["features"],
        })

    debts = (
        db.query(CustomerDebt)
        .filter(CustomerDebt.status == "unpaid")
        .order_by(CustomerDebt.due_date.asc(), CustomerDebt.id.desc())
        .all()
    )
    unpaid_debts = []
    first_token = (user.full_name or "").split("(")[0].strip().lower()
    for d in debts:
        m = merchant_map.get(d.merchant_id)
        is_mine = bool(first_token and first_token in (d.customer_name or "").lower())
        unpaid_debts.append({
            "id": d.id,
            "merchant_id": d.merchant_id,
            "merchant_name": m.name if m else d.merchant_id,
            "customer_name": d.customer_name,
            "is_mine": is_mine,
            "amount": float(d.amount),
            "due_date": d.due_date,
            "note": d.note,
            "payment_link_code": d.payment_link_code,
        })

    recent_rows = (
        db.query(LedgerEntry)
        .filter(LedgerEntry.created_by_user_id == user.id)
        .order_by(LedgerEntry.id.desc())
        .limit(8)
        .all()
    )
    recent_payments = [
        {
            "id": r.id,
            "merchant_id": r.merchant_id,
            "merchant_name": merchant_map[r.merchant_id].name if r.merchant_id in merchant_map else r.merchant_id,
            "entry_date": r.entry_date,
            "amount": float(r.amount),
            "category": r.category,
            "note": r.note,
        }
        for r in recent_rows
    ]

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "personal_balance": float(user.personal_balance),
        },
        "shops": shops,
        "unpaid_debts": unpaid_debts,
        "recent_payments": recent_payments,
    }


def consumer_qr_pay(db: Session, user: User, payload: QrPayRequest) -> Dict[str, Any]:
    amt = float(payload.amount)
    if float(user.personal_balance) < amt:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ví MoMo cá nhân chỉ còn {float(user.personal_balance):,.0f}đ.",
        )
    merchant = db.query(Merchant).filter(Merchant.id == payload.merchant_id).first()
    if merchant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy cửa hàng.")

    today_iso = get_settings().today.isoformat()
    user.personal_balance = float(user.personal_balance) - amt
    merchant.wallet_balance = float(merchant.wallet_balance) + amt

    db.add(
        LedgerEntry(
            merchant_id=merchant.id,
            entry_date=today_iso,
            entry_time="11:45",
            direction="in",
            amount=amt,
            channel="momo_qr",
            counterparty=user.full_name,
            account_number="MOMO-0913445566",
            account_holder=(user.full_name or "KHACH MOMO").upper(),
            note=payload.note.strip() or "Khách quét QR MoMo",
            flow_type="sales_rev",
            category="consumer_qr",
            created_by_user_id=user.id,
        )
    )
    db.commit()
    db.refresh(user)

    msg = f"Đã thanh toán {amt:,.0f}đ tại {merchant.name} (Ví Chủ quán đã tự động cộng tiền!)."
    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=merchant.id,
        action="CONSUMER_QR_PAY",
        resource="/api/v1/consumer/qr-pay",
        status_code=200,
        detail=msg,
    )
    return {"ok": True, "message": msg, "home": get_consumer_home(db, user)}


def consumer_pay_debt(db: Session, user: User, debt_id: int) -> Dict[str, Any]:
    debt = db.query(CustomerDebt).filter(CustomerDebt.id == debt_id).first()
    if debt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy khoản nợ.")
    if debt.status == "paid":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Khoản nợ này đã được thanh toán.")

    amt = float(debt.amount)
    if float(user.personal_balance) < amt:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ví MoMo cá nhân chỉ còn {float(user.personal_balance):,.0f}đ.",
        )

    merchant = db.query(Merchant).filter(Merchant.id == debt.merchant_id).first()
    if merchant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy cửa hàng.")

    today_iso = get_settings().today.isoformat()
    user.personal_balance = float(user.personal_balance) - amt
    merchant.wallet_balance = float(merchant.wallet_balance) + amt
    debt.status = "paid"
    debt.paid_date = today_iso

    db.add(
        LedgerEntry(
            merchant_id=merchant.id,
            entry_date=today_iso,
            entry_time="15:20",
            direction="in",
            amount=amt,
            channel="momo_qr",
            counterparty=debt.customer_name,
            note=f"Khách tự thanh toán nợ ({debt.payment_link_code}): {debt.note}",
            flow_type="sales_rev",
            category="debt_collection",
            created_by_user_id=user.id,
        )
    )
    db.commit()
    db.refresh(user)

    msg = f"Đã trả nợ {amt:,.0f}đ cho {merchant.name} — Sổ nợ của Chủ tiệm đã tự gạch xanh!"
    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=merchant.id,
        action="CONSUMER_PAY_DEBT",
        resource=f"/api/v1/consumer/pay-debt/{debt_id}",
        status_code=200,
        detail=msg,
    )
    return {"ok": True, "message": msg, "home": get_consumer_home(db, user)}


def consumer_send_deposit(db: Session, user: User, payload: ServiceDepositRequest) -> Dict[str, Any]:
    amt = float(payload.amount)
    if float(user.personal_balance) < amt:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ví MoMo cá nhân chỉ còn {float(user.personal_balance):,.0f}đ.",
        )
    merchant = db.query(Merchant).filter(Merchant.id == payload.merchant_id).first()
    if merchant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy cơ sở dịch vụ.")

    cur_date = get_settings().today
    today_iso = cur_date.isoformat()
    user.personal_balance = float(user.personal_balance) - amt
    merchant.wallet_balance = float(merchant.wallet_balance) + amt

    db.add(
        CustomerDeposit(
            merchant_id=merchant.id,
            customer_name=user.full_name,
            service_name=payload.service_note.strip() or "Đặt cọc dịch vụ qua MoMo",
            amount=amt,
            appt_date=(cur_date + timedelta(days=3)).isoformat(),
            status="holding",
        )
    )
    db.flush()
    sync_escrow_from_deposits(db, merchant)

    db.add(
        LedgerEntry(
            merchant_id=merchant.id,
            entry_date=today_iso,
            entry_time="10:15",
            direction="in",
            amount=amt,
            channel="momo_qr",
            counterparty=user.full_name,
            note=f"Đặt cọc dịch vụ: {payload.service_note.strip()}",
            flow_type="customer_deposit",
            category="escrow_deposit",
            created_by_user_id=user.id,
        )
    )
    db.commit()
    db.refresh(user)

    msg = f"Đã đặt cọc {amt:,.0f}đ cho {merchant.name} (phiếu cọc đã khoanh khóa bên Chủ tiệm!)."
    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=merchant.id,
        action="CONSUMER_DEPOSIT",
        resource="/api/v1/consumer/deposit",
        status_code=200,
        detail=msg,
    )
    return {"ok": True, "message": msg, "home": get_consumer_home(db, user)}
