"""Unified Industry-Adaptive CFO Core Service with Hard Escrow Lock & Itemized Domain Flows."""
from __future__ import annotations

import json
import secrets
from datetime import date, timedelta
from typing import Any, Dict, List

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.idempotency import lookup_idempotent_response, save_idempotent_response
from backend.models.entities import (
    CodBatch,
    CustomerDebt,
    CustomerDeposit,
    LedgerEntry,
    Merchant,
    SupplierInvoice,
    TttTransfer,
    User,
)
from backend.schemas.cfo import (
    CodBatchCreateRequest,
    CustomerDebtCreateRequest,
    DepositCreateRequest,
    PayableCreateRequest,
    ReserveAdjustRequest,
    SweepRequest,
)
from backend.services.audit_service import write_audit_log

FIXED_COST_GROUPS = {"mat_bang", "luong", "luong_tho", "kho_bai"}


def load_industry_profiles() -> Dict[str, Any]:
    path = get_settings().industry_profiles_path
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_industry_profile(industry_code: str) -> Dict[str, Any]:
    profiles = load_industry_profiles()
    return profiles.get(industry_code, profiles["ban_le"])


def get_owner_merchant(db: Session, user: User) -> Merchant:
    if not user.merchant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tài khoản chưa gắn với hộ kinh doanh nào.",
        )
    merchant = db.query(Merchant).filter(Merchant.id == user.merchant_id).first()
    if merchant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hộ kinh doanh.")
    return merchant


def sync_escrow_from_deposits(db: Session, merchant: Merchant) -> float:
    total_holding = (
        db.query(func.coalesce(func.sum(CustomerDeposit.amount), 0.0))
        .filter(CustomerDeposit.merchant_id == merchant.id, CustomerDeposit.status == "holding")
        .scalar()
    )
    merchant.escrow_deposit_balance = float(total_holding or 0.0)
    return merchant.escrow_deposit_balance


def sync_cod_from_batches(db: Session, merchant: Merchant) -> float:
    total_pending = (
        db.query(func.coalesce(func.sum(CodBatch.net_amount), 0.0))
        .filter(CodBatch.merchant_id == merchant.id, CodBatch.status == "pending")
        .scalar()
    )
    merchant.cod_pending_balance = float(total_pending or 0.0)
    return merchant.cod_pending_balance


