"""Unified 10-Scenario Business Cashflow & Risk Guard Service.

Covers all 10 paired SME scenarios (with Principle 1: held obligations stay in forecast;
Principle 2: Safe != Tax-Eligible) + Support Layer (Vietnamese Scam Check & Red Label):
  #1 Exact duplicate payment on paid invoice (HOLD)
  #2 Fuzzy duplicate invoice disguised by new code/wording (CAUTION)
  #3 Valid partial installment payments on 1 invoice (ALLOW)
  #4 Valid recurring expense across billing periods (ALLOW - Hard Negative)
  #5 Supplier impersonation account switch + JPMorgan trust-building trap (HOLD, keeps debt)
  #6 Valid supplier bank switch keeping legal entity (CAUTION - Hard Negative)
  #7 Over-invoiced claim exceeding confirmed order value (CAUTION, splits confirmed vs disputed)
  #8 Refund exceeding remaining refundable amount on order (HOLD)
  #9 Suspicious refund sequence / smurfing near 500k (CAUTION/HOLD with TreeSHAP)
  #10 Valid partial multiple refunds within order limit (ALLOW - Hard Negative)
"""
from __future__ import annotations

import json
import pickle
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.core.config import ROOT_DIR, get_settings
from backend.models.entities import (
    LedgerEntry,
    Merchant,
    RedLabelCandidate,
    RiskEvent,
    SupplierInvoice,
    User,
)
from backend.schemas.safety import (
    ScamMessageCheckRequest,
    VendorCheckRequest,
    VendorRiskActionRequest,
)
from backend.services.audit_service import write_audit_log
from backend.services.cfo_service import ACTIVE_PAYABLE_STATUSES, get_cfo_dashboard, pay_payable
from backend.services.refund_ml_engine import (
    get_refund_ml_bundle,
    score_refund_features,
)

URGENCY_KEYWORDS = (
    "gấp",
    "ngay",
    "15 phút",
    "30 phút",
    "2 giờ",
    "tạm khóa",
    "đang khóa",
    "bảo trì",
    "đối soát",
    "phong tỏa",
    "cưỡng chế",
    "stk mới",
    "tài khoản mới",
    "tài khoản cá nhân",
)

OFFICIAL_GOV_SUFFIXES = (".gov.vn", ".gdt.gov.vn")
OFFICIAL_FINANCE_DOMAINS = (
    "momo.vn",
    "mservice.com.vn",
    "vietcombank.com.vn",
    "techcombank.com",
    "techcombank.com.vn",
    "acb.com.vn",
    "bidv.com.vn",
    "vietinbank.vn",
    "mbbank.com.vn",
)
REMOTE_CONTROL_KEYWORDS = ("ultraviewer", "teamviewer", "anydesk", "cài app", "tải app", "tệp apk", ".apk")
SENSITIVE_ASK_KEYWORDS = ("otp", "mã xác thực", "mật khẩu", "sinh trắc học", "chụp cccd", "nhập pin")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def _strip_accents(text: str) -> str:
    if not text:
        return ""
    norm = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    cleaned = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return re.sub(r"[^A-Z0-9\s]", " ", cleaned.upper()).strip()


def _holder_similarity(a: str, b: str) -> float:
    tok_a = {t for t in _strip_accents(a).split() if len(t) >= 2}
    tok_b = {t for t in _strip_accents(b).split() if len(t) >= 2}
    if not tok_a or not tok_b:
        return 0.0
    inter = len(tok_a & tok_b)
    union = len(tok_a | tok_b)
    return inter / max(1, union)


def _vendor_name_matches(a: str, b: str) -> bool:
    na = _strip_accents(a)
    nb = _strip_accents(b)
    if not na or not nb:
        return False
    if na == nb or na in nb or nb in na:
        return True
    tok_a = {t for t in na.split() if len(t) >= 2}
    tok_b = {t for t in nb.split() if len(t) >= 2}
    return len(tok_a & tok_b) >= min(2, max(1, min(len(tok_a), len(tok_b))))


def _infer_billing_period(explicit_period: str, invoice_code: str, msg: str, linked_inv: Optional[SupplierInvoice]) -> str:
    if explicit_period.strip():
        return explicit_period.strip()
    if linked_inv is not None and getattr(linked_inv, "billing_period", ""):
        return str(linked_inv.billing_period).strip()
    combined = f"{invoice_code} {msg}"
    m_ym = re.search(r"(20\d{2}[-/]\d{2})", combined)
    if m_ym:
        return m_ym.group(1).replace("/", "-")
    m_month = re.search(r"(?:tháng|thang|\bt)\s*(\d{1,2})\b", combined.lower())
    if m_month:
        mo = int(m_month.group(1))
        if 1 <= mo <= 12:
            return f"2026-{mo:02d}"
    return ""


def _assess_tax_compliance_independently(
    payment_channel: str,
    amount: float,
    has_invoice_ref: bool,
) -> Tuple[str, str]:
    """Principle 2: Safe to pay != Eligible for Tax deduction under NĐ 68/2026."""
    if payment_channel == "cash" and amount >= 5_000_000.0:
        return (
            "cash_over_5m_warn",
            "Lưu ý Thuế (NĐ 68/2026): Giao dịch tiền mặt ≥ 5.000.000đ — dù an toàn, bạn cần thanh toán không dùng tiền mặt để đủ điều kiện chứng từ thuế!",
        )
    if not has_invoice_ref:
        return (
            "missing_doc",
            "Lưu ý Thuế: An toàn khi chuyển nhưng chưa gắn mã hóa đơn/chứng từ gốc — cần bổ sung chứng từ trước khi hạch toán Sổ Thuế.",
        )
    return (
        "tax_eligible",
        "Đủ điều kiện chứng từ ban đầu (không dùng tiền mặt & có mã hóa đơn đối chiếu).",
    )


def _serialize_risk_event(ev: RiskEvent) -> Dict[str, Any]:
    try:
        reasons = json.loads(ev.reasons_json or "[]")
    except ValueError:
        reasons = []
    try:
        context = json.loads(ev.context_json or "{}")
    except ValueError:
        context = {}
    return {
        "id": ev.id,
        "merchant_id": ev.merchant_id,
        "scenario": ev.scenario,
        "decision": ev.decision,
        "risk_score": float(ev.risk_score),
        "layer_triggered": ev.layer_triggered,
        "title": ev.title,
        "summary": ev.summary,
        "reasons": reasons,
        "context": context,
        "owner_feedback": ev.owner_feedback,
        "created_at": ev.created_at.isoformat() if ev.created_at else "",
    }


def _load_tax_threshold() -> float:
    cfg_path = get_settings().tax_config_path
    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return float(data.get("threshold", 1_000_000_000.0))
    except Exception:
        return 1_000_000_000.0


def _build_merchant_context_facts(db: Session, merchant: Merchant) -> Tuple[List[str], Dict[str, Any]]:
    cur_date = get_settings().today
    threshold = _load_tax_threshold()

    sales_rows = (
        db.query(LedgerEntry)
        .filter(
            LedgerEntry.merchant_id == merchant.id,
            LedgerEntry.direction == "in",
            LedgerEntry.flow_type == "sales_rev",
        )
        .all()
    )
    observed_total = sum(float(r.amount) for r in sales_rows)
    distinct_days = max(1, len({r.entry_date for r in sales_rows}))
    daily_avg = observed_total / distinct_days if sales_rows else float(merchant.avg_daily_revenue or 2_000_000.0)
    annualized_est = round(daily_avg * 365.0)

    pending_invoices = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.merchant_id == merchant.id,
            SupplierInvoice.status.in_(tuple(ACTIVE_PAYABLE_STATUSES)),
        )
        .all()
    )
    total_pending = sum(max(0.0, float(i.amount) - float(getattr(i, "paid_amount", 0.0) or 0.0)) for i in pending_invoices)
    pct_of_threshold = round(annualized_est / max(1.0, threshold) * 100.0, 1)

    facts: List[str] = []
    if annualized_est < threshold:
        facts.append(
            f"Đối chiếu Sổ CFO ({merchant.name}): Doanh thu ước tính năm {annualized_est:,.0f}đ "
            f"({pct_of_threshold}% ngưỡng {threshold:,.0f}đ theo NĐ 68 & NĐ 141/2026) — hiện ở diện miễn thuế GTGT/TNCN."
        )
    else:
        facts.append(
            f"Đối chiếu Sổ CFO ({merchant.name}): Doanh thu ước tính năm {annualized_est:,.0f}đ — kê khai qua eTax Mobile, cơ quan thuế không thu qua STK cá nhân."
        )

    facts.append(
        f"Công nợ thực tế tại quán: Đang có {len(pending_invoices)} hóa đơn chờ xử lý/trả (tổng {total_pending:,.0f}đ)."
    )
    facts.append(
        f"Cập nhật ngày {cur_date.isoformat()}: Không có lệnh cưỡng chế hay phí quyết toán ngoài hệ thống MoMo Đối Tác."
    )

    return facts, {
        "observed_sales_total": observed_total,
        "observed_days": distinct_days,
        "annualized_revenue_est": annualized_est,
        "tax_threshold": threshold,
        "pending_invoices_count": len(pending_invoices),
        "pending_invoices_total": total_pending,
    }


