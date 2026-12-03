"""Unified Industry-Adaptive CFO Core Service with Hard Escrow Lock & Itemized Domain Flows."""
from __future__ import annotations

import json
import secrets
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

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
    RedLabelCandidate,
    RiskEvent,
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
def _safe_id(value) -> int:
    """Mã hóa đơn/khoản nợ do LLM đề xuất có thể là chữ (vd 'tien_thue_Q3'): coi như không tìm thấy thay vì lỗi 500."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return -1


ACTIVE_PAYABLE_STATUSES = {"pending", "partial", "on_hold_verification"}


def load_industry_profiles() -> Dict[str, Any]:
    path = get_settings().industry_profiles_path
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _load_cash_expense_limit() -> float:
    path = get_settings().tax_config_path
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return float(data.get("cash_expense_limit", 5_000_000.0))
    except Exception:
        return 5_000_000.0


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


def _learn_merchant_revenue_profile(db: Session, merchant: Merchant, cur_date: date) -> Dict[str, Any]:
    """Learn weekday/weekend revenue + recent 7d EWMA trend from merchant's historical ledger."""
    start_iso = (cur_date - timedelta(days=45)).isoformat()
    end_iso = cur_date.isoformat()
    rows = (
        db.query(LedgerEntry)
        .filter(
            LedgerEntry.merchant_id == merchant.id,
            LedgerEntry.direction == "in",
            LedgerEntry.flow_type == "sales_rev",
            LedgerEntry.entry_date >= start_iso,
            LedgerEntry.entry_date < end_iso,
        )
        .all()
    )

    daily_totals: Dict[date, float] = {}
    for r in rows:
        try:
            d_obj = date.fromisoformat(r.entry_date)
        except ValueError:
            continue
        daily_totals[d_obj] = daily_totals.get(d_obj, 0.0) + float(r.amount)

    fallback_base = float(merchant.avg_daily_revenue or 2_500_000.0)
    if len(daily_totals) < 6:
        return {
            "method": "fallback_profile",
            "observed_days": len(daily_totals),
            "weekday_avg": round(fallback_base * 0.97, -3),
            "weekend_avg": round(fallback_base * 1.12, -3),
            "trend_factor": 1.0,
            "trend_pct": 0.0,
        }

    wd_num, wd_den = 0.0, 0.0
    we_num, we_den = 0.0, 0.0
    recent_vals: List[float] = []
    prior_vals: List[float] = []
    for d_obj, amt in daily_totals.items():
        age = max(1, (cur_date - d_obj).days)
        w = 0.92 ** age
        if d_obj.weekday() in (5, 6):
            we_num += amt * w
            we_den += w
        else:
            wd_num += amt * w
            wd_den += w
        if age <= 7:
            recent_vals.append(amt)
        else:
            prior_vals.append(amt)

    overall_avg = sum(daily_totals.values()) / len(daily_totals)
    weekday_avg = (wd_num / wd_den) if wd_den > 0 else overall_avg
    weekend_avg = (we_num / we_den) if we_den > 0 else max(weekday_avg * 1.08, overall_avg)

    if len(recent_vals) >= 3 and len(prior_vals) >= 3:
        rec_avg = sum(recent_vals) / len(recent_vals)
        pri_avg = max(1.0, sum(prior_vals) / len(prior_vals))
        trend_factor = max(0.88, min(1.12, 0.5 + 0.5 * (rec_avg / pri_avg)))
    else:
        trend_factor = 1.0

    return {
        "method": "historical_ewma_dow",
        "observed_days": len(daily_totals),
        "weekday_avg": round(weekday_avg * trend_factor, -3),
        "weekend_avg": round(weekend_avg * trend_factor, -3),
        "trend_factor": round(trend_factor, 4),
        "trend_pct": round((trend_factor - 1.0) * 100.0, 1),
    }