def get_cfo_dashboard(db: Session, merchant: Merchant, today: date | None = None) -> Dict[str, Any]:
    cur_date = today or get_settings().today
    profile = get_industry_profile(merchant.industry)
    feats = profile.get("features", {})

    if feats.get("deposit_escrow"):
        sync_escrow_from_deposits(db, merchant)
    if feats.get("cod_pending_bucket"):
        sync_cod_from_batches(db, merchant)

    wallet = float(merchant.wallet_balance)
    ttt = float(merchant.ttt_balance)
    apy = float(merchant.ttt_apy or 0.045)
    escrow_deposit = float(merchant.escrow_deposit_balance or 0.0)
    cod_pending = float(merchant.cod_pending_balance or 0.0)
    avg_daily_rev = float(merchant.avg_daily_revenue or 2_500_000.0)
    monthly_fixed = float(merchant.monthly_fixed_cost or 18_000_000.0)

    invoices = (
        db.query(SupplierInvoice)
        .filter(SupplierInvoice.merchant_id == merchant.id)
        .order_by(SupplierInvoice.status.asc(), SupplierInvoice.due_date.asc(), SupplierInvoice.id.desc())
        .all()
    )

    due_by_date: Dict[str, List[Dict[str, Any]]] = {}
    group_totals: Dict[str, float] = {g["code"]: 0.0 for g in profile["payable_groups"]}
    payables_out: List[Dict[str, Any]] = []
    upcoming_7d = 0.0
    total_pending_payables = 0.0
    has_itemized_fixed = False

    for inv in invoices:
        due_d = date.fromisoformat(inv.due_date)
        days_left = (due_d - cur_date).days
        amt = float(inv.amount)
        item = {
            "id": inv.id,
            "supplier_name": inv.supplier_name,
            "invoice_code": inv.invoice_code,
            "amount": amt,
            "due_date": inv.due_date,
            "days_left": days_left,
            "expense_group": inv.expense_group,
            "account_number": inv.account_number,
            "account_holder": inv.account_holder,
            "bank_name": inv.bank_name,
            "note": inv.note,
            "status": inv.status,
            "paid_date": inv.paid_date,
            "payment_method": inv.payment_method,
        }
        payables_out.append(item)
        if inv.status == "pending":
            total_pending_payables += amt
            if inv.expense_group in FIXED_COST_GROUPS and days_left <= 14:
                has_itemized_fixed = True
            if inv.expense_group in group_totals:
                group_totals[inv.expense_group] += amt
            else:
                group_totals[inv.expense_group] = amt
            if days_left <= 7:
                upcoming_7d += amt
            due_by_date.setdefault(inv.due_date, []).append(item)

    denom_payables = max(1.0, total_pending_payables)
    payables_by_group = [
        {
            "code": g["code"],
            "label": g["label"],
            "icon": g["icon"],
            "pending_amount": group_totals.get(g["code"], 0.0),
            "share_pct": round(group_totals.get(g["code"], 0.0) / denom_payables * 100.0, 1)
            if total_pending_payables > 0
            else 0.0,
        }
        for g in profile["payable_groups"]
    ]

    # Deposits (dich_vu) & COD Batches (online_cod)
    deposit_rows = (
        db.query(CustomerDeposit)
        .filter(CustomerDeposit.merchant_id == merchant.id)
        .order_by(CustomerDeposit.status.asc(), CustomerDeposit.appt_date.asc(), CustomerDeposit.id.desc())
        .all()
    )
    customer_deposits = [
        {
            "id": dp.id,
            "customer_name": dp.customer_name,
            "service_name": dp.service_name,
            "amount": float(dp.amount),
            "appt_date": dp.appt_date,
            "status": dp.status,
            "settled_date": dp.settled_date,
        }
        for dp in deposit_rows
    ]

    cod_rows = (
        db.query(CodBatch)
        .filter(CodBatch.merchant_id == merchant.id)
        .order_by(CodBatch.status.asc(), CodBatch.expected_date.asc(), CodBatch.id.desc())
        .all()
    )
    cod_batches = []
    cod_by_date: Dict[str, List[Dict[str, Any]]] = {}
    for cb in cod_rows:
        entry = {
            "id": cb.id,
            "platform_name": cb.platform_name,
            "order_count": cb.order_count,
            "gross_amount": float(cb.gross_amount),
            "fee_amount": float(cb.fee_amount),
            "net_amount": float(cb.net_amount),
            "expected_date": cb.expected_date,
            "status": cb.status,
            "settled_date": cb.settled_date,
        }
        cod_batches.append(entry)
        if cb.status == "pending":
            cod_by_date.setdefault(cb.expected_date, []).append(entry)

    # Unified Transparent Core Formula (escrow & safety buffer kept strictly separate!)
    safety_buffer = max(6_000_000.0, round(monthly_fixed * 0.3, -5))
    spendable_wallet = max(0.0, wallet - escrow_deposit)
    raw_idle = max(0.0, spendable_wallet - upcoming_7d - safety_buffer)
    idle_cash_available = float(int(raw_idle // 500_000) * 500_000)
    est_yield_14d = round(idle_cash_available * apy * 14.0 / 365.0)
    est_annual_yield = round((ttt + idle_cash_available) * apy)

    # 14-day forecast (Fix: no double counting when itemized fixed payables exist + project COD batches)
    daily_baseline_outflow = round(monthly_fixed * 0.15 / 30.0) if has_itemized_fixed else round(monthly_fixed / 30.0)
    forecast_days: List[Dict[str, Any]] = []
    running = spendable_wallet
    min_projected = spendable_wallet
    negative_days = 0
    first_negative_date = None

    for offset in range(1, 15):
        d = cur_date + timedelta(days=offset)
        d_iso = d.isoformat()
        factor = 1.12 if d.weekday() in (5, 6) else 0.97
        inflow = round(avg_daily_rev * factor, -3)
        for cb_item in cod_by_date.get(d_iso, []):
            inflow += float(cb_item["net_amount"])
        outflow = daily_baseline_outflow
        due_notes: List[str] = []
        for inv_item in due_by_date.get(d_iso, []):
            outflow += float(inv_item["amount"])
            amt_m = float(inv_item["amount"]) / 1_000_000.0
            due_notes.append(f"{inv_item['supplier_name']} ({amt_m:.1f}tr)")
        running = round(running + inflow - outflow)
        if running < min_projected:
            min_projected = running
        if running < 0:
            negative_days += 1
            if first_negative_date is None:
                first_negative_date = d_iso
        forecast_days.append({
            "day_index": offset,
            "date": d_iso,
            "label": d.strftime("%d/%m"),
            "inflow": inflow,
            "outflow": outflow,
            "projected_wallet": running,
            "due_notes": due_notes,
        })

    if min_projected < 0 and ttt > 0:
        pull_amt = min(ttt, max(1_000_000.0, float(int((abs(min_projected) + 4_000_000) // 500_000 * 500_000))))
        agent_action = {
            "mode": "withdraw_from_ttt",
            "title": "Cảnh báo hụt tiền khả dụng khi đến hạn trả",
            "message": f"Dự báo ngày {first_negative_date} tiền khả dụng có thể âm. Nên rút {pull_amt:,.0f}đ từ Túi Thần Tài về.",
            "recommended_amount": pull_amt,
            "hold_days": 7,
            "est_yield_delta": 0,
        }
    elif idle_cash_available >= 2_000_000:
        agent_action = {
            "mode": "sweep_to_ttt",
            "title": "Có tiền thảnh thơi sinh lời +4,5%/năm",
            "message": (
                f"Sau khi khóa {escrow_deposit:,.0f}đ tiền cọc (nếu có), trừ {upcoming_7d:,.0f}đ phải trả 7 ngày "
                f"và {safety_buffer:,.0f}đ quỹ phòng thân, bạn còn {idle_cash_available:,.0f}đ thảnh thơi."
            ),
            "recommended_amount": idle_cash_available,
            "hold_days": 14,
            "est_yield_delta": est_yield_14d,
        }
    else:
        agent_action = {
            "mode": "balanced",
            "title": "Dòng tiền đang cân bằng an toàn",
            "message": "Tiền khả dụng khớp sát lịch phải trả & mức khoanh giữ của ngành.",
            "recommended_amount": 0.0,
            "hold_days": 7,
            "est_yield_delta": 0,
        }

    # Customer debts (ban_le)
    debts_rows = (
        db.query(CustomerDebt)
        .filter(CustomerDebt.merchant_id == merchant.id)
        .order_by(CustomerDebt.status.asc(), CustomerDebt.due_date.asc(), CustomerDebt.id.desc())
        .all()
    )
    customer_debts = []
    total_receivables = 0.0
    for drow in debts_rows:
        amt = float(drow.amount)
        if drow.status == "unpaid":
            total_receivables += amt
        customer_debts.append({
            "id": drow.id,
            "customer_name": drow.customer_name,
            "customer_phone": drow.customer_phone,
            "amount": amt,
            "due_date": drow.due_date,
            "note": drow.note,
            "status": drow.status,
            "payment_link_code": drow.payment_link_code,
            "paid_date": drow.paid_date,
        })

    ttt_rows = (
        db.query(TttTransfer)
        .filter(TttTransfer.merchant_id == merchant.id)
        .order_by(TttTransfer.id.desc())
        .limit(8)
        .all()
    )
    ttt_history = [
        {
            "id": t.id,
            "action_date": t.action_date,
            "direction": t.direction,
            "amount": float(t.amount),
            "hold_days": t.hold_days,
            "est_yield": float(t.est_yield),
            "note": t.note,
        }
        for t in ttt_rows
    ]

    score = float(merchant.transparency_score or 80.0)
    base_limit = float(merchant.base_credit_limit or 50_000_000.0)
    unlocked_limit = round(base_limit * (0.65 + 0.55 * (score / 100.0)), -5)
    apr_pct = round(max(11.5, 18.0 - (score - 50.0) * 0.12), 1)

    return {
        "merchant": {
            "id": merchant.id,
            "name": merchant.name,
            "owner_name": merchant.owner_name,
            "industry": merchant.industry,
            "city": merchant.city,
        },
        "profile": profile,
        "balances": {
            "wallet_balance": wallet,
            "spendable_wallet": spendable_wallet,
            "ttt_balance": ttt,
            "total_liquidity": wallet + ttt,
            "ttt_apy": apy,
            "est_annual_yield": est_annual_yield,
            "escrow_deposit_balance": escrow_deposit,
            "cod_pending_balance": cod_pending,
        },
        "formula": {
            "cash_on_hand": wallet,
            "upcoming_payables_7d": upcoming_7d,
            "total_pending_payables": total_pending_payables,
            "escrow_deposit_locked": escrow_deposit,
            "safety_buffer": safety_buffer,
            "cod_pending_excluded": cod_pending,
            "spendable_wallet": spendable_wallet,
            "idle_cash_available": idle_cash_available,
            "formula_text": "Tiền thực Ví − Tiền cọc khóa cứng − Phải trả 7 ngày − Quỹ phòng thân = Tiền thảnh thơi",
        },
        "agent_action": agent_action,
        "payables_by_group": payables_by_group,
        "payables": payables_out,
        "customer_debts": customer_debts,
        "total_customer_receivables": total_receivables,
        "two_way_debt_summary": {
            "total_receivables": total_receivables,
            "total_payables": total_pending_payables,
            "net_debt_gap": total_receivables - total_pending_payables,
        },
        "customer_deposits": customer_deposits,
        "cod_batches": cod_batches,
        "forecast": {
            "days": forecast_days,
            "min_projected_wallet": min_projected,
            "negative_days": negative_days,
            "first_negative_date": first_negative_date,
        },
        "vay_nhanh": {
            "transparency_score": score,
            "unlocked_limit": unlocked_limit,
            "apr_pct": apr_pct,
            "momo_qr_ratio_pct": round(float(merchant.momo_qr_ratio or 0.65) * 100.0, 1),
        },
        "ttt_history": ttt_history,
    }


def execute_ttt_sweep(
    db: Session,
    merchant: Merchant,
    user: User,
    payload: SweepRequest,
    idempotency_key: str = "",
) -> Dict[str, Any]:
    scope = f"cfo_sweep:{merchant.id}"
    cached = lookup_idempotent_response(db, idempotency_key, scope)
    if cached is not None:
        return cached["body"]

    amt = float(payload.amount)
    wallet = float(merchant.wallet_balance)
    ttt = float(merchant.ttt_balance)
    escrow = float(merchant.escrow_deposit_balance or 0.0)
    spendable = max(0.0, wallet - escrow)
    apy = float(merchant.ttt_apy or 0.045)
    today_iso = get_settings().today.isoformat()

    if payload.direction == "in_to_ttt":
        if amt > spendable:
            if amt <= wallet and escrow > 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Không thể quét lạm vào {escrow:,.0f}đ tiền cọc khách đang khóa cứng! Tiền khả dụng chỉ còn {spendable:,.0f}đ.",
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Ví khả dụng chỉ còn {spendable:,.0f}đ, không đủ để quét {amt:,.0f}đ.",
            )
        merchant.wallet_balance = wallet - amt
        merchant.ttt_balance = ttt + amt
        est_yield = round(amt * apy * payload.hold_days / 365.0)
        note = payload.note or f"Quét tiền thảnh thơi vào Túi Thần Tài ({payload.hold_days} ngày)"
    else:
        if amt > ttt:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Túi Thần Tài chỉ còn {ttt:,.0f}đ, không đủ để rút {amt:,.0f}đ.",
            )
        merchant.wallet_balance = wallet + amt
        merchant.ttt_balance = ttt - amt
        est_yield = 0.0
        note = payload.note or "Rút từ Túi Thần Tài về Ví Đối Tác"

    db.add(
        TttTransfer(
            merchant_id=merchant.id,
            action_date=today_iso,
            direction=payload.direction,
            amount=amt,
            hold_days=payload.hold_days,
            est_yield=est_yield,
            note=note,
            created_by_user_id=user.id,
        )
    )
    db.commit()
    db.refresh(merchant)

    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=merchant.id,
        action=f"TTT_{payload.direction.upper()}",
        resource="/api/v1/cfo/sweep",
        status_code=200,
        detail=f"Số tiền {amt:,.0f}đ",
    )

    resp = {
        "ok": True,
        "direction": payload.direction,
        "amount": amt,
        "est_yield": est_yield,
        "wallet_balance": float(merchant.wallet_balance),
        "ttt_balance": float(merchant.ttt_balance),
        "dashboard": get_cfo_dashboard(db, merchant),
    }
    save_idempotent_response(db, idempotency_key, scope, 200, resp)
    return resp


def create_payable(db: Session, merchant: Merchant, user: User, payload: PayableCreateRequest) -> Dict[str, Any]:
    cur_date = get_settings().today
    due_iso = payload.due_date or (cur_date + timedelta(days=5)).isoformat()
    inv_code = payload.invoice_code or f"PC-{secrets.token_hex(2).upper()}"
    inv = SupplierInvoice(
        merchant_id=merchant.id,
        supplier_name=payload.supplier_name.strip(),
        invoice_code=inv_code,
        amount=float(payload.amount),
        due_date=due_iso,
        account_number=payload.account_number.strip(),
        account_holder=(payload.account_holder or payload.supplier_name).strip().upper(),
        bank_name=payload.bank_name.strip(),
        expense_group=payload.expense_group.strip(),
        note=payload.note.strip() or "Khoản phải trả mới",
        status="pending",
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=merchant.id,
        action="CREATE_PAYABLE",
        resource="/api/v1/cfo/invoices",
        status_code=201,
        detail=f"{inv.supplier_name} ({inv.expense_group}): {inv.amount:,.0f}đ",
    )
    return {"ok": True, "invoice_id": inv.id, "dashboard": get_cfo_dashboard(db, merchant)}


def pay_payable(
    db: Session,
    merchant: Merchant,
    user: User,
    invoice_id: int,
    idempotency_key: str = "",
) -> Dict[str, Any]:
    scope = f"cfo_pay_inv:{merchant.id}:{invoice_id}"
    cached = lookup_idempotent_response(db, idempotency_key, scope)
    if cached is not None:
        return cached["body"]

    inv = (
        db.query(SupplierInvoice)
        .filter(SupplierInvoice.id == invoice_id, SupplierInvoice.merchant_id == merchant.id)
        .first()
    )
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy khoản phải trả.")
    if inv.status == "paid":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Khoản này đã được thanh toán.")

    amt = float(inv.amount)
    wallet = float(merchant.wallet_balance)
    ttt = float(merchant.ttt_balance)
    escrow = float(merchant.escrow_deposit_balance or 0.0)
    spendable_wallet = max(0.0, wallet - escrow)

    if spendable_wallet + ttt < amt:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Số dư khả dụng (không gồm {escrow:,.0f}đ tiền cọc khóa cứng) chỉ còn {spendable_wallet + ttt:,.0f}đ.",
        )

    if spendable_wallet >= amt:
        merchant.wallet_balance = wallet - amt
        method_used = "wallet"
    else:
        shortfall = amt - spendable_wallet
        merchant.wallet_balance = wallet - spendable_wallet
        merchant.ttt_balance = ttt - shortfall
        method_used = "wallet+ttt"

    today_iso = get_settings().today.isoformat()
    inv.status = "paid"
    inv.paid_date = today_iso
    inv.payment_method = method_used

    db.add(
        LedgerEntry(
            merchant_id=merchant.id,
            entry_date=today_iso,
            entry_time="10:30",
            direction="out",
            amount=amt,
            channel="bank_transfer",
            counterparty=inv.supplier_name,
            account_number=inv.account_number,
            account_holder=inv.account_holder,
            note=f"Thanh toán {inv.invoice_code} ({inv.expense_group})",
            flow_type="cogs" if inv.expense_group in ("nguyen_lieu", "bao_bi", "moi_si", "nhap_hang", "vat_tu") else "opex",
            category=inv.expense_group,
            created_by_user_id=user.id,
        )
    )
    db.commit()
    db.refresh(merchant)

    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=merchant.id,
        action="PAY_PAYABLE",
        resource=f"/api/v1/cfo/invoices/{invoice_id}/pay",
        status_code=200,
        detail=f"Trả {inv.supplier_name} {amt:,.0f}đ qua {method_used}",
    )

    resp = {"ok": True, "invoice_id": inv.id, "method_used": method_used, "dashboard": get_cfo_dashboard(db, merchant)}
    save_idempotent_response(db, idempotency_key, scope, 200, resp)
    return resp


def create_customer_debt(db: Session, merchant: Merchant, user: User, payload: CustomerDebtCreateRequest) -> Dict[str, Any]:
    cur_date = get_settings().today
    debt = CustomerDebt(
        merchant_id=merchant.id,
        customer_name=payload.customer_name.strip(),
        customer_phone=payload.customer_phone.strip(),
        amount=float(payload.amount),
        due_date=payload.due_date or (cur_date + timedelta(days=5)).isoformat(),
        note=payload.note.strip() or "Ghi sổ mua chịu",
        status="unpaid",
        payment_link_code=f"MOMO-{secrets.token_hex(2).upper()}",
    )
    db.add(debt)
    db.commit()
    db.refresh(debt)
    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=merchant.id,
        action="CREATE_CUSTOMER_DEBT",
        resource="/api/v1/cfo/customer-debts",
        status_code=201,
        detail=f"{debt.customer_name}: {debt.amount:,.0f}đ",
    )
    return {"ok": True, "debt_id": debt.id, "dashboard": get_cfo_dashboard(db, merchant)}