# ==============================================================================
# SCENARIOS #1 - #7: B2B INVOICE DUPLICATES, PARTIALS, BANK SWITCHES & OVERBILLING
# ==============================================================================
def evaluate_vendor_payment(
    db: Session,
    merchant: Merchant,
    user: User,
    payload: VendorCheckRequest,
) -> Dict[str, Any]:
    cur_date = get_settings().today
    acct = payload.account_number.strip()
    holder = payload.account_holder.strip()
    supplier = payload.supplier_name.strip()
    inv_code = payload.invoice_code.strip()
    req_amt = float(payload.amount)
    msg_lower = (payload.request_message or "").lower()

    # Load all invoices of this merchant for invoice matching (#1, #2, #3, #4, #7)
    all_invoices = db.query(SupplierInvoice).filter(SupplierInvoice.merchant_id == merchant.id).all()
    linked_inv: Optional[SupplierInvoice] = None
    if payload.invoice_id is not None:
        linked_inv = next((i for i in all_invoices if i.id == int(payload.invoice_id)), None)
    if linked_inv is None and inv_code:
        linked_inv = next((i for i in all_invoices if i.invoice_code.strip().upper() == inv_code.upper()), None)

    tax_doc_status, tax_note = _assess_tax_compliance_independently(
        payload.payment_channel,
        req_amt,
        has_invoice_ref=bool(linked_inv is not None or inv_code),
    )

    # 0. Layer 1 Global Red Label across MoMo network
    red = db.query(RedLabelCandidate).filter(RedLabelCandidate.account_number == acct).first()
    if red is not None and red.status == "approved":
        reasons = [
            f"STK {acct} đã bị gắn Nhãn Đỏ toàn mạng MoMo ({red.impersonated_supplier}).",
            f"Lý do xác minh từ MoMo Ops: {red.reason}",
        ]
        ev = RiskEvent(
            merchant_id=merchant.id,
            scenario="b2b_impersonation",
            decision="HOLD",
            risk_score=100.0,
            layer_triggered="rule_l1",
            title=f"Chặn khẩn STK Nhãn Đỏ: {acct}",
            summary="Tài khoản đích nằm trong danh sách đen toàn hệ sinh thái MoMo.",
            reasons_json=json.dumps(reasons, ensure_ascii=False),
            context_json=json.dumps(
                {
                    "scenario_code": "red_label_blocked",
                    "invoice_id": linked_inv.id if linked_inv else payload.invoice_id,
                    "invoice_code": inv_code or (linked_inv.invoice_code if linked_inv else ""),
                    "supplier_name": supplier,
                    "account_number": acct,
                    "account_holder": holder,
                    "bank_name": payload.bank_name,
                    "amount": req_amt,
                    "payment_channel": payload.payment_channel,
                    "tax_doc_status": tax_doc_status,
                    "blind_spot_alert": False,
                },
                ensure_ascii=False,
            ),
            created_by_user_id=user.id,
        )
        db.add(ev)
        db.commit()
        db.refresh(ev)
        write_audit_log(db, user.email, user.role, "B2B_HOLD_RED_LABEL", "/api/v1/shield/vendor-check", 200, merchant.id, acct)
        return {
            **_serialize_risk_event(ev),
            "scenario_code": "red_label_blocked",
            "pause_seconds": 15,
            "blind_spot_alert": False,
            "network_label": "Nhãn Đỏ MoMo",
            "tax_doc_status": tax_doc_status,
            "tax_compliance_note": tax_note,
            "vendor_memory": {"known_vendor": True, "trusted_accounts": [], "trusted_holders": []},
            "can_report_red_label": False,
            "can_reject_duplicate": False,
            "can_pay_confirmed_only": False,
            "can_confirm_new_obligation": False,
            "can_verify_and_pay": False,
        }

    # Build Private Vendor Memory from verified LedgerEntry + SupplierInvoice
    verified_rows = (
        db.query(LedgerEntry)
        .filter(
            LedgerEntry.merchant_id == merchant.id,
            LedgerEntry.direction == "out",
            LedgerEntry.is_verified_vendor.is_(True),
        )
        .all()
    )

    trusted_accounts: List[str] = []
    trusted_holders: List[str] = []
    acct_payouts: Dict[str, List[float]] = {}
    past_amounts: List[float] = []

    for r in verified_rows:
        if _vendor_name_matches(supplier, r.counterparty):
            if r.account_number:
                if r.account_number not in trusted_accounts:
                    trusted_accounts.append(r.account_number)
                acct_payouts.setdefault(r.account_number, []).append(float(r.amount))
            if r.account_holder and r.account_holder not in trusted_holders:
                trusted_holders.append(r.account_holder)
            past_amounts.append(float(r.amount))

    for inv in all_invoices:
        if _vendor_name_matches(supplier, inv.supplier_name) and inv.account_number:
            if (linked_inv is None or inv.id != linked_inv.id) or inv.account_number == acct:
                if inv.account_number not in trusted_accounts:
                    trusted_accounts.append(inv.account_number)
                if inv.account_holder and inv.account_holder not in trusted_holders:
                    trusted_holders.append(inv.account_holder)

    known_vendor = len(trusted_accounts) > 0
    avg_amt = sum(past_amounts) / len(past_amounts) if past_amounts else req_amt
    urgency_hits = [kw for kw in URGENCY_KEYWORDS if kw in msg_lower]
    personal_acct_claim = any(k in msg_lower for k in ("cá nhân", "kế toán mới", "đang khóa", "bảo trì"))
    req_period = _infer_billing_period(payload.billing_period, inv_code, payload.request_message, linked_inv)

    # Defaults for decision payload
    decision = "ALLOW"
    score = 8.0
    layer = "rule_l1"
    pause_seconds = 0
    blind_spot_alert = False
    scenario_code = "trusted_verified_stk"
    reasons: List[str] = []
    matched_prior: Optional[Dict[str, Any]] = None
    avoided_dup_amt = 0.0
    confirmed_amt = req_amt
    disputed_amt = 0.0
    can_report_red = False
    can_reject_dup = False
    can_pay_confirmed = False
    can_confirm_new = False
    can_verify_pay = True
    title = ""
    summary = ""

    # --------------------------------------------------------------------------
    # SCENARIO #1: Exact duplicate payment on an already-PAID invoice
    # --------------------------------------------------------------------------
    exact_paid_inv = None
    if linked_inv is not None and linked_inv.status == "paid":
        exact_paid_inv = linked_inv
    elif inv_code:
        exact_paid_inv = next(
            (i for i in all_invoices if i.status == "paid" and i.invoice_code.strip().upper() == inv_code.upper()),
            None,
        )

    if exact_paid_inv is not None:
        decision = "HOLD"
        score = 99.0
        layer = "rule_l1"
        scenario_code = "scenario_1_exact_duplicate_paid"
        avoided_dup_amt = req_amt
        can_reject_dup = True
        can_verify_pay = False
        matched_prior = {
            "invoice_id": exact_paid_inv.id,
            "invoice_code": exact_paid_inv.invoice_code,
            "supplier_name": exact_paid_inv.supplier_name,
            "amount": float(exact_paid_inv.amount),
            "paid_date": exact_paid_inv.paid_date,
            "billing_period": getattr(exact_paid_inv, "billing_period", ""),
        }
        reasons = [
            f"Hóa đơn {exact_paid_inv.invoice_code} ({exact_paid_inv.supplier_name}) đã ĐƯỢC THANH TOÁN {float(exact_paid_inv.amount):,.0f}đ ngày {exact_paid_inv.paid_date}.",
            "Chặn yêu cầu trả trùng: Không trừ tiền ví lần 2 và không tạo nghĩa vụ chi trùng trên sổ.",
        ]
        title = f"KỊCH BẢN #1 — CHẶN TRẢ TRÙNG: Hóa đơn {exact_paid_inv.invoice_code} đã trả!"
        summary = f"Tránh thất thoát trả trùng {req_amt:,.0f}đ dựa trên bằng chứng giao dịch ngày {exact_paid_inv.paid_date}."

    # --------------------------------------------------------------------------
    # SCENARIO #7: Requested amount exceeds confirmed unpaid invoice balance
    # --------------------------------------------------------------------------
    elif linked_inv is not None and linked_inv.status in ACTIVE_PAYABLE_STATUSES:
        paid_so_far = float(getattr(linked_inv, "paid_amount", 0.0) or 0.0)
        rem_confirmed = max(0.0, float(linked_inv.amount) - paid_so_far)

        if req_amt > rem_confirmed * 1.001 + 1.0:
            excess = round(req_amt - rem_confirmed, 2)
            linked_inv.disputed_amount = excess
            decision = "CAUTION"
            score = 72.0
            layer = "hybrid"
            scenario_code = "scenario_7_over_invoiced_dispute"
            confirmed_amt = rem_confirmed
            disputed_amt = excess
            can_pay_confirmed = True
            can_verify_pay = False
            reasons = [
                f"Đơn xác nhận còn phải trả trên CFO là {rem_confirmed:,.0f}đ ({linked_inv.invoice_code}), nhưng yêu cầu đòi {req_amt:,.0f}đ (vượt {excess:,.0f}đ).",
                "Hệ thống tách riêng phần đã xác nhận và phần đang tranh chấp, chưa ghi tăng nghĩa vụ nếu chưa có chứng từ bổ sung.",
            ]
            title = f"KỊCH BẢN #7 — ĐÒI VƯỢT GIÁ TRỊ XÁC NHẬN (+{excess:,.0f}đ)"
            summary = f"Xác nhận {rem_confirmed:,.0f}đ · Đang tranh chấp/chờ giải trình {excess:,.0f}đ."

    # --------------------------------------------------------------------------
    # SCENARIO #2 (Fuzzy Duplicate) vs #4 (Recurring New Period) & Account Checks
    # --------------------------------------------------------------------------
    if not title:
        # Check for recent paid invoice of SAME supplier with SIMILAR amount (±3%)
        fuzzy_match: Optional[SupplierInvoice] = None
        for p in all_invoices:
            if p.status != "paid" or (linked_inv is not None and p.id == linked_inv.id):
                continue
            if _vendor_name_matches(supplier, p.supplier_name):
                p_amt = float(p.amount)
                if abs(p_amt - req_amt) <= max(50_000.0, p_amt * 0.03):
                    fuzzy_match = p
                    break

        prior_period = getattr(fuzzy_match, "billing_period", "") if fuzzy_match else ""
        is_distinct_new_period = bool(fuzzy_match and req_period and prior_period and req_period != prior_period)

        # Look at days since fuzzy_match paid
        days_since_paid = 999
        if fuzzy_match and fuzzy_match.paid_date:
            try:
                days_since_paid = max(0, (cur_date - datetime.strptime(fuzzy_match.paid_date, "%Y-%m-%d").date()).days)
            except ValueError:
                days_since_paid = 999

        if acct in trusted_accounts:
            # Check JPMorgan Trust-Building pattern (1 small prior test payout, now >= 3x spike)
            acct_hist = acct_payouts.get(acct, [])
            if len(acct_hist) == 1 and req_amt > max(acct_hist) * 3.0:
                decision = "CAUTION"
                score = 58.0
                layer = "hybrid"
                scenario_code = "trust_building_spike"
                reasons = [
                    f"STK {acct} mới chỉ phát sinh 1 giao dịch thử nhỏ ({acct_hist[0]:,.0f}đ) trước đó.",
                    f"Lần này yêu cầu chuyển {req_amt:,.0f}đ (gấp {req_amt / acct_hist[0]:.1f}x) — cảnh giác bẫy nuôi lòng tin trước khi chuyển lớn.",
                ]
                title = f"Cảnh báo tăng vọt trên STK mới: {supplier}"
                summary = "STK mới có 1 lần giao dịch nhỏ — nên xác minh lại trước khi chuyển khoản lớn."
            elif linked_inv is None and fuzzy_match is not None and not is_distinct_new_period and days_since_paid <= 10:
                # SCENARIO #2: Fuzzy duplicate disguised with new code/wording within 10 days (same/missing period)
                decision = "CAUTION"
                score = 68.0
                layer = "hybrid"
                scenario_code = "scenario_2_fuzzy_duplicate"
                avoided_dup_amt = req_amt
                can_reject_dup = True
                can_confirm_new = True
                can_verify_pay = False
                matched_prior = {
                    "invoice_id": fuzzy_match.id,
                    "invoice_code": fuzzy_match.invoice_code,
                    "supplier_name": fuzzy_match.supplier_name,
                    "amount": float(fuzzy_match.amount),
                    "paid_date": fuzzy_match.paid_date,
                    "billing_period": prior_period,
                }
                reasons = [
                    f"Phát hiện tương đồng cao: Hóa đơn mới ({inv_code or 'Chưa mã'}) cùng NCC '{fuzzy_match.supplier_name}' và đúng số tiền {req_amt:,.0f}đ đã trả ở {fuzzy_match.invoice_code} cách đây {days_since_paid} ngày.",
                    "Chưa đưa thành nghĩa vụ mới trong CFO cho tới khi xác nhận đây là đợt nhập hàng mới hay bị gửi trùng hóa đơn.",
                ]
                title = f"KỊCH BẢN #2 — NGHI CHE HÓA ĐƠN TRÙNG ({fuzzy_match.invoice_code})"
                summary = "Cảnh báo trùng mờ cùng số tiền trong vòng 10 ngày — cần xác minh trước khi trả."
            elif is_distinct_new_period:
                # SCENARIO #4: Legitimate recurring bill in a new billing period (Hard Negative!)
                decision = "ALLOW"
                score = 12.0
                layer = "hybrid"
                scenario_code = "scenario_4_valid_recurring"
                reasons = [
                    f"Kỳ thanh toán mới ({req_period}) khác với kỳ đã trả ({prior_period} · {fuzzy_match.invoice_code}).",
                    f"STK {acct} trùng khớp Hồ sơ NCC đã xác thực — đây là khoản chi định kỳ hợp lệ, KHÔNG chặn nhầm.",
                ]
                title = f"KỊCH BẢN #4 — CHI ĐỊNH KỲ HỢP LỆ (Kỳ {req_period})"
                summary = "Phân biệt đúng kỳ thanh toán khác nhau — ghi nhận bình thường vào CFO & dự báo."
            elif linked_inv is not None and (float(getattr(linked_inv, "paid_amount", 0.0) or 0.0) > 0 or req_amt < float(linked_inv.amount) - 1.0):
                # SCENARIO #3: Valid partial installment payment on an active invoice!
                paid_so_far = float(getattr(linked_inv, "paid_amount", 0.0) or 0.0)
                rem_after = max(0.0, float(linked_inv.amount) - paid_so_far - req_amt)
                decision = "ALLOW"
                score = 10.0
                layer = "rule_l1"
                scenario_code = "scenario_3_valid_partial_installment"
                reasons = [
                    f"Thanh toán theo đợt cho cùng hóa đơn {linked_inv.invoice_code}: Tổng {float(linked_inv.amount):,.0f}đ, đã trả {paid_so_far:,.0f}đ, đợt này {req_amt:,.0f}đ (còn {rem_after:,.0f}đ).",
                    f"STK {acct} khớp Hồ sơ NCC quen — cho phép thanh toán gắn chung 1 hóa đơn.",
                ]
                title = f"KỊCH BẢN #3 — THANH TOÁN ĐỢT HỢP LỆ ({linked_inv.invoice_code})"
                summary = f"Gắn chung hóa đơn gốc, trừ ví {req_amt:,.0f}đ và cập nhật công nợ còn lại."
            elif req_amt > avg_amt * 2.5 and len(past_amounts) >= 2:
                decision = "CAUTION"
                score = 46.0
                layer = "hybrid"
                scenario_code = "amount_spike_verified_stk"
                reasons = [
                    f"STK {acct} đúng với Hồ sơ NCC quen ({supplier}).",
                    f"Số tiền {req_amt:,.0f}đ cao gấp {req_amt / avg_amt:.1f}x mức chi trung bình ({avg_amt:,.0f}đ).",
                ]
                title = f"Kiểm tra giá trị đơn tăng cao: {supplier}"
                summary = "STK quen nhưng số tiền tăng mạnh so với trung bình lịch sử."
            else:
                reasons = [
                    f"STK {acct} trùng khớp 100% với Hồ sơ NCC đã xác thực ({supplier}).",
                    f"Đã đối chiếu {len(past_amounts)} giao dịch hợp lệ trước đó.",
                ]
                title = f"An toàn: Đúng STK quen của {supplier}"
                summary = "Cho phép thanh toán ngay qua CFO."

        elif known_vendor:
            sim = max((_holder_similarity(holder, h) for h in trusted_holders), default=0.0)
            if sim >= 0.65 and not urgency_hits and not personal_acct_claim:
                # SCENARIO #6: Valid supplier bank switch keeping legal entity (Hard Negative!)
                decision = "CAUTION"
                score = 42.0
                layer = "hybrid"
                scenario_code = "scenario_6_valid_bank_switch"
                reasons = [
                    f"NCC {supplier} báo sang STK mới ({acct}) chưa có trong lịch sử.",
                    f"Tuy nhiên Tên chủ TK '{holder}' khớp pháp nhân quen ({', '.join(trusted_holders[:2])}) và KHÔNG có lời hối thúc đáng ngờ.",
                    "Cần xác minh qua liên hệ cũ rồi bấm 'Xác minh & Thanh toán' — hệ thống sẽ cập nhật hồ sơ và ghi sổ đúng 1 lần.",
                ]
                title = f"KỊCH BẢN #6 — ĐỔI NGÂN HÀNG CÙNG PHÁP NHÂN ({supplier})"
                summary = "Yêu cầu xác minh ban đầu; tránh chặn oan nếu là đổi ngân hàng thật."
            else:
                # SCENARIO #5: Impersonation Account Switch! (Principle 1: hold invoice, keep in CFO forecast!)
                decision = "HOLD"
                score = min(98.0, 88.0 + len(urgency_hits) * 3.0)
                layer = "hybrid"
                pause_seconds = 15
                blind_spot_alert = red is None
                scenario_code = "scenario_5_b2b_impersonation"
                can_report_red = True
                if linked_inv is not None and linked_inv.status in ("pending", "partial"):
                    linked_inv.status = "on_hold_verification"
                reasons = [
                    f"LỆCH HỒ SƠ NCC: {supplier} luôn dùng {', '.join(trusted_accounts)} nhưng yêu cầu mới trỏ sang '{acct}' ({holder or 'Không rõ'}).",
                    "Nguyên tắc dòng tiền: Tạm giữ xác minh nhưng VẪN GIỮ KHOẢN NỢ trong dự báo 14 ngày, chưa ghi là đã thanh toán.",
                ]
                if urgency_hits:
                    reasons.append(f"Tin nhắn có dấu hiệu ép chuyển gấp ({', '.join(urgency_hits[:3])}).")
                title = f"KỊCH BẢN #5 — NGHI GIẢ NCC ĐỔI STK ({supplier})!"
                summary = "Tạm dừng 15s xác minh qua số liên hệ cũ; giữ nguyên nghĩa vụ trả trên CFO."
        else:
            if len(urgency_hits) >= 2 or personal_acct_claim:
                decision = "HOLD"
                score = 84.0
                layer = "text_l3"
                pause_seconds = 15
                scenario_code = "new_vendor_urgent_scam"
                can_report_red = True
                reasons = [
                    f"Đối tác mới '{supplier}' chưa có lịch sử giao dịch tại quán.",
                    f"Tin nhắn thúc ép chuyển tiền bất thường ({', '.join(urgency_hits[:3])}).",
                ]
                title = "DIGITAL PAUSE 15s: Đối tác mới kèm tin nhắn thúc ép"
                summary = "Tạm dừng vì ngôn ngữ ép chuyển tiền bất thường."
            else:
                decision = "CAUTION"
                score = 35.0
                layer = "hybrid"
                scenario_code = "new_vendor_first_time"
                reasons = [
                    f"Lần đầu giao dịch với '{supplier}' (STK {acct}) — chưa có dữ liệu lịch sử.",
                    "Đối chiếu chứng từ & tên chủ tài khoản trước khi xác nhận.",
                ]
                title = f"Lưu ý đối tác mới: {supplier}"
                summary = "Giao dịch lần đầu, chưa phát hiện chỉ báo giả mạo."

    ev = RiskEvent(
        merchant_id=merchant.id,
        scenario="b2b_impersonation",
        decision=decision,
        risk_score=float(score),
        layer_triggered=layer,
        title=title,
        summary=summary,
        reasons_json=json.dumps(reasons, ensure_ascii=False),
        context_json=json.dumps(
            {
                "scenario_code": scenario_code,
                "invoice_id": linked_inv.id if linked_inv else payload.invoice_id,
                "invoice_code": inv_code or (linked_inv.invoice_code if linked_inv else ""),
                "billing_period": req_period,
                "supplier_name": supplier,
                "account_number": acct,
                "account_holder": holder,
                "bank_name": payload.bank_name,
                "amount": req_amt,
                "confirmed_amount": confirmed_amt,
                "disputed_amount": disputed_amt,
                "avoided_duplicate_amount": avoided_dup_amt,
                "matched_prior_invoice": matched_prior,
                "payment_channel": payload.payment_channel,
                "tax_doc_status": tax_doc_status,
                "tax_compliance_note": tax_note,
                "blind_spot_alert": blind_spot_alert,
                "trusted_accounts": trusted_accounts,
            },
            ensure_ascii=False,
        ),
        created_by_user_id=user.id,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)

    write_audit_log(
        db,
        user.email,
        user.role,
        f"B2B_CHECK_{decision}",
        "/api/v1/shield/vendor-check",
        200,
        merchant.id,
        f"{scenario_code}: {supplier} -> {acct} ({score:.0f}/100)",
    )

    network_label = "Nhãn Xanh trên mạng MoMo (Chưa bị tố cáo)" if red is None else f"Đang chờ Admin duyệt ({red.status})"
    return {
        **_serialize_risk_event(ev),
        "scenario_code": scenario_code,
        "pause_seconds": pause_seconds,
        "blind_spot_alert": blind_spot_alert,
        "network_label": network_label,
        "confirmed_amount": confirmed_amt,
        "disputed_amount": disputed_amt,
        "avoided_duplicate_amount": avoided_dup_amt,
        "matched_prior_invoice": matched_prior,
        "tax_doc_status": tax_doc_status,
        "tax_compliance_note": tax_note,
        "vendor_memory": {
            "known_vendor": known_vendor,
            "trusted_accounts": trusted_accounts,
            "trusted_holders": trusted_holders,
        },
        "can_report_red_label": can_report_red,
        "can_reject_duplicate": can_reject_dup,
        "can_pay_confirmed_only": can_pay_confirmed,
        "can_confirm_new_obligation": can_confirm_new,
        "can_verify_and_pay": can_verify_pay,
    }