def _project_14_days(
    cur_date: date,
    spendable_wallet: float,
    monthly_fixed: float,
    has_itemized_fixed: bool,
    pending_invoices: List[Dict[str, Any]],
    pending_cods: List[Dict[str, Any]],
    rev_profile: Dict[str, Any],
) -> Dict[str, Any]:
    """Deterministic 14-day cashflow engine shared by live dashboard & plan re-simulator."""
    due_by_date: Dict[str, List[Dict[str, Any]]] = {}
    for inv in pending_invoices:
        due_by_date.setdefault(str(inv["due_date"]), []).append(inv)

    cod_by_date: Dict[str, List[Dict[str, Any]]] = {}
    for cb in pending_cods:
        cod_by_date.setdefault(str(cb["expected_date"]), []).append(cb)

    daily_baseline_outflow = round(monthly_fixed * 0.15 / 30.0) if has_itemized_fixed else round(monthly_fixed / 30.0)
    forecast_days: List[Dict[str, Any]] = []
    running = spendable_wallet
    min_projected = spendable_wallet
    negative_days = 0
    first_negative_date = None

    wd_rev = float(rev_profile["weekday_avg"])
    we_rev = float(rev_profile["weekend_avg"])

    for offset in range(1, 15):
        d = cur_date + timedelta(days=offset)
        d_iso = d.isoformat()
        inflow = round(we_rev if d.weekday() in (5, 6) else wd_rev, -3)
        for cb_item in cod_by_date.get(d_iso, []):
            inflow += float(cb_item["net_amount"])

        outflow = daily_baseline_outflow
        due_notes: List[str] = []
        for inv_item in due_by_date.get(d_iso, []):
            rem_val = float(inv_item.get("remaining_amount", inv_item["amount"]))
            if rem_val <= 0:
                continue
            outflow += rem_val
            amt_m = rem_val / 1_000_000.0
            hold_tag = " [Giữ xác minh]" if inv_item.get("status") == "on_hold_verification" else ""
            due_notes.append(f"{inv_item['supplier_name']} ({amt_m:.1f}tr{hold_tag})")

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

    return {
        "days": forecast_days,
        "min_projected_wallet": min_projected,
        "negative_days": negative_days,
        "first_negative_date": first_negative_date,
        "model_meta": rev_profile,
    }