def collect_customer_debt(
    db: Session,
    merchant: Merchant,
    user: User,
    debt_id: int,
    payment_method: str,
) -> Dict[str, Any]:
    debt = (
        db.query(CustomerDebt)
        .filter(CustomerDebt.id == debt_id, CustomerDebt.merchant_id == merchant.id)
        .first()
    )
    if debt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy khoản nợ khách hàng.")
    if debt.status == "paid":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Khoản nợ này đã được thu trước đó.")

    amt = float(debt.amount)
    today_iso = get_settings().today.isoformat()
    debt.status = "paid"
    debt.paid_date = today_iso

    if payment_method == "momo_qr":
        merchant.wallet_balance = float(merchant.wallet_balance) + amt
        channel = "momo_qr"
        alert_msg = f"Đã thu nợ {amt:,.0f}đ từ {debt.customer_name} qua MoMo ({debt.payment_link_code})!"
    else:
        channel = "cash"
        alert_msg = f"Đã gạch sổ thu tiền mặt {amt:,.0f}đ từ {debt.customer_name}."

    db.add(
        LedgerEntry(
            merchant_id=merchant.id,
            entry_date=today_iso,
            entry_time="14:15",
            direction="in",
            amount=amt,
            channel=channel,
            counterparty=debt.customer_name,
            note=f"Thu nợ khách quen ({debt.payment_link_code}): {debt.note}",
            flow_type="sales_rev",
            category="debt_collection",
            created_by_user_id=user.id,
        )
    )
    db.commit()
    db.refresh(merchant)

    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=merchant.id,
        action="COLLECT_CUSTOMER_DEBT",
        resource=f"/api/v1/cfo/customer-debts/{debt_id}/collect",
        status_code=200,
        detail=alert_msg,
    )
    return {"ok": True, "message": alert_msg, "dashboard": get_cfo_dashboard(db, merchant)}