def screen_new_payable(
    db: Session,
    merchant: Merchant,
    user: User,
    inv: SupplierInvoice,
) -> Optional[Dict[str, Any]]:
    """Auto-screen a newly created CFO payable and push high-risk/unverified items to Safety Inbox."""
    cur_date = get_settings().today
    acct = (inv.account_number or "").strip()
    holder = (inv.account_holder or "").strip()
    supplier = (inv.supplier_name or "").strip()
    inv_code = (inv.invoice_code or "").strip()
    req_amt = float(inv.amount or 0.0)
    req_period = (getattr(inv, "billing_period", "") or "").strip()

    all_invoices = (
        db.query(SupplierInvoice)
        .filter(SupplierInvoice.merchant_id == merchant.id, SupplierInvoice.id != inv.id)
        .all()
    )

    decision: Optional[str] = None
    score = 0.0
    sc = ""
    title = ""
    summary = ""
    reasons: List[str] = []
    matched_prior: Optional[Dict[str, Any]] = None
    trusted_accounts: List[str] = []
    trusted_holders: List[str] = []

    # 1. Layer 1 Red Label
    if acct:
        red = db.query(RedLabelCandidate).filter(RedLabelCandidate.account_number == acct).first()
        if red is not None and red.status == "approved":
            inv.status = "on_hold_verification"
            decision = "HOLD"
            score = 100.0
            sc = "red_label_blocked"
            title = f"Chặn tài khoản cảnh báo lừa đảo: {acct}"
            summary = f"Khoản phải trả mới cho {supplier} ({req_amt:,.0f}đ) đang trỏ tới tài khoản bị chặn trên MoMo."
            reasons = [f"STK {acct} đã bị gắn Nhãn Đỏ toàn mạng MoMo ({red.reason})."]

    # 2. Exact duplicate of a paid invoice
    if decision is None and inv_code:
        exact_paid = next(
            (i for i in all_invoices if i.status == "paid" and i.invoice_code.strip().upper() == inv_code.upper()),
            None,
        )
        if exact_paid is not None:
            inv.status = "on_hold_verification"
            decision = "HOLD"
            score = 99.0
            sc = "scenario_1_exact_duplicate_paid"
            title = f"Nghi trùng hóa đơn đã thanh toán ({exact_paid.invoice_code})"
            summary = f"Mã {exact_paid.invoice_code} của {exact_paid.supplier_name} đã trả ngày {exact_paid.paid_date}."
            reasons = [summary]
            matched_prior = {
                "invoice_id": exact_paid.id,
                "invoice_code": exact_paid.invoice_code,
                "supplier_name": exact_paid.supplier_name,
                "amount": float(exact_paid.amount),
                "paid_date": exact_paid.paid_date,
                "billing_period": getattr(exact_paid, "billing_period", ""),
            }

    # 3. Build Vendor Memory from verified LedgerEntry + prior SupplierInvoice
    verified_rows = (
        db.query(LedgerEntry)
        .filter(
            LedgerEntry.merchant_id == merchant.id,
            LedgerEntry.direction == "out",
            LedgerEntry.is_verified_vendor.is_(True),
        )
        .all()
    )
    past_amounts: List[float] = []
    latest_trusted_acct = ""
    latest_trusted_holder = ""
    latest_trusted_bank = ""

    for r in verified_rows:
        if _vendor_name_matches(supplier, r.counterparty):
            if r.account_number and r.account_number not in trusted_accounts:
                trusted_accounts.append(r.account_number)
                latest_trusted_acct = r.account_number
            if r.account_holder and r.account_holder not in trusted_holders:
                trusted_holders.append(r.account_holder)
                latest_trusted_holder = r.account_holder
            past_amounts.append(float(r.amount))

    for p in all_invoices:
        if _vendor_name_matches(supplier, p.supplier_name) and p.account_number:
            if p.account_number not in trusted_accounts:
                trusted_accounts.append(p.account_number)
                if not latest_trusted_acct:
                    latest_trusted_acct = p.account_number
            if p.account_holder and p.account_holder not in trusted_holders:
                trusted_holders.append(p.account_holder)
                if not latest_trusted_holder:
                    latest_trusted_holder = p.account_holder
            if not latest_trusted_bank and p.bank_name:
                latest_trusted_bank = p.bank_name

    known_vendor = len(trusted_accounts) > 0
    avg_amt = sum(past_amounts) / len(past_amounts) if past_amounts else req_amt

    # Auto-fill known vendor account when owner omitted account on quick-add form
    if known_vendor and not acct and latest_trusted_acct:
        inv.account_number = latest_trusted_acct
        acct = latest_trusted_acct
        if latest_trusted_holder:
            inv.account_holder = latest_trusted_holder
            holder = latest_trusted_holder
        if latest_trusted_bank and not inv.bank_name:
            inv.bank_name = latest_trusted_bank

    # 4. Fuzzy duplicate / Bank switch / High-value new payable checks
    if decision is None:
        fuzzy_match = None
        for p in all_invoices:
            if p.status != "paid":
                continue
            if _vendor_name_matches(supplier, p.supplier_name):
                p_amt = float(p.amount)
                if abs(p_amt - req_amt) <= max(50_000.0, p_amt * 0.03):
                    fuzzy_match = p
                    break
        prior_period = getattr(fuzzy_match, "billing_period", "") if fuzzy_match else ""
        is_distinct_new_period = bool(fuzzy_match and req_period and prior_period and req_period != prior_period)
        days_since_paid = 999
        if fuzzy_match and fuzzy_match.paid_date:
            try:
                days_since_paid = max(0, (cur_date - datetime.strptime(fuzzy_match.paid_date, "%Y-%m-%d").date()).days)
            except ValueError:
                days_since_paid = 999

        if known_vendor and acct and acct in trusted_accounts:
            if fuzzy_match is not None and not is_distinct_new_period and days_since_paid <= 10:
                decision = "CAUTION"
                score = 68.0
                sc = "scenario_2_fuzzy_duplicate"
                title = f"Nghi trùng khoản đã trả ({fuzzy_match.invoice_code})"
                summary = f"Khoản mới {req_amt:,.0f}đ giống hóa đơn {fuzzy_match.invoice_code} đã trả cách đây {days_since_paid} ngày."
                reasons = [summary]
                matched_prior = {
                    "invoice_id": fuzzy_match.id,
                    "invoice_code": fuzzy_match.invoice_code,
                    "supplier_name": fuzzy_match.supplier_name,
                    "amount": float(fuzzy_match.amount),
                    "paid_date": fuzzy_match.paid_date,
                    "billing_period": prior_period,
                }
            elif req_amt > max(20_000_000.0, avg_amt * 2.5):
                decision = "CAUTION"
                score = 52.0
                sc = "amount_spike_verified_stk"
                title = f"Khoản phải trả giá trị lớn: {supplier}"
                summary = f"Khoản chi {req_amt:,.0f}đ cao bất thường so với lịch sử của {supplier}."
                reasons = [summary]
        elif known_vendor and acct:
            sim = max((_holder_similarity(holder, h) for h in trusted_holders), default=0.0)
            if sim >= 0.65:
                decision = "CAUTION"
                score = 45.0
                sc = "scenario_6_valid_bank_switch"
                title = f"Nhà cung cấp đổi tài khoản ngân hàng: {supplier}"
                summary = f"Số tài khoản {acct} khác lịch sử quen nhưng trùng tên đơn vị."
                reasons = [summary]
            else:
                inv.status = "on_hold_verification"
                decision = "HOLD"
                score = 90.0
                sc = "scenario_5_b2b_impersonation"
                title = f"Người nhận đã thay đổi: {supplier}"
                summary = f"Khoản trả {req_amt:,.0f}đ trỏ sang tài khoản lạ {acct}, giữ lại chờ xác minh."
                reasons = [summary]
        elif req_amt >= 10_000_000.0 or not acct:
            decision = "CAUTION"
            score = 48.0 if req_amt >= 10_000_000.0 else 36.0
            sc = "new_payable_needs_verification"
            missing_txt = "chưa có số tài khoản nhận" if not acct else f"lần đầu giao dịch ({acct})"
            title = f"Khoản phải trả mới cần xác minh: {supplier}"
            summary = f"Khoản trả {req_amt:,.0f}đ mới tạo trên Dòng tiền ({missing_txt})."
            reasons = [
                summary,
                "Kiểm tra đúng người nhận và chứng từ trước khi chuyển tiền.",
            ]

    if decision is None:
        return None

    ev = RiskEvent(
        merchant_id=merchant.id,
        scenario="b2b_impersonation",
        decision=decision,
        risk_score=score,
        layer_triggered="rule_l1",
        title=title,
        summary=summary,
        reasons_json=json.dumps(reasons, ensure_ascii=False),
        context_json=json.dumps(
            {
                "scenario_code": sc,
                "invoice_id": inv.id,
                "invoice_code": inv.invoice_code,
                "billing_period": req_period,
                "supplier_name": supplier,
                "account_number": acct,
                "account_holder": holder,
                "bank_name": (inv.bank_name or "").strip(),
                "amount": req_amt,
                "avoided_duplicate_amount": req_amt if sc in ("scenario_1_exact_duplicate_paid", "scenario_2_fuzzy_duplicate") else 0.0,
                "matched_prior_invoice": matched_prior,
                "missing_account": not bool(acct),
                "is_high_value": req_amt >= 20_000_000.0,
                "trusted_accounts": trusted_accounts,
                "trusted_holders": trusted_holders,
            },
            ensure_ascii=False,
        ),
        created_by_user_id=user.id,
    )
    db.add(ev)
    db.flush()
    return {
        "flagged": True,
        "event_id": ev.id,
        "decision": decision,
        "scenario_code": sc,
        "title": title,
    }