def _build_agent_action(
    min_projected: float,
    negative_days: int,
    first_negative_date: Optional[str],
    ttt: float,
    escrow_deposit: float,
    upcoming_7d: float,
    safety_buffer: float,
    idle_cash_available: float,
    est_yield_14d: float,
) -> Dict[str, Any]:
    """Explicit 6-state cashflow risk classification — NEVER marks negative forecast as safe."""
    deficit_amount = max(0.0, float(-min_projected)) if min_projected < 0 else 0.0
    remaining_after_ttt = max(0.0, deficit_amount - float(ttt))

    if min_projected < 0:
        if ttt <= 0:
            return {
                "mode": "critical_deficit",
                "severity": "danger",
                "title": "Cảnh báo thiếu hụt dòng tiền nghiêm trọng!",
                "message": (
                    f"Dự báo âm thấp nhất {deficit_amount:,.0f}đ ({negative_days} ngày âm, từ {first_negative_date}). "
                    "Túi Thần Tài đã về 0đ — cần thu hồi nợ, thương lượng giãn hạn hoặc mở Vay Nhanh cùng Moni AI."
                ),
                "recommended_amount": 0.0,
                "deficit_amount": deficit_amount,
                "remaining_gap_after_ttt": deficit_amount,
                "hold_days": 7,
                "est_yield_delta": 0,
            }
        if ttt < deficit_amount:
            return {
                "mode": "critical_deficit_partial_ttt",
                "severity": "danger",
                "title": "Cảnh báo thiếu hụt lớn — Rút hết Túi Thần Tài vẫn thiếu!",
                "message": (
                    f"Dự báo âm {deficit_amount:,.0f}đ (từ {first_negative_date}). Dù rút toàn bộ {ttt:,.0f}đ từ Túi Thần Tài "
                    f"vẫn còn thiếu {remaining_after_ttt:,.0f}đ — cần lập phương án xử lý ngay với Moni AI."
                ),
                "recommended_amount": ttt,
                "deficit_amount": deficit_amount,
                "remaining_gap_after_ttt": remaining_after_ttt,
                "hold_days": 7,
                "est_yield_delta": 0,
            }
        pull_amt = min(ttt, max(1_000_000.0, float(int((deficit_amount + 4_000_000) // 500_000 * 500_000))))
        return {
            "mode": "withdraw_from_ttt",
            "severity": "warn",
            "title": "Cảnh báo hụt tiền khả dụng khi đến hạn trả",
            "message": (
                f"Dự báo ngày {first_negative_date} tiền khả dụng âm {deficit_amount:,.0f}đ. "
                f"Nên rút {pull_amt:,.0f}đ từ Túi Thần Tài về để bù đủ toàn bộ."
            ),
            "recommended_amount": pull_amt,
            "deficit_amount": deficit_amount,
            "remaining_gap_after_ttt": 0.0,
            "hold_days": 7,
            "est_yield_delta": 0,
        }

    if min_projected < safety_buffer:
        return {
            "mode": "tight_buffer",
            "severity": "warn",
            "title": "Quỹ vận hành sát ngưỡng tối thiểu",
            "message": (
                f"Số dư thấp nhất 14 ngày tới còn {min_projected:,.0f}đ, dưới quỹ phòng thân {safety_buffer:,.0f}đ. "
                "Tạm giữ tiền tại Ví Đối Tác, chưa nên quét thêm sang Túi Thần Tài."
            ),
            "recommended_amount": 0.0,
            "deficit_amount": 0.0,
            "remaining_gap_after_ttt": 0.0,
            "hold_days": 7,
            "est_yield_delta": 0,
        }

    if idle_cash_available >= 2_000_000:
        return {
            "mode": "sweep_to_ttt",
            "severity": "ok",
            "title": "Có tiền thảnh thơi sinh lời +4,5%/năm",
            "message": (
                f"Sau khi khóa {escrow_deposit:,.0f}đ tiền cọc (nếu có), trừ {upcoming_7d:,.0f}đ phải trả 7 ngày "
                f"và {safety_buffer:,.0f}đ quỹ phòng thân, bạn còn {idle_cash_available:,.0f}đ thảnh thơi."
            ),
            "recommended_amount": idle_cash_available,
            "deficit_amount": 0.0,
            "remaining_gap_after_ttt": 0.0,
            "hold_days": 14,
            "est_yield_delta": est_yield_14d,
        }

    return {
        "mode": "balanced",
        "severity": "ok",
        "title": "Dòng tiền đang cân bằng an toàn",
        "message": "Tiền khả dụng luôn dương và trên mức quỹ phòng thân trong suốt 14 ngày tới.",
        "recommended_amount": 0.0,
        "deficit_amount": 0.0,
        "remaining_gap_after_ttt": 0.0,
        "hold_days": 7,
        "est_yield_delta": 0,
    }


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
    on_hold_payables_total = 0.0
    total_disputed_payables = 0.0
    has_itemized_fixed = False

    for inv in invoices:
        due_d = date.fromisoformat(inv.due_date)
        days_left = (due_d - cur_date).days
        amt = float(inv.amount)
        paid_amt = float(getattr(inv, "paid_amount", 0.0) or 0.0)
        if inv.status == "paid":
            paid_amt = amt
        remaining_amt = 0.0 if inv.status in ("paid", "duplicate_rejected", "cancelled") else max(0.0, amt - paid_amt)
        disputed_amt = float(getattr(inv, "disputed_amount", 0.0) or 0.0)
        bill_period = (getattr(inv, "billing_period", "") or "").strip()
        tax_doc = getattr(inv, "tax_doc_status", "pending_doc") or "pending_doc"

        item = {
            "id": inv.id,
            "supplier_name": inv.supplier_name,
            "invoice_code": inv.invoice_code,
            "amount": amt,
            "paid_amount": paid_amt,
            "remaining_amount": remaining_amt,
            "disputed_amount": disputed_amt,
            "due_date": inv.due_date,
            "days_left": days_left,
            "expense_group": inv.expense_group,
            "billing_period": bill_period,
            "tax_doc_status": tax_doc,
            "account_number": inv.account_number,
            "account_holder": inv.account_holder,
            "bank_name": inv.bank_name,
            "note": inv.note,
            "status": inv.status,
            "paid_date": inv.paid_date,
            "payment_method": inv.payment_method,
        }
        payables_out.append(item)
        if inv.status in ACTIVE_PAYABLE_STATUSES and remaining_amt > 0:
            # Principle 1: obligations stay counted in CFO & forecast even while on_hold_verification!
            total_pending_payables += remaining_amt
            if inv.status == "on_hold_verification":
                on_hold_payables_total += remaining_amt
            if inv.expense_group in FIXED_COST_GROUPS and days_left <= 14:
                has_itemized_fixed = True
            if inv.expense_group in group_totals:
                group_totals[inv.expense_group] += remaining_amt
            else:
                group_totals[inv.expense_group] = remaining_amt
            if days_left <= 7:
                upcoming_7d += remaining_amt
            due_by_date.setdefault(inv.due_date, []).append(item)
        if disputed_amt > 0 and inv.status not in ("duplicate_rejected", "cancelled"):
            total_disputed_payables += disputed_amt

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

    # History-aware 14-day forecast (EWMA weekday/weekend + damped trend + itemized COD/payables)
    rev_profile = _learn_merchant_revenue_profile(db, merchant, cur_date)
    pending_invs = [p for p in payables_out if p["status"] in ACTIVE_PAYABLE_STATUSES and p["remaining_amount"] > 0]
    pending_cods = [c for c in cod_batches if c["status"] == "pending"]
    forecast_res = _project_14_days(
        cur_date=cur_date,
        spendable_wallet=spendable_wallet,
        monthly_fixed=monthly_fixed,
        has_itemized_fixed=has_itemized_fixed,
        pending_invoices=pending_invs,
        pending_cods=pending_cods,
        rev_profile=rev_profile,
    )
    min_projected = float(forecast_res["min_projected_wallet"])
    negative_days = int(forecast_res["negative_days"])
    first_negative_date = forecast_res["first_negative_date"]

    agent_action = _build_agent_action(
        min_projected=min_projected,
        negative_days=negative_days,
        first_negative_date=first_negative_date,
        ttt=ttt,
        escrow_deposit=escrow_deposit,
        upcoming_7d=upcoming_7d,
        safety_buffer=safety_buffer,
        idle_cash_available=idle_cash_available,
        est_yield_14d=est_yield_14d,
    )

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
            "on_hold_payables_total": on_hold_payables_total,
            "total_disputed_payables": total_disputed_payables,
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
        "forecast": forecast_res,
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
    due_iso = (payload.due_date or "").strip() or (cur_date + timedelta(days=5)).isoformat()
    inv_code = (payload.invoice_code or "").strip() or f"PC-{secrets.token_hex(2).upper()}"
    bill_period = (payload.billing_period or "").strip()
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
        billing_period=bill_period,
        note=payload.note.strip() or "Khoản phải trả mới",
        status="pending",
    )
    db.add(inv)
    db.flush()

    from backend.services.safety_service import screen_new_payable
    safety_alert = screen_new_payable(db, merchant, user, inv)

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
    return {"ok": True, "invoice_id": inv.id, "safety_alert": safety_alert, "dashboard": get_cfo_dashboard(db, merchant)}


def pay_payable(
    db: Session,
    merchant: Merchant,
    user: User,
    invoice_id: int,
    idempotency_key: str = "",
    pay_amount: Optional[float] = None,
    payment_channel: str = "bank_transfer",
    allow_on_hold: bool = False,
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
    if inv.status in ("paid", "duplicate_rejected", "cancelled"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Khoản này đã được thanh toán hoặc đã hủy.")

    if inv.account_number:
        red = (
            db.query(RedLabelCandidate)
            .filter(
                RedLabelCandidate.account_number == inv.account_number,
                RedLabelCandidate.status == "approved",
            )
            .first()
        )
        if red is not None:
            inv_acct = inv.account_number
            red_reason = red.reason
            db.rollback()
            write_audit_log(
                db,
                actor_email=user.email,
                actor_role=user.role,
                merchant_id=merchant.id,
                action="PAY_BLOCKED_RED_LABEL",
                resource=f"/api/v1/cfo/invoices/{invoice_id}/pay",
                status_code=403,
                detail=f"Chặn thanh toán STK {inv_acct} dính Nhãn Đỏ toàn mạng MoMo.",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Chặn thanh toán khẩn cấp: STK {inv_acct} đã bị gắn Nhãn Đỏ toàn mạng MoMo ({red_reason}).",
            )

    if inv.status == "on_hold_verification" and not allow_on_hold:
        inv_code = inv.invoice_code
        db.rollback()
        write_audit_log(
            db,
            actor_email=user.email,
            actor_role=user.role,
            merchant_id=merchant.id,
            action="PAY_BLOCKED_ON_HOLD",
            resource=f"/api/v1/cfo/invoices/{invoice_id}/pay",
            status_code=409,
            detail=f"Chặn thanh toán hóa đơn {inv_code} đang tạm giữ chờ xác minh.",
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hóa đơn đang tạm giữ chờ xác minh người nhận/chứng từ. Vui lòng hoàn tất xác minh tại mục An toàn trước khi thanh toán.",
        )

    if allow_on_hold:
        is_verified_vendor_flag = bool((inv.account_number or "").strip())
    else:
        from backend.services.safety_service import verify_payable_before_direct_pay

        is_verified_vendor_flag = verify_payable_before_direct_pay(db, merchant, user, inv)

    total_amt = float(inv.amount)
    already_paid = float(inv.paid_amount or 0.0)
    remaining = max(0.0, total_amt - already_paid)
    if remaining <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Hóa đơn này đã trả đủ toàn bộ số tiền.")

    if pay_amount is not None:
        if float(pay_amount) > remaining + 1.0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Số tiền trả ({pay_amount:,.0f}đ) vượt quá phần còn lại phải trả ({remaining:,.0f}đ).",
            )
        amt = float(pay_amount)
    else:
        amt = remaining

    if payment_channel == "cash":
        method_used = "cash"
    else:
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
    inv.paid_amount = round(already_paid + amt, 2)
    is_fully_paid = inv.paid_amount >= total_amt - 1.0
    inv.status = "paid" if is_fully_paid else "partial"
    if is_fully_paid:
        inv.paid_amount = total_amt
        inv.paid_date = today_iso
    inv.payment_method = method_used

    # Principle 2: Independent Tax Doc Validation (cash >= dynamic cash_expense_limit flagged even when Safety allowed)
    cash_limit = _load_cash_expense_limit()
    tax_doc_status = "cash_over_5m_warn" if (payment_channel == "cash" and amt >= cash_limit) else "tax_eligible"
    if getattr(inv, "tax_doc_status", "") != "cash_over_5m_warn":
        inv.tax_doc_status = tax_doc_status

    part_label = f" (Đợt {inv.paid_amount:,.0f}/{total_amt:,.0f}đ)" if not is_fully_paid else ""
    db.add(
        LedgerEntry(
            merchant_id=merchant.id,
            entry_date=today_iso,
            entry_time="10:30",
            direction="out",
            amount=amt,
            channel=payment_channel if payment_channel == "cash" else "bank_transfer",
            counterparty=inv.supplier_name,
            account_number=inv.account_number,
            account_holder=inv.account_holder,
            note=f"Thanh toán {inv.invoice_code}{part_label} ({inv.expense_group})",
            flow_type="cogs" if inv.expense_group in ("nguyen_lieu", "bao_bi", "moi_si", "nhap_hang", "vat_tu") else "opex",
            category=inv.expense_group,
            invoice_id=inv.id,
            tax_doc_status=tax_doc_status,
            is_verified_vendor=is_verified_vendor_flag,
            created_by_user_id=user.id,
        )
    )
    pending_evs = (
        db.query(RiskEvent)
        .filter(RiskEvent.merchant_id == merchant.id, RiskEvent.owner_feedback == "pending")
        .all()
    )
    for ev in pending_evs:
        try:
            ctx = json.loads(ev.context_json or "{}")
        except ValueError:
            ctx = {}
        if ctx.get("invoice_id") == inv.id:
            ev.owner_feedback = "resolved"

    db.commit()
    db.refresh(merchant)

    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=merchant.id,
        action="PAY_PAYABLE" if is_fully_paid else "PAY_PAYABLE_PARTIAL",
        resource=f"/api/v1/cfo/invoices/{invoice_id}/pay",
        status_code=200,
        detail=f"Trả {inv.supplier_name} {amt:,.0f}đ qua {method_used}{part_label}",
    )

    resp = {
        "ok": True,
        "invoice_id": inv.id,
        "paid_now": amt,
        "remaining_after": max(0.0, total_amt - inv.paid_amount),
        "invoice_status": inv.status,
        "tax_doc_status": tax_doc_status,
        "method_used": method_used,
        "vendor_verified": is_verified_vendor_flag,
        "dashboard": get_cfo_dashboard(db, merchant),
    }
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


def simulate_cashflow_plan(
    db: Session,
    merchant: Merchant,
    steps: List[Dict[str, Any]],
    today: Optional[date] = None,
) -> Dict[str, Any]:
    """Pure deterministic re-simulator verifying whether proposed plan steps truly solve cashflow deficit."""
    cur_date = today or get_settings().today
    dash = get_cfo_dashboard(db, merchant, today=cur_date)

    spendable = float(dash["balances"]["spendable_wallet"])
    ttt_avail = float(dash["balances"]["ttt_balance"])
    monthly_fixed = float(merchant.monthly_fixed_cost or 18_000_000.0)
    unlocked_limit = float(dash["vay_nhanh"]["unlocked_limit"])
    rev_profile = dash["forecast"].get("model_meta") or _learn_merchant_revenue_profile(db, merchant, cur_date)

    sim_invoices = [dict(p) for p in dash["payables"] if p["status"] in ACTIVE_PAYABLE_STATUSES and p["remaining_amount"] > 0]
    inv_map = {int(p["id"]): p for p in sim_invoices}
    debt_map = {int(d["id"]): dict(d) for d in dash["customer_debts"] if d["status"] == "unpaid"}
    sim_cods = [dict(c) for c in dash["cod_batches"] if c["status"] == "pending"]

    before_min = float(dash["forecast"]["min_projected_wallet"])
    before_neg_days = int(dash["forecast"]["negative_days"])
    before_first_neg = dash["forecast"]["first_negative_date"]

    loan_used = 0.0
    validated_steps: List[Dict[str, Any]] = []

    for idx, raw_step in enumerate(steps):
        act = str(raw_step.get("action_type", "")).strip()
        target_id = raw_step.get("target_id")
        req_amt = float(raw_step.get("amount") or 0.0)
        defer_days = int(raw_step.get("defer_days") or 12)
        defer_days = max(1, min(30, defer_days))

        feasible = True
        eff_amt = 0.0
        impact_note = ""

        if act == "withdraw_ttt":
            eff_amt = min(ttt_avail, req_amt if req_amt > 0 else ttt_avail)
            if eff_amt <= 0:
                feasible = False
                impact_note = "Túi Thần Tài không còn số dư để rút."
            else:
                ttt_avail -= eff_amt
                spendable += eff_amt
                impact_note = f"Rút {eff_amt:,.0f}đ từ Túi Thần Tài về Ví khả dụng."

        elif act == "reschedule_invoice":
            inv = inv_map.get(_safe_id(target_id)) if target_id is not None else None
            if inv is None:
                feasible = False
                impact_note = "Không tìm thấy hóa đơn chờ trả khớp mã."
            else:
                new_due = (cur_date + timedelta(days=defer_days)).isoformat()
                inv["due_date"] = new_due
                eff_amt = float(inv["amount"])
                impact_note = f"Giãn hạn '{inv['supplier_name']}' ({eff_amt:,.0f}đ) sang ngày {new_due}."

        elif act == "split_invoice":
            inv = inv_map.get(_safe_id(target_id)) if target_id is not None else None
            if inv is None:
                feasible = False
                impact_note = "Không tìm thấy hóa đơn để chia kỳ thanh toán."
            else:
                orig_amt = float(inv.get("remaining_amount", inv["amount"]))
                pay_now = max(0.0, min(orig_amt, req_amt if req_amt > 0 else round(orig_amt * 0.4, -5)))
                deferred_amt = orig_amt - pay_now
                new_due = (cur_date + timedelta(days=defer_days)).isoformat()
                inv["amount"] = pay_now
                inv["remaining_amount"] = pay_now
                if deferred_amt > 0:
                    sim_invoices.append({
                        **inv,
                        "id": -1000 - idx,
                        "amount": deferred_amt,
                        "remaining_amount": deferred_amt,
                        "due_date": new_due,
                    })
                eff_amt = deferred_amt
                impact_note = f"Trả trước {pay_now:,.0f}đ đúng hạn, giãn {deferred_amt:,.0f}đ sang ngày {new_due}."

        elif act == "collect_debt":
            debt = debt_map.pop(_safe_id(target_id), None) if target_id is not None else None
            if debt is None:
                feasible = False
                impact_note = "Không có khoản nợ khách chưa thu khớp mã."
            else:
                eff_amt = float(debt["amount"])
                spendable += eff_amt
                impact_note = f"Thu hồi công nợ '{debt['customer_name']}' (+{eff_amt:,.0f}đ vào Ví)."

        elif act == "vay_nhanh":
            avail_loan = max(0.0, unlocked_limit - loan_used)
            eff_amt = min(avail_loan, req_amt if req_amt > 0 else avail_loan)
            if eff_amt <= 0:
                feasible = False
                impact_note = "Đã hết hạn mức MoMo Vay Nhanh khả dụng."
            else:
                loan_used += eff_amt
                spendable += eff_amt
                impact_note = f"Giải ngân tạm ứng MoMo Vay Nhanh +{eff_amt:,.0f}đ (trong hạn mức {unlocked_limit:,.0f}đ)."

        elif act == "cut_optional_expense":
            inv = inv_map.get(_safe_id(target_id)) if target_id is not None else None
            if inv is not None:
                rem_v = float(inv.get("remaining_amount", inv["amount"]))
                cut_amt = min(rem_v, req_amt if req_amt > 0 else rem_v)
                inv["amount"] = max(0.0, float(inv["amount"]) - cut_amt)
                inv["remaining_amount"] = max(0.0, rem_v - cut_amt)
                eff_amt = cut_amt
                impact_note = f"Cắt/hoãn khoản chi '{inv['supplier_name']}' (-{eff_amt:,.0f}đ)."
            else:
                feasible = False
                impact_note = "Không tìm thấy khoản chi để cắt giảm."
        else:
            feasible = False
            impact_note = f"Loại hành động chưa hỗ trợ: {act}"

        validated_steps.append({
            **raw_step,
            "feasible": feasible,
            "effective_amount": eff_amt,
            "impact_note": impact_note,
        })

    # Recompute fixed itemized flag on simulated payables within 14d
    has_itemized_fixed = any(
        p["expense_group"] in FIXED_COST_GROUPS and (date.fromisoformat(str(p["due_date"])) - cur_date).days <= 14
        for p in sim_invoices
    )
    after_proj = _project_14_days(
        cur_date=cur_date,
        spendable_wallet=spendable,
        monthly_fixed=monthly_fixed,
        has_itemized_fixed=has_itemized_fixed,
        pending_invoices=sim_invoices,
        pending_cods=sim_cods,
        rev_profile=rev_profile,
    )
    after_min = float(after_proj["min_projected_wallet"])
    after_neg = int(after_proj["negative_days"])

    return {
        "before": {
            "min_projected_wallet": before_min,
            "negative_days": before_neg_days,
            "first_negative_date": before_first_neg,
            "deficit_amount": max(0.0, -before_min) if before_min < 0 else 0.0,
        },
        "after": {
            "min_projected_wallet": after_min,
            "negative_days": after_neg,
            "first_negative_date": after_proj["first_negative_date"],
            "remaining_gap": max(0.0, -after_min) if after_min < 0 else 0.0,
        },
        "solves_deficit": after_min >= 0.0,
        "improvement_amount": round(after_min - before_min),
        "validated_steps": validated_steps,
    }


def apply_approved_plan(
    db: Session,
    merchant: Merchant,
    user: User,
    steps: List[Dict[str, Any]],
    option_title: str = "",
) -> Dict[str, Any]:
    """Execute user-approved structured CFO plan steps against live SQLAlchemy tables."""
    cur_date = get_settings().today
    today_iso = cur_date.isoformat()
    executed_notes: List[str] = []

    for step in steps:
        act = str(step.get("action_type", "")).strip()
        target_id = step.get("target_id")
        req_amt = float(step.get("amount") or 0.0)
        defer_days = max(1, min(30, int(step.get("defer_days") or 12)))

        if act == "withdraw_ttt":
            ttt_now = float(merchant.ttt_balance or 0.0)
            amt = min(ttt_now, req_amt if req_amt > 0 else ttt_now)
            if amt > 0:
                execute_ttt_sweep(
                    db,
                    merchant,
                    user,
                    SweepRequest(direction="out_to_wallet", amount=amt, hold_days=7, note="Thực thi kế hoạch Moni AI"),
                )
                executed_notes.append(f"Rút {amt:,.0f}đ từ Túi Thần Tài về Ví.")

        elif act == "reschedule_invoice" and target_id is not None:
            inv = (
                db.query(SupplierInvoice)
                .filter(SupplierInvoice.id == _safe_id(target_id), SupplierInvoice.merchant_id == merchant.id, SupplierInvoice.status == "pending")
                .first()
            )
            if inv is not None:
                new_due = (cur_date + timedelta(days=defer_days)).isoformat()
                inv.due_date = new_due
                inv.note = f"{inv.note} [Moni AI: Thương lượng giãn hạn sang {new_due}]".strip()
                db.commit()
                executed_notes.append(f"Giãn hạn '{inv.supplier_name}' sang {new_due}.")

        elif act == "split_invoice" and target_id is not None:
            inv = (
                db.query(SupplierInvoice)
                .filter(SupplierInvoice.id == _safe_id(target_id), SupplierInvoice.merchant_id == merchant.id, SupplierInvoice.status == "pending")
                .first()
            )
            if inv is not None:
                orig_amt = float(inv.amount)
                pay_now = max(0.0, min(orig_amt, req_amt if req_amt > 0 else round(orig_amt * 0.4, -5)))
                rem = orig_amt - pay_now
                if rem > 0 and pay_now > 0:
                    new_due = (cur_date + timedelta(days=defer_days)).isoformat()
                    inv.amount = pay_now
                    inv.note = f"{inv.note} [Chia đợt 1]".strip()
                    db.add(
                        SupplierInvoice(
                            merchant_id=merchant.id,
                            supplier_name=inv.supplier_name,
                            invoice_code=f"{inv.invoice_code}-D2",
                            amount=rem,
                            due_date=new_due,
                            account_number=inv.account_number,
                            account_holder=inv.account_holder,
                            bank_name=inv.bank_name,
                            expense_group=inv.expense_group,
                            note=f"Đợt 2 giãn hạn từ {inv.invoice_code}",
                            status="pending",
                        )
                    )
                    db.commit()
                    executed_notes.append(f"Chia kỳ '{inv.supplier_name}': đợt 1 {pay_now:,.0f}đ, đợt 2 {rem:,.0f}đ ({new_due}).")

        elif act == "collect_debt" and target_id is not None:
            debt = (
                db.query(CustomerDebt)
                .filter(CustomerDebt.id == _safe_id(target_id), CustomerDebt.merchant_id == merchant.id, CustomerDebt.status == "unpaid")
                .first()
            )
            if debt is not None:
                collect_customer_debt(db, merchant, user, debt.id, "momo_qr")
                executed_notes.append(f"Thu nợ khách '{debt.customer_name}' (+{float(debt.amount):,.0f}đ).")

        elif act == "vay_nhanh" and req_amt > 0:
            dash_now = get_cfo_dashboard(db, merchant, today=cur_date)
            limit = float(dash_now["vay_nhanh"]["unlocked_limit"])
            borrow = min(limit, req_amt)
            if borrow > 0:
                merchant.wallet_balance = float(merchant.wallet_balance) + borrow
                db.add(
                    LedgerEntry(
                        merchant_id=merchant.id,
                        entry_date=today_iso,
                        entry_time="15:00",
                        direction="in",
                        amount=borrow,
                        channel="momo_loan",
                        counterparty="MoMo Vay Nhanh Nhà Bán Hàng",
                        note=f"Giải ngân cầu nối theo kế hoạch: {option_title or 'Moni AI'}",
                        flow_type="loan_in",
                        category="vay_nhanh",
                        created_by_user_id=user.id,
                    )
                )
                db.commit()
                executed_notes.append(f"Giải ngân MoMo Vay Nhanh +{borrow:,.0f}đ vào Ví Đối Tác.")

        elif act == "cut_optional_expense" and target_id is not None:
            inv = (
                db.query(SupplierInvoice)
                .filter(SupplierInvoice.id == _safe_id(target_id), SupplierInvoice.merchant_id == merchant.id, SupplierInvoice.status == "pending")
                .first()
            )
            if inv is not None:
                cut_amt = min(float(inv.amount), req_amt if req_amt > 0 else float(inv.amount))
                if cut_amt >= float(inv.amount):
                    inv.status = "cancelled"
                else:
                    inv.amount = float(inv.amount) - cut_amt
                inv.note = f"{inv.note} [Cắt giảm theo Moni AI]".strip()
                db.commit()
                executed_notes.append(f"Cắt giảm '{inv.supplier_name}' (-{cut_amt:,.0f}đ).")

    db.refresh(merchant)
    write_audit_log(
        db,
        user.email,
        user.role,
        "COPILOT_APPLY_PLAN",
        "/api/v1/copilot/apply-plan",
        200,
        merchant.id,
        "; ".join(executed_notes)[:400],
    )
    return {
        "ok": True,
        "executed_notes": executed_notes,
        "message": "Đã thực thi phương án được duyệt: " + ("; ".join(executed_notes) or "Hoàn tất."),
        "dashboard": get_cfo_dashboard(db, merchant, today=cur_date),
    }