# Itemized Service Deposit Flows
def create_customer_deposit(db: Session, merchant: Merchant, user: User, payload: DepositCreateRequest) -> Dict[str, Any]:
    cur_date = get_settings().today
    amt = float(payload.amount)
    appt_iso = payload.appt_date or (cur_date + timedelta(days=3)).isoformat()
    dep = CustomerDeposit(
        merchant_id=merchant.id,
        customer_name=payload.customer_name.strip(),
        service_name=payload.service_name.strip(),
        amount=amt,
        appt_date=appt_iso,
        status="holding",
    )
    merchant.wallet_balance = float(merchant.wallet_balance) + amt
    db.add(dep)
    db.flush()
    sync_escrow_from_deposits(db, merchant)

    db.add(
        LedgerEntry(
            merchant_id=merchant.id,
            entry_date=cur_date.isoformat(),
            entry_time="11:10",
            direction="in",
            amount=amt,
            channel="momo_qr",
            counterparty=dep.customer_name,
            note=f"Nhận cọc: {dep.service_name}",
            flow_type="customer_deposit",
            category="escrow_deposit",
            created_by_user_id=user.id,
        )
    )
    db.commit()
    db.refresh(merchant)

    msg = f"Đã nhận & khoanh riêng {amt:,.0f}đ cọc của {dep.customer_name} ({dep.service_name})."
    write_audit_log(db, user.email, user.role, "CREATE_DEPOSIT", "/api/v1/cfo/deposits", 201, merchant.id, msg)
    return {"ok": True, "deposit_id": dep.id, "message": msg, "dashboard": get_cfo_dashboard(db, merchant)}