def resolve_vendor_risk_action(
    db: Session,
    merchant: Merchant,
    user: User,
    payload: VendorRiskActionRequest,
) -> Dict[str, Any]:
    ev = (
        db.query(RiskEvent)
        .filter(RiskEvent.id == payload.risk_event_id, RiskEvent.merchant_id == merchant.id)
        .first()
    )
    if ev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy sự kiện kiểm tra rủi ro.")

    ctx = json.loads(ev.context_json or "{}")
    acct = str(ctx.get("account_number", "")).strip()
    holder = str(ctx.get("account_holder", "")).strip()
    supplier = str(ctx.get("supplier_name", "")).strip()
    invoice_id = ctx.get("invoice_id")
    req_amt = float(ctx.get("amount") or 0.0)
    pay_ch = str(ctx.get("payment_channel") or "bank_transfer")
    now_str = _now_iso()

    if payload.action == "report_red_label":
        if not acct:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Thiếu STK để báo cáo lên MoMo Ops.")
        ev.owner_feedback = "confirmed_fraud"
        cand = db.query(RedLabelCandidate).filter(RedLabelCandidate.account_number == acct).first()
        if cand is None:
            cand = RedLabelCandidate(
                account_number=acct,
                account_holder=holder or "CHUA RO",
                impersonated_supplier=supplier or "NCC / Cơ quan Thuế",
                reported_merchant_id=merchant.id,
                risk_score=float(ev.risk_score),
                reason=f"Báo cáo từ {merchant.name}: {ev.summary}",
                status="pending",
                created_at=now_str,
                updated_at=now_str,
            )
            db.add(cand)
        elif cand.status != "approved":
            cand.status = "pending"
            cand.risk_score = max(float(cand.risk_score), float(ev.risk_score))
            cand.updated_at = now_str

        merchant.transparency_score = min(100.0, float(merchant.transparency_score or 80.0) + 1.0)
        db.commit()

        msg = f"Đã đẩy STK {acct} lên Hàng đợi Nhãn Đỏ của Admin MoMo (vẫn giữ nguyên khoản nợ trên CFO chờ STK chuẩn)!"
        write_audit_log(db, user.email, user.role, "REPORT_RED_LABEL", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        return {
            "ok": True,
            "action": "report_red_label",
            "message": msg,
            "red_label_status": cand.status,
            "dashboard": get_cfo_dashboard(db, merchant),
        }

    def _build_receipt(inv_obj: SupplierInvoice, p_res: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "invoice_id": inv_obj.id,
            "invoice_code": inv_obj.invoice_code,
            "supplier_name": inv_obj.supplier_name,
            "account_number": inv_obj.account_number,
            "bank_name": inv_obj.bank_name,
            "account_holder": inv_obj.account_holder,
            "paid_now": p_res["paid_now"],
            "remaining_after": p_res["remaining_after"],
            "tax_doc_status": p_res["tax_doc_status"],
            "method_used": p_res["method_used"],
        }

    if payload.action == "hold_for_verification":
        if invoice_id:
            inv = (
                db.query(SupplierInvoice)
                .filter(SupplierInvoice.id == int(invoice_id), SupplierInvoice.merchant_id == merchant.id)
                .first()
            )
            if inv is not None and inv.status in ("pending", "partial"):
                inv.status = "on_hold_verification"
        ev.owner_feedback = "pending"
        db.commit()
        msg = "Đã giữ lại khoản phải trả chờ xác minh. Tiền chưa chuyển."
        write_audit_log(db, user.email, user.role, "HOLD_FOR_VERIFICATION", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        return {
            "ok": True,
            "action": "hold_for_verification",
            "message": msg,
            "dashboard": get_cfo_dashboard(db, merchant),
        }

    if payload.action == "reject_duplicate":
        ev.owner_feedback = "confirmed_fraud"
        if invoice_id:
            inv = (
                db.query(SupplierInvoice)
                .filter(SupplierInvoice.id == int(invoice_id), SupplierInvoice.merchant_id == merchant.id)
                .first()
            )
            if inv is not None and inv.status != "paid":
                inv.status = "duplicate_rejected"
        merchant.transparency_score = min(100.0, float(merchant.transparency_score or 80.0) + 1.0)
        db.commit()
        msg = f"Đã chặn & từ chối yêu cầu trùng lặp ({req_amt:,.0f}đ) — bảo toàn số dư & sổ thuế!"
        write_audit_log(db, user.email, user.role, "REJECT_DUPLICATE_INVOICE", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        return {
            "ok": True,
            "action": "reject_duplicate",
            "avoided_amount": req_amt,
            "message": msg,
            "dashboard": get_cfo_dashboard(db, merchant),
        }

    if payload.action == "pay_confirmed_only":
        if not invoice_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Thiếu hóa đơn CFO liên kết.")
        inv = (
            db.query(SupplierInvoice)
            .filter(SupplierInvoice.id == int(invoice_id), SupplierInvoice.merchant_id == merchant.id)
            .first()
        )
        if inv is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hóa đơn CFO.")
        ev.owner_feedback = "resolved"
        if inv.status == "on_hold_verification":
            inv.status = "pending"
        rem_confirmed = max(0.0, float(inv.amount) - float(getattr(inv, "paid_amount", 0.0) or 0.0))
        idem = payload.idempotency_key or f"shield-confirmed-{ev.id}-{inv.id}"
        pay_res = pay_payable(
            db,
            merchant,
            user,
            inv.id,
            idempotency_key=idem,
            pay_amount=rem_confirmed,
            payment_channel=pay_ch,
        )
        msg = f"Đã thanh toán đúng phần xác nhận {rem_confirmed:,.0f}đ; phần chênh lệch tranh chấp vẫn được tách riêng chờ chứng từ."
        write_audit_log(db, user.email, user.role, "PAY_CONFIRMED_ONLY", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        return {
            "ok": True,
            "action": "pay_confirmed_only",
            "message": msg,
            "receipt": _build_receipt(inv, pay_res),
            "dashboard": pay_res["dashboard"],
        }

    if payload.action == "confirm_new_obligation":
        ev.owner_feedback = "false_positive"
        db.commit()
        msg = "Đã xác nhận đây là đợt nhập hàng/nghĩa vụ mới (không phải trùng) và ghi nhận giảm báo nhầm."
        write_audit_log(db, user.email, user.role, "CONFIRM_NEW_OBLIGATION", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        return {"ok": True, "action": "confirm_new_obligation", "message": msg, "dashboard": get_cfo_dashboard(db, merchant)}

    # verify_and_pay (Scenario #3 partial, #6 verified bank switch, or resolved #5)
    ev.owner_feedback = "false_positive" if ctx.get("scenario_code") == "scenario_6_valid_bank_switch" else "resolved"
    dash = None
    receipt = None
    if invoice_id:
        inv = (
            db.query(SupplierInvoice)
            .filter(SupplierInvoice.id == int(invoice_id), SupplierInvoice.merchant_id == merchant.id)
            .first()
        )
        if inv is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hóa đơn CFO liên kết.")
        if inv.status == "on_hold_verification":
            inv.status = "partial" if float(getattr(inv, "paid_amount", 0.0) or 0.0) > 0 else "pending"
        if acct:
            inv.account_number = acct
        if holder:
            inv.account_holder = holder.upper()
        if ctx.get("bank_name"):
            inv.bank_name = str(ctx.get("bank_name"))
        db.flush()
        rem = max(0.0, float(inv.amount) - float(getattr(inv, "paid_amount", 0.0) or 0.0))
        pay_now = min(rem, req_amt) if req_amt > 0 else rem
        idem = payload.idempotency_key or f"shield-verify-{ev.id}-{inv.id}-{round(pay_now)}"
        pay_res = pay_payable(
            db,
            merchant,
            user,
            inv.id,
            idempotency_key=idem,
            pay_amount=pay_now,
            payment_channel=pay_ch,
        )
        dash = pay_res["dashboard"]
        receipt = _build_receipt(inv, pay_res)
        msg = f"Đã xác minh & thanh toán {pay_now:,.0f}đ cho {inv.supplier_name} (cập nhật hồ sơ & sổ CFO)!"
    else:
        db.commit()
        dash = get_cfo_dashboard(db, merchant)
        msg = f"Đã xác minh hợp lệ và cập nhật STK {acct} vào Hồ sơ NCC quen."

    write_audit_log(db, user.email, user.role, "VERIFY_AND_PAY_B2B", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
    return {"ok": True, "action": "verify_and_pay", "message": msg, "receipt": receipt, "dashboard": dash}


# ==============================================================================
# SCENARIOS #8 - #10: ORDER LIFECYCLE REFUND AUDIT + MULE-TRAP + TREESHAP
# ==============================================================================
def _minutes_of_day(hhmm: str) -> int:
    try:
        parts = hhmm.strip().split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return 12 * 60


def evaluate_and_record_refund(
    db: Session,
    merchant: Merchant,
    user: User,
    amount: float,
    refund_channel: str,
    dest_account_number: str = "",
    dest_account_holder: str = "",
    original_entry_id: Optional[int] = None,
    refund_reason: str = "",
    shift_name: str = "Ca tối",
    device_id: str = "POS_CHINH_01",
    entry_time: Optional[str] = None,
) -> Dict[str, Any]:
    cur_date = get_settings().today
    today_iso = cur_date.isoformat()
    now_hhmm = entry_time or datetime.now().strftime("%H:%M")

    # 0. Owner Staff Refund Lock Guard -> Immediate HTTP 403!
    if merchant.refund_lock:
        ev = RiskEvent(
            merchant_id=merchant.id,
            scenario="refund_audit",
            decision="HOLD",
            risk_score=100.0,
            layer_triggered="rule_l1",
            title="Chặn hoàn tiền: Chủ quán đang bật Khóa hoàn POS",
            summary=f"Nhân viên {user.full_name} thử hoàn {amount:,.0f}đ lúc {now_hhmm} khi Khóa hoàn tiền đang kích hoạt.",
            reasons_json=json.dumps(["Khóa hoàn tiền POS đang BẬT bởi Chủ quán."], ensure_ascii=False),
            context_json=json.dumps(
                {
                    "scenario_code": "refund_pos_locked",
                    "amount": amount,
                    "refund_channel": refund_channel,
                    "original_entry_id": original_entry_id,
                    "dest_account_number": dest_account_number,
                    "device_id": device_id,
                    "shift_name": shift_name,
                    "staff_name": user.full_name,
                },
                ensure_ascii=False,
            ),
            created_by_user_id=user.id,
        )
        db.add(ev)
        db.commit()
        write_audit_log(db, user.email, user.role, "REFUND_BLOCKED_LOCK", "/api/v1/staff/refunds", 403, merchant.id, f"{amount:,.0f}đ")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chủ quán đã bật Khóa hoàn tiền POS. Vui lòng báo Chủ quán duyệt trực tiếp trên app.",
        )

    orig: Optional[LedgerEntry] = None
    if original_entry_id is not None:
        orig = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.id == original_entry_id,
                LedgerEntry.merchant_id == merchant.id,
                LedgerEntry.direction == "in",
            )
            .first()
        )
        if orig is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đơn hàng gốc để hoàn.")

    # Cumulative already-refunded across entire order lifecycle (#8 & #10)
    already_refunded_on_order = 0.0
    prior_order_refund_cnt = 0
    if orig is not None:
        prior_on_ord = (
            db.query(LedgerEntry)
            .filter(
                LedgerEntry.merchant_id == merchant.id,
                LedgerEntry.is_refund.is_(True),
                LedgerEntry.original_entry_id == orig.id,
            )
            .all()
        )
        already_refunded_on_order = sum(float(r.amount) for r in prior_on_ord)
        prior_order_refund_cnt = len(prior_on_ord)

    remaining_refundable = max(0.0, float(orig.amount) - already_refunded_on_order) if orig is not None else 0.0
    cumulative_ratio = (
        min(3.0, (already_refunded_on_order + amount) / max(1.0, float(orig.amount)))
        if orig is not None
        else 2.5
    )

    cutoff_7d = (cur_date - timedelta(days=7)).isoformat()
    recent_refunds = (
        db.query(LedgerEntry)
        .filter(
            LedgerEntry.merchant_id == merchant.id,
            LedgerEntry.is_refund.is_(True),
            LedgerEntry.entry_date >= cutoff_7d,
        )
        .all()
    )
    cur_min = _minutes_of_day(now_hhmm)
    refunds_1h = 1.0
    smurf_cnt = 1.0 if 350_000.0 <= amount <= 499_999.0 else 0.0
    same_dest_cnt = 0.0
    shift_refund_sum = amount

    clean_dest = dest_account_number.strip()
    for r in recent_refunds:
        if r.entry_date == today_iso:
            if abs(_minutes_of_day(r.entry_time) - cur_min) <= 60:
                refunds_1h += 1.0
            if r.shift_name == shift_name:
                shift_refund_sum += float(r.amount)
                if 350_000.0 <= float(r.amount) <= 499_999.0:
                    smurf_cnt += 1.0
        # Exclude prior legitimate partial refunds on THIS SAME order from raising false repeat alarm (#10)
        if clean_dest and r.account_number.strip() == clean_dest and (orig is None or r.original_entry_id != orig.id):
            same_dest_cnt += 1.0

    today_sales_sum = float(
        db.query(func.coalesce(func.sum(LedgerEntry.amount), 0.0))
        .filter(
            LedgerEntry.merchant_id == merchant.id,
            LedgerEntry.entry_date == today_iso,
            LedgerEntry.direction == "in",
            LedgerEntry.flow_type == "sales_rev",
        )
        .scalar()
        or 0.0
    )
    sales_denom = max(today_sales_sum, float(merchant.avg_daily_revenue or 2_000_000.0) * 0.25)

    # Mule-Trap check: QR/Transfer original order MUST refund to exact same source channel & account
    mule_trap_hit = False
    dest_matches_source = 1.0
    if orig is not None:
        if orig.channel != "cash":
            if refund_channel == "cash":
                mule_trap_hit = True
                dest_matches_source = 0.0
            elif orig.account_number and (not clean_dest or clean_dest != orig.account_number.strip()):
                mule_trap_hit = True
                dest_matches_source = 0.0
    else:
        dest_matches_source = 0.0 if clean_dest or refund_channel != "cash" else 0.5

    features = {
        "has_original_order": 1.0 if orig is not None else 0.0,
        "amount_to_order_ratio": cumulative_ratio,
        "dest_matches_source": dest_matches_source,
        "recent_refunds_1h": float(max(0.0, refunds_1h - 1.0)) if (orig is not None and dest_matches_source == 1.0 and refunds_1h <= 2.0 and smurf_cnt == 0.0) else refunds_1h,
        "smurfing_near_limit_cnt": smurf_cnt,
        "same_dest_repeat_cnt": same_dest_cnt,
        "shift_refund_to_sales_ratio": min(2.0, shift_refund_sum / sales_denom),
        "is_unusual_device": 1.0 if device_id.strip() != "POS_CHINH_01" else 0.0,
    }

    # Layer 1 Deterministic Order-Lifecycle Rules (#8 + Mule-Trap + Orphan)
    l1_reasons: List[str] = []
    scenario_code = "refund_valid"
    if mule_trap_hit:
        scenario_code = "mule_trap_wrong_dest"
        src_desc = orig.account_number if (orig and orig.account_number) else "QR MoMo khách hàng"
        l1_reasons.append(
            f"Chặn bẫy hoàn sai nguồn: Đơn gốc thu qua {orig.channel} ({src_desc}), "
            f"nhưng yêu cầu hoàn ra {refund_channel} ({clean_dest or 'Tiền mặt'})."
        )
    if orig is not None and amount > remaining_refundable + 1.0:
        scenario_code = "scenario_8_refund_exceeds_remaining"
        l1_reasons.append(
            f"KỊCH BẢN #8 — VƯỢT SỐ CÒN ĐƯỢC HOÀN: Đơn #{orig.id} trị giá {float(orig.amount):,.0f}đ "
            f"(đã hoàn trước đó {already_refunded_on_order:,.0f}đ, chỉ còn tối đa {remaining_refundable:,.0f}đ) — chặn yêu cầu hoàn {amount:,.0f}đ!"
        )
    if orig is None:
        scenario_code = "orphan_refund"
        l1_reasons.append("Lệnh hoàn tiền KHÔNG gắn mã đơn gốc đối chiếu.")

    # Layer 2 Tabular ML + Exact TreeSHAP
    ml_res = score_refund_features(features)
    ml_score = float(ml_res["ml_score"])

    if l1_reasons:
        decision = "HOLD"
        final_score = max(92.0, ml_score)
        layer = "hybrid" if ml_score >= 45.0 else "rule_l1"
    elif ml_score >= 75.0 or (smurf_cnt >= 3.0 and prior_order_refund_cnt == 0):
        decision = "HOLD"
        final_score = max(78.0, ml_score)
        layer = "ml_l2"
        scenario_code = "scenario_9_suspicious_sequence"
    elif ml_score >= 40.0 or smurf_cnt >= 2.0:
        decision = "CAUTION"
        final_score = max(55.0, ml_score)
        layer = "ml_l2"
        scenario_code = "scenario_9_suspicious_sequence"
    else:
        decision = "ALLOW"
        final_score = ml_score
        layer = "ml_l2"
        if orig is not None and (prior_order_refund_cnt > 0 or amount < float(orig.amount) - 1.0):
            scenario_code = "scenario_10_valid_partial_refund"

    reasons_out: List[str] = list(l1_reasons)
    for item in ml_res["top_treeshap"]:
        sign = "+" if item["shap_value"] >= 0 else "-"
        reasons_out.append(f"TreeSHAP ({sign}{item['share_pct']}%): {item['label']}")

    blocked = decision == "HOLD"
    created_refund_id: Optional[int] = None
    if not blocked:
        if refund_channel != "cash":
            if float(merchant.wallet_balance) < amount:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Số dư Ví không đủ để thực hiện hoàn tiền.",
                )
            merchant.wallet_balance = float(merchant.wallet_balance) - amount
        ref_entry = LedgerEntry(
            merchant_id=merchant.id,
            entry_date=today_iso,
            entry_time=now_hhmm,
            direction="out",
            amount=amount,
            channel=refund_channel,
            counterparty=orig.counterparty if orig else (dest_account_holder or "Khách hoàn đơn"),
            account_number=clean_dest or (orig.account_number if orig else ""),
            account_holder=dest_account_holder or (orig.account_holder if orig else ""),
            note=f"Hoàn đơn ({refund_reason or 'Theo yêu cầu khách'})",
            flow_type="refund",
            category="pos_refund",
            shift_name=shift_name,
            device_id=device_id,
            is_refund=True,
            original_entry_id=orig.id if orig else None,
            refund_reason=refund_reason,
            tax_doc_status="tax_adjustment_linked" if orig is not None else "missing_doc",
            needs_confirm=(decision == "CAUTION"),
            created_by_user_id=user.id,
        )
        db.add(ref_entry)
        db.flush()
        created_refund_id = ref_entry.id

    total_after_refund = already_refunded_on_order + (0.0 if blocked else amount)
    if blocked:
        title = f"CHẶN HOÀN {amount:,.0f}đ ({shift_name})"
        summary = l1_reasons[0] if l1_reasons else "Kịch bản #9: XGBoost + TreeSHAP phát hiện chuỗi hoàn gần 500k bất thường."
    elif decision == "CAUTION":
        title = f"KỊCH BẢN #9 — CHUỖI HOÀN ĐÁNG NGHI {amount:,.0f}đ (Chờ Chủ duyệt)"
        summary = "Cho ghi nhận tạm nhưng đưa vào hàng đợi Chủ quán kiểm tra dấu hiệu chuỗi hoàn bất thường."
    elif scenario_code == "scenario_10_valid_partial_refund":
        title = f"KỊCH BẢN #10 — HOÀN 1 PHẦN HỢP LỆ {amount:,.0f}đ (Đơn #{orig.id})"
        summary = f"Tổng hoàn lũy kế {total_after_refund:,.0f}đ / {float(orig.amount):,.0f}đ — đúng nguồn khách, không chặn oan."
    else:
        title = f"Hoàn hợp lệ {amount:,.0f}đ (Đơn #{orig.id if orig else '?'})"
        summary = "Khớp đơn gốc & đúng nguồn tiền thanh toán."

    ev = RiskEvent(
        merchant_id=merchant.id,
        scenario="refund_audit",
        decision=decision,
        risk_score=float(final_score),
        layer_triggered=layer,
        title=title,
        summary=summary,
        reasons_json=json.dumps(reasons_out, ensure_ascii=False),
        context_json=json.dumps(
            {
                "scenario_code": scenario_code,
                "amount": amount,
                "at_risk_amount": amount if decision in ("HOLD", "CAUTION") else 0.0,
                "already_refunded_before": already_refunded_on_order,
                "total_refunded_after": total_after_refund,
                "remaining_refundable_after": max(0.0, float(orig.amount) - total_after_refund) if orig else 0.0,
                "refund_channel": refund_channel,
                "dest_account_number": clean_dest,
                "original_entry_id": orig.id if orig else None,
                "refund_entry_id": created_refund_id,
                "refund_reason": refund_reason,
                "shift_name": shift_name,
                "device_id": device_id,
                "staff_name": user.full_name,
                "mule_trap_hit": mule_trap_hit,
                "treeshap": ml_res["top_treeshap"],
                "features": ml_res["feature_vector"],
            },
            ensure_ascii=False,
        ),
        created_by_user_id=user.id,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)

    write_audit_log(
        db,
        user.email,
        user.role,
        f"POS_REFUND_{decision}",
        "/api/v1/staff/refunds",
        200,
        merchant.id,
        f"{scenario_code}: {amount:,.0f}đ ({final_score:.0f}/100)",
    )

    return {
        "ok": not blocked,
        "blocked": blocked,
        "scenario_code": scenario_code,
        "refund_entry_id": created_refund_id,
        "already_refunded_before": already_refunded_on_order,
        "total_refunded_after": total_after_refund,
        "remaining_refundable_after": max(0.0, float(orig.amount) - total_after_refund) if orig else 0.0,
        "risk_event": _serialize_risk_event(ev),
        "treeshap": ml_res["top_treeshap"],
        "message": (
            f"Đã CHẶN lệnh hoàn {amount:,.0f}đ và báo ngay cho Chủ quán!"
            if blocked
            else f"Đã ghi nhận hoàn {amount:,.0f}đ (Mức kiểm toán: {decision} · {final_score:.0f}/100)."
        ),
    }


# ==============================================================================
# SUPPORT LAYER: CONTEXT-GROUNDED SCAM MESSAGE & LINK CHECK
# ==============================================================================
@lru_cache(maxsize=1)
def _get_scam_text_classifier():
    pkl_path = ROOT_DIR / "ml_pipeline" / "artifacts" / "scam_text_clf.pkl"
    if pkl_path.exists():
        try:
            with open(pkl_path, "rb") as f:
                return pickle.load(f)
        except Exception:
            return None
    return None


def scan_scam_message(
    db: Session,
    merchant: Merchant,
    user: User,
    payload: ScamMessageCheckRequest,
) -> Dict[str, Any]:
    text = payload.message_text.strip()
    sender = payload.sender_info.strip()
    text_low = text.lower()
    sender_low = sender.lower()

    urls = re.findall(r"https?://[^\s,;]+|(?:[a-zA-Z0-9-]+\.)+(?:vn|com|net|org|xyz|top|cc|vip|apk)(?:/[^\s,;]*)?", text_low)
    stks = re.findall(r"\b\d{9,16}\b", text)
    phones = re.findall(r"\b0\d{9}\b", text)

    has_apk = ".apk" in text_low
    has_remote = any(k in text_low for k in REMOTE_CONTROL_KEYWORDS)
    has_sensitive = any(k in text_low for k in SENSITIVE_ASK_KEYWORDS)
    urgency_hits = [k for k in URGENCY_KEYWORDS if k in text_low]

    official_domain_hit = False
    suspicious_domain_hit: List[str] = []
    for u in urls:
        host = re.sub(r"^https?://", "", u).split("/")[0].split(":")[0]
        if any(host.endswith(suf) for suf in OFFICIAL_GOV_SUFFIXES) or any(host == d or host.endswith("." + d) for d in OFFICIAL_FINANCE_DOMAINS):
            official_domain_hit = True
        else:
            suspicious_domain_hit.append(host)

    official_sender = any(tag in sender_low for tag in ("etax", "cuc thue", "momo", "vietcombank", "techcombank", "acb")) and not re.search(r"\b0\d{8,10}\b", sender_low)
    impersonates_authority = any(k in text_low for k in ("cục thuế", "chi cục thuế", "công an", "ngân hàng", "momo", "vneid", "etax", "quyết toán"))
    asks_personal_transfer = bool(stks) and any(k in text_low for k in ("chuyển", "nộp phí", "phạt", "cá nhân", "xác minh"))

    l1_hits: List[str] = []
    if has_apk:
        l1_hits.append("Chứa đường dẫn/file cài đặt `.apk` ngoài kho chính thống.")
    if suspicious_domain_hit:
        l1_hits.append(f"Tên miền lạ / giả mạo cơ quan chức năng: {', '.join(suspicious_domain_hit[:3])}.")
    if has_remote:
        l1_hits.append("Yêu cầu cài ứng dụng điều khiển từ xa (UltraViewer / TeamViewer / AnyDesk).")
    if has_sensitive:
        l1_hits.append("Đòi mã OTP, mật khẩu, PIN hoặc dữ liệu sinh trắc học.")
    if impersonates_authority and asks_personal_transfer:
        l1_hits.append(f"Mạo danh cơ quan/ngân hàng yêu cầu chuyển phí hoặc phạt vào STK {', '.join(stks[:2])}.")

    clf = _get_scam_text_classifier()
    text_model_prob_pct = 0.0
    text_model_source = "heuristic_fallback"
    if clf is not None:
        try:
            text_model_prob_pct = round(float(clf.predict_proba([f"{sender} | {text}"])[0][1]) * 100.0, 1)
            text_model_source = "ml_pipeline/artifacts/scam_text_clf.pkl"
        except Exception:
            text_model_prob_pct = 0.0

    if not l1_hits and (official_domain_hit or official_sender) and not has_apk and not has_sensitive and not has_remote:
        decision = "ALLOW"
        score = min(18.0, max(10.0, text_model_prob_pct * 0.25))
        layer = "text_l3"
        reasons = [
            "Đường dẫn/người gửi khớp nguồn chính thống (`.gov.vn` hoặc Brandname định danh).",
            "Không có link `.apk`, không đòi OTP và không yêu cầu chuyển tiền vào STK cá nhân.",
        ]
        title = "Tin nhắn hợp lệ từ kênh chính thống"
        summary = "Chưa phát hiện yếu tố lừa đảo; vẫn nên mở trực tiếp app eTax Mobile / MoMo để kiểm tra."
    elif l1_hits:
        decision = "HOLD"
        score = min(99.0, max(82.0 + len(l1_hits) * 5.0 + len(urgency_hits) * 2.0, text_model_prob_pct))
        layer = "hybrid" if text_model_prob_pct >= 55.0 else "rule_l1"
        reasons = list(l1_hits)
        if urgency_hits:
            reasons.append(f"Ngôn ngữ hối thúc: {', '.join(urgency_hits[:3])}.")
        title = "CẢNH BÁO ĐỎ: Tin nhắn lừa đảo / giả mạo!"
        summary = "Tuyệt đối KHÔNG bấm link, KHÔNG cài app và KHÔNG chuyển tiền."
    elif text_model_prob_pct >= 72.0 or len(urgency_hits) >= 2 or (impersonates_authority and urgency_hits):
        decision = "CAUTION"
        score = max(54.0, round(text_model_prob_pct * 0.85, 1))
        layer = "text_l3"
        reasons = [
            f"Ngôn ngữ nghi vấn ({text_model_prob_pct}% rủi ro NLP) hoặc từ khóa hối thúc từ '{sender or 'Chưa rõ'}'.",
            "Không bấm link lạ — kiểm chứng trực tiếp trên eTax Mobile / MoMo.",
        ]
        title = "Đáng ngờ: Tin nhắn thúc ép cần xác minh"
        summary = "Chưa thấy link độc hại trực tiếp nhưng có dấu hiệu thao túng tâm lý."
    else:
        decision = "ALLOW"
        score = min(28.0, max(12.0, text_model_prob_pct))
        layer = "text_l3"
        reasons = ["Không phát hiện link giả mạo, tệp `.apk` hay yêu cầu chuyển tiền/OTP bất thường."]
        title = "Không phát hiện chỉ báo lừa đảo rõ ràng"
        summary = "Tin nhắn bình thường."

    context_facts, context_meta = _build_merchant_context_facts(db, merchant)

    ev = RiskEvent(
        merchant_id=merchant.id,
        scenario="scam_message",
        decision=decision,
        risk_score=float(score),
        layer_triggered=layer,
        title=title,
        summary=summary,
        reasons_json=json.dumps(reasons, ensure_ascii=False),
        context_json=json.dumps(
            {
                "sender_info": sender,
                "channel": payload.channel,
                "extracted_urls": urls,
                "extracted_accounts": stks,
                "extracted_phones": phones,
                "context_facts": context_facts,
                "context_meta": context_meta,
            },
            ensure_ascii=False,
        ),
        created_by_user_id=user.id,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)

    write_audit_log(
        db,
        user.email,
        user.role,
        f"SCAM_SCAN_{decision}",
        "/api/v1/shield/message-check",
        200,
        merchant.id,
        f"{title} ({score:.0f}/100)",
    )

    return {
        **_serialize_risk_event(ev),
        "context_facts": context_facts,
        "extracted_accounts": stks,
        "extracted_urls": urls,
        "text_model_prob_pct": text_model_prob_pct,
        "text_model_source": text_model_source,
    }


# ==============================================================================
# FEEDBACK LOOP, REFUND LOCK & MEASURABLE IMPACT KPIs
# ==============================================================================
def submit_risk_feedback(
    db: Session,
    merchant: Merchant,
    user: User,
    event_id: int,
    feedback: str,
) -> Dict[str, Any]:
    ev = db.query(RiskEvent).filter(RiskEvent.id == event_id, RiskEvent.merchant_id == merchant.id).first()
    if ev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy cảnh báo rủi ro.")

    ev.owner_feedback = feedback
    ctx = json.loads(ev.context_json or "{}")
    if ev.scenario == "refund_audit" and ctx.get("refund_entry_id"):
        ref = db.query(LedgerEntry).filter(LedgerEntry.id == int(ctx["refund_entry_id"])).first()
        if ref is not None and feedback in ("false_positive", "resolved"):
            ref.needs_confirm = False

    if feedback == "confirmed_fraud":
        acct = str(ctx.get("account_number") or ctx.get("dest_account_number") or "").strip()
        if not acct and ctx.get("extracted_accounts"):
            acct = str(ctx["extracted_accounts"][0]).strip()
        if acct:
            now_str = _now_iso()
            cand = db.query(RedLabelCandidate).filter(RedLabelCandidate.account_number == acct).first()
            if cand is None:
                db.add(
                    RedLabelCandidate(
                        account_number=acct,
                        account_holder=str(ctx.get("account_holder") or "BAO CAO TU CHU QUAN"),
                        impersonated_supplier=str(ctx.get("supplier_name") or ev.scenario),
                        reported_merchant_id=merchant.id,
                        risk_score=float(ev.risk_score),
                        reason=f"Chủ quán {merchant.name} xác nhận gian lận: {ev.title}",
                        status="pending",
                        created_at=now_str,
                        updated_at=now_str,
                    )
                )

    db.commit()
    db.refresh(ev)
    write_audit_log(db, user.email, user.role, f"RISK_FEEDBACK_{feedback.upper()}", f"/api/v1/shield/events/{event_id}/feedback", 200, merchant.id, ev.title)
    return {"ok": True, "event": _serialize_risk_event(ev)}


def toggle_refund_lock(
    db: Session,
    merchant: Merchant,
    user: User,
    locked: Optional[bool] = None,
) -> Dict[str, Any]:
    new_val = (not bool(merchant.refund_lock)) if locked is None else bool(locked)
    merchant.refund_lock = new_val
    db.commit()
    db.refresh(merchant)
    msg = (
        "Đã BẬT Khóa hoàn tiền POS — Nhân viên tại quầy bị chặn mọi lệnh hoàn đơn!"
        if new_val
        else "Đã TẮT Khóa hoàn tiền POS — Nhân viên có thể hoàn đơn theo kiểm soát vòng đời."
    )
    write_audit_log(db, user.email, user.role, "TOGGLE_REFUND_LOCK", "/api/v1/ml/refund-lock", 200, merchant.id, msg)
    return {"ok": True, "refund_lock": bool(merchant.refund_lock), "message": msg}


def get_safety_overview(db: Session, merchant: Merchant) -> Dict[str, Any]:
    invoices = (
        db.query(SupplierInvoice)
        .filter(SupplierInvoice.merchant_id == merchant.id)
        .order_by(SupplierInvoice.due_date.asc(), SupplierInvoice.id.desc())
        .all()
    )
    active_invoices = []
    paid_invoices = []
    on_hold_total = 0.0
    disputed_total = 0.0
    for i in invoices:
        paid_amt = float(getattr(i, "paid_amount", 0.0) or 0.0)
        rem_amt = 0.0 if i.status in ("paid", "duplicate_rejected", "cancelled") else max(0.0, float(i.amount) - paid_amt)
        disp_amt = float(getattr(i, "disputed_amount", 0.0) or 0.0)
        row = {
            "id": i.id,
            "supplier_name": i.supplier_name,
            "invoice_code": i.invoice_code,
            "amount": float(i.amount),
            "paid_amount": paid_amt,
            "remaining_amount": rem_amt,
            "disputed_amount": disp_amt,
            "due_date": i.due_date,
            "billing_period": getattr(i, "billing_period", "") or i.due_date[:7],
            "account_number": i.account_number,
            "account_holder": i.account_holder,
            "bank_name": i.bank_name,
            "status": i.status,
            "paid_date": i.paid_date,
            "tax_doc_status": getattr(i, "tax_doc_status", "pending_doc"),
        }
        if i.status in ACTIVE_PAYABLE_STATUSES and rem_amt > 0:
            active_invoices.append(row)
            disputed_total += disp_amt
            if i.status == "on_hold_verification":
                on_hold_total += rem_amt
        elif i.status == "paid":
            paid_invoices.append(row)

    verified_rows = (
        db.query(LedgerEntry)
        .filter(
            LedgerEntry.merchant_id == merchant.id,
            LedgerEntry.direction == "out",
            LedgerEntry.is_verified_vendor.is_(True),
        )
        .order_by(LedgerEntry.id.desc())
        .limit(12)
        .all()
    )
    vendor_memory = [
        {
            "supplier_name": r.counterparty,
            "account_number": r.account_number,
            "account_holder": r.account_holder,
            "amount": float(r.amount),
            "entry_date": r.entry_date,
        }
        for r in verified_rows
    ]
    events = (
        db.query(RiskEvent)
        .filter(RiskEvent.merchant_id == merchant.id)
        .order_by(RiskEvent.id.desc())
        .limit(20)
        .all()
    )
    events_out = [_serialize_risk_event(e) for e in events]

    avoided_by_invoice: Dict[int, float] = {}
    fp_cnt = 0
    confirmed_cnt = 0
    for e in events_out:
        ctx = e.get("context") or {}
        if e["owner_feedback"] != "false_positive" and (e["decision"] == "HOLD" or e["owner_feedback"] == "confirmed_fraud"):
            prior = ctx.get("matched_prior_invoice") or {}
            invoice_id = prior.get("invoice_id") or ctx.get("invoice_id")
            if invoice_id:
                avoided_by_invoice[invoice_id] = max(avoided_by_invoice.get(invoice_id, 0.0), float(ctx.get("avoided_duplicate_amount") or 0.0))
        if e["owner_feedback"] == "false_positive":
            fp_cnt += 1
        elif e["owner_feedback"] == "confirmed_fraud":
            confirmed_cnt += 1

    approved_red_cnt = db.query(RedLabelCandidate).filter(RedLabelCandidate.status == "approved").count()
    pending_red_cnt = db.query(RedLabelCandidate).filter(RedLabelCandidate.status == "pending").count()
    context_facts, _ = _build_merchant_context_facts(db, merchant)

    return {
        "merchant": {"id": merchant.id, "name": merchant.name, "refund_lock": bool(merchant.refund_lock)},
        "pending_invoices": active_invoices,
        "paid_invoices": paid_invoices,
        "vendor_memory": vendor_memory,
        "impact_kpis": {
            "avoided_duplicate_amount": sum(avoided_by_invoice.values()),
            "on_hold_obligations_amount": on_hold_total,
            "disputed_amount_total": disputed_total,
            "confirmed_fraud_count": confirmed_cnt,
            "false_positive_count": fp_cnt,
        },
        "network_protection": {"approved_red_labels": approved_red_cnt, "pending_red_labels": pending_red_cnt},
        "context_facts": context_facts,
        "recent_events": events_out,
    }


def get_ml_audit_report(db: Session, merchant: Merchant) -> Dict[str, Any]:
    bundle = get_refund_ml_bundle()
    cur_date = get_settings().today
    today_iso = cur_date.isoformat()

    refund_events = (
        db.query(RiskEvent)
        .filter(RiskEvent.merchant_id == merchant.id, RiskEvent.scenario == "refund_audit")
        .order_by(RiskEvent.id.desc())
        .limit(20)
        .all()
    )
    serialized_events = [_serialize_risk_event(e) for e in refund_events]

    today_sales = float(
        db.query(func.coalesce(func.sum(LedgerEntry.amount), 0.0))
        .filter(
            LedgerEntry.merchant_id == merchant.id,
            LedgerEntry.entry_date == today_iso,
            LedgerEntry.direction == "in",
            LedgerEntry.flow_type == "sales_rev",
        )
        .scalar()
        or 0.0
    )
    today_refunds = float(
        db.query(func.coalesce(func.sum(LedgerEntry.amount), 0.0))
        .filter(
            LedgerEntry.merchant_id == merchant.id,
            LedgerEntry.entry_date == today_iso,
            LedgerEntry.is_refund.is_(True),
        )
        .scalar()
        or 0.0
    )
    flagged_cnt = sum(1 for e in serialized_events if e["decision"] in ("HOLD", "CAUTION"))
    fp_cnt = sum(1 for e in serialized_events if e["owner_feedback"] == "false_positive")
    confirmed_cnt = sum(1 for e in serialized_events if e["owner_feedback"] == "confirmed_fraud")

    return {
        "merchant": {"id": merchant.id, "name": merchant.name, "refund_lock": bool(merchant.refund_lock)},
        "live_baseline": {
            "today_sales": today_sales,
            "today_refunds": today_refunds,
            "refund_rate_pct": round(today_refunds / max(1.0, today_sales) * 100.0, 2) if today_sales > 0 else 0.0,
            "flagged_events_count": flagged_cnt,
            "confirmed_fraud_count": confirmed_cnt,
            "owner_false_positive_count": fp_cnt,
        },
        "refund_events": serialized_events,
        "offline_benchmark": bundle.offline_metrics,
    }