def settle_customer_deposit(
    db: Session,
    merchant: Merchant,
    user: User,
    deposit_id: int,
    outcome: str,
) -> Dict[str, Any]:
    dep = (
        db.query(CustomerDeposit)
        .filter(CustomerDeposit.id == deposit_id, CustomerDeposit.merchant_id == merchant.id)
        .first()
    )
    if dep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiếu đặt cọc.")
    if dep.status != "holding":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Phiếu cọc này đã được xử lý trước đó.")

    amt = float(dep.amount)
    today_iso = get_settings().today.isoformat()
    dep.settled_date = today_iso

    if outcome == "complete":
        dep.status = "completed"
        db.add(
            LedgerEntry(
                merchant_id=merchant.id,
                entry_date=today_iso,
                entry_time="15:00",
                direction="in",
                amount=amt,
                channel="escrow_release",
                counterparty=dep.customer_name,
                note=f"Hoàn thành dịch vụ & ghi nhận doanh thu: {dep.service_name}",
                flow_type="sales_rev",
                category="service_completed",
                created_by_user_id=user.id,
            )
        )
        msg = f"Đã hoàn thành dịch vụ '{dep.service_name}' và giải phóng {amt:,.0f}đ cọc vào tiền tự do!"
    else:
        if float(merchant.wallet_balance) < amt:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ví không đủ số dư để hoàn trả tiền cọc.")
        dep.status = "refunded"
        merchant.wallet_balance = float(merchant.wallet_balance) - amt
        db.add(
            LedgerEntry(
                merchant_id=merchant.id,
                entry_date=today_iso,
                entry_time="15:00",
                direction="out",
                amount=amt,
                channel="momo_wallet",
                counterparty=dep.customer_name,
                note=f"Hoàn tiền cọc do hủy lịch: {dep.service_name}",
                flow_type="refund",
                category="deposit_refund",
                is_refund=True,
                created_by_user_id=user.id,
            )
        )
        msg = f"Đã hoàn trả {amt:,.0f}đ tiền cọc cho {dep.customer_name}."

    db.flush()
    sync_escrow_from_deposits(db, merchant)
    db.commit()
    db.refresh(merchant)

    write_audit_log(db, user.email, user.role, f"DEPOSIT_{outcome.upper()}", f"/api/v1/cfo/deposits/{deposit_id}", 200, merchant.id, msg)
    return {"ok": True, "message": msg, "dashboard": get_cfo_dashboard(db, merchant)}


# Itemized Online COD Flows
def create_cod_batch(db: Session, merchant: Merchant, user: User, payload: CodBatchCreateRequest) -> Dict[str, Any]:
    cur_date = get_settings().today
    gross = float(payload.gross_amount)
    fee = float(payload.fee_amount)
    if fee >= gross:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Phí sàn/ship phải nhỏ hơn tổng thu hộ COD.")
    net = gross - fee
    batch = CodBatch(
        merchant_id=merchant.id,
        platform_name=payload.platform_name.strip(),
        order_count=payload.order_count,
        gross_amount=gross,
        fee_amount=fee,
        net_amount=net,
        expected_date=payload.expected_date or (cur_date + timedelta(days=4)).isoformat(),
        status="pending",
    )
    db.add(batch)
    db.flush()
    sync_cod_from_batches(db, merchant)
    db.commit()
    db.refresh(merchant)

    msg = f"Đã ghi nhận lô {batch.order_count} đơn {batch.platform_name} (Thực nhận dự kiến {net:,.0f}đ sau phí)."
    write_audit_log(db, user.email, user.role, "CREATE_COD_BATCH", "/api/v1/cfo/cod-batches", 201, merchant.id, msg)
    return {"ok": True, "batch_id": batch.id, "message": msg, "dashboard": get_cfo_dashboard(db, merchant)}


def settle_cod_batch(
    db: Session,
    merchant: Merchant,
    user: User,
    batch_id: int,
    outcome: str,
) -> Dict[str, Any]:
    batch = (
        db.query(CodBatch)
        .filter(CodBatch.id == batch_id, CodBatch.merchant_id == merchant.id)
        .first()
    )
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lô COD.")
    if batch.status != "pending":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lô COD này đã đối soát trước đó.")

    today_iso = get_settings().today.isoformat()
    batch.settled_date = today_iso

    if outcome == "settle":
        batch.status = "settled"
        net = float(batch.net_amount)
        merchant.wallet_balance = float(merchant.wallet_balance) + net
        db.add(
            LedgerEntry(
                merchant_id=merchant.id,
                entry_date=today_iso,
                entry_time="16:30",
                direction="in",
                amount=net,
                channel="bank_transfer",
                counterparty=batch.platform_name,
                note=f"Đối soát {batch.order_count} đơn (Gross {float(batch.gross_amount):,.0f}đ − Phí {float(batch.fee_amount):,.0f}đ)",
                flow_type="sales_rev",
                category="cod_settlement",
                created_by_user_id=user.id,
            )
        )
        msg = f"{batch.platform_name} đã giải ngân thực tế {net:,.0f}đ về Ví Đối Tác!"
    else:
        batch.status = "returned"
        return_fee = round(float(batch.order_count) * 20_000.0)
        merchant.wallet_balance = max(0.0, float(merchant.wallet_balance) - return_fee)
        db.add(
            LedgerEntry(
                merchant_id=merchant.id,
                entry_date=today_iso,
                entry_time="16:30",
                direction="out",
                amount=return_fee,
                channel="bank_transfer",
                counterparty=batch.platform_name,
                note=f"Phí ship hoàn hàng lô {batch.order_count} đơn",
                flow_type="opex",
                category="phi_ship_quang_cao",
                created_by_user_id=user.id,
            )
        )
        msg = f"Đã ghi nhận hoàn hàng lô {batch.platform_name} (trừ {return_fee:,.0f}đ phí ship hoàn từ Ví)."

    db.flush()
    sync_cod_from_batches(db, merchant)
    db.commit()
    db.refresh(merchant)

    write_audit_log(db, user.email, user.role, f"COD_{outcome.upper()}", f"/api/v1/cfo/cod-batches/{batch_id}", 200, merchant.id, msg)
    return {"ok": True, "message": msg, "dashboard": get_cfo_dashboard(db, merchant)}


def adjust_reserve(db: Session, merchant: Merchant, user: User, payload: ReserveAdjustRequest) -> Dict[str, Any]:
    """Backward-compatible wrapper routing reserve adjustments into itemized records."""
    act = payload.action
    if act == "deposit_in":
        return create_customer_deposit(
            db,
            merchant,
            user,
            DepositCreateRequest(customer_name="Khách đặt cọc tại tiệm", service_name=payload.note or "Đặt cọc dịch vụ", amount=payload.amount),
        )
    if act == "cod_add":
        return create_cod_batch(
            db,
            merchant,
            user,
            CodBatchCreateRequest(platform_name="Đơn COD giao hàng", order_count=5, gross_amount=payload.amount, fee_amount=0.0),
        )
    if act == "deposit_release":
        holding = (
            db.query(CustomerDeposit)
            .filter(CustomerDeposit.merchant_id == merchant.id, CustomerDeposit.status == "holding")
            .order_by(CustomerDeposit.id.asc())
            .first()
        )
        if holding:
            return settle_customer_deposit(db, merchant, user, holding.id, "complete")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Không còn phiếu cọc nào đang giữ.")
    # cod_settle
    pending = (
        db.query(CodBatch)
        .filter(CodBatch.merchant_id == merchant.id, CodBatch.status == "pending")
        .order_by(CodBatch.id.asc())
        .first()
    )
    if pending:
        return settle_cod_batch(db, merchant, user, pending.id, "settle")
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Không còn lô COD nào chờ đối soát.")
