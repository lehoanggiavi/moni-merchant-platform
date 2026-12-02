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
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.config import ROOT_DIR, get_settings
from backend.core.idempotency import (
    lookup_idempotent_response,
    reserve_idempotent_key,
    save_idempotent_response,
)
from backend.models.entities import (
    CustomerDeposit,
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
REMOTE_CONTROL_KEYWORDS = ("ultraviewer", "teamviewer", "anydesk", "điều khiển từ xa", "chia sẻ màn hình")
SENSITIVE_ASK_KEYWORDS = ("otp", "mã xác thực", "mật khẩu", "sinh trắc học", "chụp cccd", "nhập pin")
SENSITIVE_NEGATION_PHRASES = (
    "không cung cấp",
    "khong cung cap",
    "không chia sẻ",
    "khong chia se",
    "không tiết lộ",
    "khong tiet lo",
    "không đọc",
    "khong doc",
    "không gửi",
    "khong gui",
    "không nhập",
    "khong nhap",
    "tuyệt đối không",
    "tuyet doi khong",
    "đừng cung cấp",
    "dung cung cap",
    "đừng chia sẻ",
    "dung chia se",
    "không bao giờ yêu cầu",
    "khong bao gio yeu cau",
    "không yêu cầu cung cấp",
    "khong yeu cau cung cap",
    "không bao giờ hỏi",
    "khong bao gio hoi",
    "tránh cung cấp",
    "tranh cung cap",
)


POSITIVE_REQUEST_OVERRIDES = (
    "hãy ",
    "vui lòng",
    "vui long",
    "cần nhập",
    "can nhap",
    "gửi lại",
    "gui lai",
    "gửi mã",
    "gui ma",
    "nhập ngay",
    "nhap ngay",
    "bấm ",
    "bam ",
    "truy cập",
    "truy cap",
    "đọc cho",
    "doc cho",
)


def _detect_sensitive_data_request(text_low: str) -> bool:
    """Return True if any sensitive data keyword appears outside a negation/security-advisory clause."""
    if not text_low:
        return False
    clauses = re.split(r"[.!?\n;]+|\b(?:nhưng|tuy nhiên|nhung)\b", text_low)
    for clause in clauses:
        for kw in SENSITIVE_ASK_KEYWORDS:
            start = 0
            while True:
                idx = clause.find(kw, start)
                if idx == -1:
                    break
                prefix = clause[:idx]
                last_neg_end = -1
                for neg in SENSITIVE_NEGATION_PHRASES:
                    pos = prefix.rfind(neg)
                    if pos != -1:
                        last_neg_end = max(last_neg_end, pos + len(neg))
                if last_neg_end == -1:
                    return True
                tail_after_neg = prefix[last_neg_end:]
                if any(req_verb in tail_after_neg for req_verb in POSITIVE_REQUEST_OVERRIDES):
                    return True
                start = idx + len(kw)
    return False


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


def _load_cash_expense_limit() -> float:
    cfg_path = get_settings().tax_config_path
    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return float(data.get("cash_expense_limit", 5_000_000.0))
    except Exception:
        return 5_000_000.0


def _assess_tax_compliance_independently(
    payment_channel: str,
    amount: float,
    has_invoice_ref: bool,
) -> Tuple[str, str]:
    """Principle 2: Safe to pay != Eligible for Tax deduction under NĐ 68/2026."""
    cash_limit = _load_cash_expense_limit()
    if payment_channel == "cash" and amount >= cash_limit:
        return (
            "cash_over_5m_warn",
            f"Lưu ý Thuế (NĐ 68/2026): Giao dịch tiền mặt ≥ {cash_limit:,.0f}đ — dù an toàn, bạn cần thanh toán không dùng tiền mặt để đủ điều kiện chứng từ thuế!",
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

    # Một nguồn số duy nhất với Sổ Thuế: bóc tách doanh thu, trừ hoàn có đơn gốc, nhịp theo ngày lịch,
    # không dùng số mặc định khi quán chưa có giao dịch.
    from backend.services.tax_service import annual_revenue_estimate

    tax_est = annual_revenue_estimate(db, merchant)
    annualized_est = tax_est["annual_estimate"]
    observed_total = tax_est["recorded_net"]
    distinct_days = tax_est["window_days"]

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
    if tax_est["regime_code"] == "no_data":
        facts.append(
            f"Đối chiếu Sổ Thuế ({merchant.name}): chưa có giao dịch để ước tính doanh thu năm — không suy ra diện miễn thuế."
        )
    elif annualized_est < threshold:
        facts.append(
            f"Đối chiếu Sổ Thuế ({merchant.name}): Doanh thu ước tính năm {annualized_est:,.0f}đ "
            f"({pct_of_threshold}% ngưỡng {threshold:,.0f}đ theo NĐ 68 & NĐ 141/2026) — hiện ở diện miễn thuế GTGT/TNCN."
        )
    else:
        facts.append(
            f"Đối chiếu Sổ Thuế ({merchant.name}): Doanh thu ước tính năm {annualized_est:,.0f}đ — kê khai qua eTax Mobile, cơ quan thuế không thu qua STK cá nhân."
        )

    facts.append(
        f"Công nợ thực tế tại quán: Đang có {len(pending_invoices)} hóa đơn chờ xử lý/trả (tổng {total_pending:,.0f}đ)."
    )
    facts.append(
        f"Dữ liệu nội bộ đến ngày {cur_date.isoformat()}: Ứng dụng chỉ đối chiếu sổ doanh thu và công nợ ghi nhận trong MoMo Đối Tác (không tự tra cứu thông báo pháp lý bên ngoài — hãy kiểm tra trực tiếp trên eTax Mobile hoặc gdt.gov.vn khi cần)."
    )

    return facts, {
        "observed_sales_total": observed_total,
        "observed_days": distinct_days,
        "annualized_revenue_est": annualized_est,
        "tax_threshold": threshold,
        "pending_invoices_count": len(pending_invoices),
        "pending_invoices_total": total_pending,
    }


def _build_trusted_vendor_memory(
    db: Session,
    merchant_id: str,
    supplier_name: str,
    exclude_invoice_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Collect verified trusted accounts/holders for a supplier, excluding unverified & Red-Labeled accounts."""
    approved_red_accts = {
        (r[0] or "").strip()
        for r in db.query(RedLabelCandidate.account_number)
        .filter(RedLabelCandidate.status == "approved")
        .all()
        if r[0]
    }
    verified_rows = (
        db.query(LedgerEntry)
        .filter(
            LedgerEntry.merchant_id == merchant_id,
            LedgerEntry.direction == "out",
            LedgerEntry.is_verified_vendor.is_(True),
        )
        .all()
    )
    unverified_inv_ids = {
        int(r[0])
        for r in db.query(LedgerEntry.invoice_id)
        .filter(
            LedgerEntry.merchant_id == merchant_id,
            LedgerEntry.direction == "out",
            LedgerEntry.invoice_id.isnot(None),
            LedgerEntry.is_verified_vendor.is_(False),
        )
        .all()
        if r[0] is not None
    }

    trusted_accounts: List[str] = []
    trusted_holders: List[str] = []
    acct_payouts: Dict[str, List[float]] = {}
    past_amounts: List[float] = []
    latest_trusted_acct = ""
    latest_trusted_holder = ""
    latest_trusted_bank = ""

    for r in verified_rows:
        if _vendor_name_matches(supplier_name, r.counterparty):
            r_acct = (r.account_number or "").strip()
            if r_acct and r_acct not in approved_red_accts:
                if r_acct not in trusted_accounts:
                    trusted_accounts.append(r_acct)
                if not latest_trusted_acct:
                    latest_trusted_acct = r_acct
                acct_payouts.setdefault(r_acct, []).append(float(r.amount))
            r_holder = (r.account_holder or "").strip()
            if r_holder and r_holder not in trusted_holders:
                trusted_holders.append(r_holder)
                if not latest_trusted_holder:
                    latest_trusted_holder = r_holder
            past_amounts.append(float(r.amount))

    paid_invoices = (
        db.query(SupplierInvoice)
        .filter(
            SupplierInvoice.merchant_id == merchant_id,
            SupplierInvoice.status == "paid",
        )
        .order_by(SupplierInvoice.id.desc())
        .all()
    )
    for inv in paid_invoices:
        if exclude_invoice_id is not None and inv.id == exclude_invoice_id:
            continue
        if inv.id in unverified_inv_ids:
            continue
        if not _vendor_name_matches(supplier_name, inv.supplier_name):
            continue
        i_acct = (inv.account_number or "").strip()
        if not i_acct or i_acct in approved_red_accts:
            continue
        if i_acct not in trusted_accounts:
            trusted_accounts.append(i_acct)
        if not latest_trusted_acct:
            latest_trusted_acct = i_acct
        i_holder = (inv.account_holder or "").strip()
        if i_holder and i_holder not in trusted_holders:
            trusted_holders.append(i_holder)
        if not latest_trusted_holder and i_holder:
            latest_trusted_holder = i_holder
        if not latest_trusted_bank and inv.bank_name:
            latest_trusted_bank = inv.bank_name.strip()

    verified_events = (
        db.query(RiskEvent)
        .filter(
            RiskEvent.merchant_id == merchant_id,
            RiskEvent.scenario == "b2b_impersonation",
            RiskEvent.owner_feedback.in_(("false_positive", "resolved")),
        )
        .order_by(RiskEvent.id.desc())
        .all()
    )
    for ev in verified_events:
        try:
            ev_ctx = json.loads(ev.context_json or "{}")
        except ValueError:
            ev_ctx = {}
        if ev_ctx.get("verified_trusted_profile") is not True:
            continue
        ev_sup = str(ev_ctx.get("supplier_name") or "").strip()
        if not _vendor_name_matches(supplier_name, ev_sup):
            continue
        e_acct = str(ev_ctx.get("account_number") or "").strip()
        if not e_acct or e_acct in approved_red_accts:
            continue
        if e_acct not in trusted_accounts:
            trusted_accounts.append(e_acct)
        if not latest_trusted_acct:
            latest_trusted_acct = e_acct
        e_holder = str(ev_ctx.get("account_holder") or "").strip()
        if e_holder and e_holder not in trusted_holders:
            trusted_holders.append(e_holder)
        if not latest_trusted_holder and e_holder:
            latest_trusted_holder = e_holder
        e_bank = str(ev_ctx.get("bank_name") or "").strip()
        if not latest_trusted_bank and e_bank:
            latest_trusted_bank = e_bank

    return {
        "trusted_accounts": trusted_accounts,
        "trusted_holders": trusted_holders,
        "acct_payouts": acct_payouts,
        "past_amounts": past_amounts,
        "latest_trusted_acct": latest_trusted_acct,
        "latest_trusted_holder": latest_trusted_holder,
        "latest_trusted_bank": latest_trusted_bank,
        "approved_red_accts": approved_red_accts,
    }


def _find_fuzzy_duplicate_paid_invoice(
    all_invoices: List[SupplierInvoice],
    supplier_name: str,
    target_amount: float,
    exclude_invoice_id: Optional[int] = None,
) -> Optional[SupplierInvoice]:
    for p in all_invoices:
        if p.status != "paid" or (exclude_invoice_id is not None and p.id == exclude_invoice_id):
            continue
        if _vendor_name_matches(supplier_name, p.supplier_name):
            p_amt = float(p.amount)
            if abs(p_amt - target_amount) <= max(50_000.0, p_amt * 0.03):
                return p
    return None


def _has_confirmed_new_obligation(db: Session, merchant_id: str, invoice_id: int) -> bool:
    events = (
        db.query(RiskEvent)
        .filter(
            RiskEvent.merchant_id == merchant_id,
            RiskEvent.scenario == "b2b_impersonation",
            RiskEvent.owner_feedback == "false_positive",
        )
        .all()
    )
    for ev in events:
        try:
            ctx = json.loads(ev.context_json or "{}")
        except ValueError:
            ctx = {}
        if ctx.get("invoice_id") == invoice_id and ctx.get("scenario_code") == "scenario_2_fuzzy_duplicate":
            return True
    return False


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

    # Canonical supplier from DB when linked to an invoice so client supplier_name overrides cannot bypass vendor memory
    canonical_supplier = (linked_inv.supplier_name or "").strip() or supplier if linked_inv is not None else supplier

    # Build Private Vendor Memory from verified LedgerEntry + paid SupplierInvoice (no unverified/Red-Label poisoning)
    mem = _build_trusted_vendor_memory(
        db,
        merchant.id,
        canonical_supplier,
        exclude_invoice_id=linked_inv.id if linked_inv is not None else None,
    )
    trusted_accounts: List[str] = mem["trusted_accounts"]
    trusted_holders: List[str] = mem["trusted_holders"]
    acct_payouts: Dict[str, List[float]] = mem["acct_payouts"]
    past_amounts: List[float] = mem["past_amounts"]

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

    # Precompute impersonation / urgent-scam signals so Scenario #7 over-billing cannot mask them (F6)
    is_impersonation_switch = False
    is_new_vendor_urgent = False
    if known_vendor and acct not in trusted_accounts:
        sim = max((_holder_similarity(holder, h) for h in trusted_holders), default=0.0)
        if not (sim >= 0.65 and not urgency_hits and not personal_acct_claim):
            is_impersonation_switch = True
    elif not known_vendor and (len(urgency_hits) >= 2 or personal_acct_claim):
        is_new_vendor_urgent = True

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

    elif is_impersonation_switch:
        # SCENARIO #5: Impersonation Account Switch MUST take priority over Scenario #7 over-invoicing!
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
            f"LỆCH HỒ SƠ NCC: {canonical_supplier} luôn dùng {', '.join(trusted_accounts)} nhưng yêu cầu mới trỏ sang '{acct}' ({holder or 'Không rõ'}).",
            "Nguyên tắc dòng tiền: Tạm giữ xác minh nhưng VẪN GIỮ KHOẢN NỢ trong dự báo 14 ngày, chưa ghi là đã thanh toán.",
        ]
        if linked_inv is not None and supplier and not _vendor_name_matches(supplier, canonical_supplier):
            reasons.append("Tên NCC trong yêu cầu khác với hóa đơn gốc trong sổ CFO.")
        if linked_inv is not None:
            rem_conf = max(0.0, float(linked_inv.amount) - float(getattr(linked_inv, "paid_amount", 0.0) or 0.0))
            if req_amt > rem_conf * 1.001 + 1.0:
                reasons.append(f"Số tiền yêu cầu ({req_amt:,.0f}đ) cũng vượt đơn xác nhận ({rem_conf:,.0f}đ).")
        if urgency_hits:
            reasons.append(f"Tin nhắn có dấu hiệu ép chuyển gấp ({', '.join(urgency_hits[:3])}).")
        title = f"KỊCH BẢN #5 — NGHI GIẢ NCC ĐỔI STK ({canonical_supplier})!"
        summary = "Tạm dừng 15s xác minh qua số liên hệ cũ; giữ nguyên nghĩa vụ trả trên CFO."

    elif is_new_vendor_urgent:
        decision = "HOLD"
        score = 84.0
        layer = "text_l3"
        pause_seconds = 15
        scenario_code = "new_vendor_urgent_scam"
        can_report_red = True
        if linked_inv is not None and linked_inv.status in ("pending", "partial"):
            linked_inv.status = "on_hold_verification"
        reasons = [
            f"Đối tác mới '{supplier}' chưa có lịch sử giao dịch tại quán.",
            f"Tin nhắn thúc ép chuyển tiền bất thường ({', '.join(urgency_hits[:3])}).",
        ]
        title = "DIGITAL PAUSE 15s: Đối tác mới kèm tin nhắn thúc ép"
        summary = "Tạm dừng vì ngôn ngữ ép chuyển tiền bất thường."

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
        fuzzy_target_amt = float(linked_inv.amount) if linked_inv is not None else req_amt
        fuzzy_match = _find_fuzzy_duplicate_paid_invoice(
            all_invoices,
            canonical_supplier,
            fuzzy_target_amt,
            exclude_invoice_id=linked_inv.id if linked_inv is not None else None,
        )

        prior_period = getattr(fuzzy_match, "billing_period", "") if fuzzy_match else ""
        is_distinct_new_period = bool(fuzzy_match and req_period and prior_period and req_period != prior_period)

        # Look at days since fuzzy_match paid
        days_since_paid = 999
        if fuzzy_match and fuzzy_match.paid_date:
            try:
                days_since_paid = max(0, (cur_date - datetime.strptime(fuzzy_match.paid_date, "%Y-%m-%d").date()).days)
            except ValueError:
                days_since_paid = 999

        is_unconfirmed_fuzzy_dup = bool(
            fuzzy_match is not None
            and not is_distinct_new_period
            and days_since_paid <= 10
            and (
                linked_inv is None
                or (
                    float(getattr(linked_inv, "paid_amount", 0.0) or 0.0) <= 0.0
                    and not _has_confirmed_new_obligation(db, merchant.id, linked_inv.id)
                )
            )
        )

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
            elif is_unconfirmed_fuzzy_dup:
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
                    f"LỆCH HỒ SƠ NCC: {canonical_supplier} luôn dùng {', '.join(trusted_accounts)} nhưng yêu cầu mới trỏ sang '{acct}' ({holder or 'Không rõ'}).",
                    "Nguyên tắc dòng tiền: Tạm giữ xác minh nhưng VẪN GIỮ KHOẢN NỢ trong dự báo 14 ngày, chưa ghi là đã thanh toán.",
                ]
                if linked_inv is not None and supplier and not _vendor_name_matches(supplier, canonical_supplier):
                    reasons.append("Tên NCC trong yêu cầu khác với hóa đơn gốc trong sổ CFO.")
                if urgency_hits:
                    reasons.append(f"Tin nhắn có dấu hiệu ép chuyển gấp ({', '.join(urgency_hits[:3])}).")
                title = f"KỊCH BẢN #5 — NGHI GIẢ NCC ĐỔI STK ({canonical_supplier})!"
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
                "supplier_name": canonical_supplier,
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
                "request_message": payload.request_message,
                "trusted_accounts": trusted_accounts,
                "trusted_holders": trusted_holders,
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

    if red is None:
        network_label = "Nhãn Xanh trên mạng MoMo (Chưa bị tố cáo)"
    elif red.status == "pending":
        network_label = "Đang chờ Admin MoMo duyệt Nhãn Đỏ"
    elif red.status == "rejected":
        network_label = "Đã từng báo cáo · Admin MoMo đã bác bỏ (chưa gắn Nhãn Đỏ)"
    else:
        network_label = f"Trạng thái Nhãn Đỏ: {red.status}"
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

    # 3. Build Vendor Memory from verified LedgerEntry + paid SupplierInvoice (no unverified/Red-Label poisoning)
    mem = _build_trusted_vendor_memory(db, merchant.id, supplier, exclude_invoice_id=inv.id)
    trusted_accounts = mem["trusted_accounts"]
    trusted_holders = mem["trusted_holders"]
    past_amounts: List[float] = mem["past_amounts"]
    latest_trusted_acct = mem["latest_trusted_acct"]
    latest_trusted_holder = mem["latest_trusted_holder"]
    latest_trusted_bank = mem["latest_trusted_bank"]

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

    # Defense-in-depth Red Label check in case acct was populated by auto-fill
    if decision is None and acct:
        red_after_fill = (
            db.query(RedLabelCandidate)
            .filter(RedLabelCandidate.account_number == acct, RedLabelCandidate.status == "approved")
            .first()
        )
        if red_after_fill is not None:
            inv.status = "on_hold_verification"
            decision = "HOLD"
            score = 100.0
            sc = "red_label_blocked"
            title = f"Chặn tài khoản cảnh báo lừa đảo: {acct}"
            summary = f"Khoản phải trả mới cho {supplier} ({req_amt:,.0f}đ) đang trỏ tới tài khoản bị chặn trên MoMo."
            reasons = [f"STK {acct} đã bị gắn Nhãn Đỏ toàn mạng MoMo ({red_after_fill.reason})."]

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


def verify_payable_before_direct_pay(
    db: Session,
    merchant: Merchant,
    user: User,
    inv: SupplierInvoice,
) -> bool:
    """Enforce server-side B2B checks on direct invoice payment & prevent Vendor Memory poisoning."""
    acct = (inv.account_number or "").strip()
    holder = (inv.account_holder or "").strip()
    supplier = (inv.supplier_name or "").strip()
    inv_code = (inv.invoice_code or "").strip()
    req_amt = float(inv.amount or 0.0)

    all_invoices = (
        db.query(SupplierInvoice)
        .filter(SupplierInvoice.merchant_id == merchant.id, SupplierInvoice.id != inv.id)
        .all()
    )
    mem = _build_trusted_vendor_memory(db, merchant.id, supplier, exclude_invoice_id=inv.id)
    trusted_accounts: List[str] = mem["trusted_accounts"]
    trusted_holders: List[str] = mem["trusted_holders"]

    existing_events = (
        db.query(RiskEvent)
        .filter(RiskEvent.merchant_id == merchant.id, RiskEvent.scenario == "b2b_impersonation")
        .order_by(RiskEvent.id.desc())
        .all()
    )
    has_approved_event = False
    has_pending_for_inv = False
    for ev in existing_events:
        try:
            ctx = json.loads(ev.context_json or "{}")
        except ValueError:
            ctx = {}
        if ctx.get("invoice_id") != inv.id:
            continue
        if ev.owner_feedback == "pending" and ev.decision in ("HOLD", "CAUTION"):
            has_pending_for_inv = True
        ctx_acct = (ctx.get("account_number") or "").strip()
        if (not acct or not ctx_acct or ctx_acct == acct) and (
            ev.decision == "ALLOW" or ev.owner_feedback == "false_positive"
        ):
            has_approved_event = True

    # 1. Exact duplicate check against already-paid invoice with identical code
    if inv_code and not has_approved_event:
        exact_paid = next(
            (i for i in all_invoices if i.status == "paid" and i.invoice_code.strip().upper() == inv_code.upper()),
            None,
        )
        if exact_paid is not None:
            inv.status = "on_hold_verification"
            if not has_pending_for_inv:
                msg = f"Mã {exact_paid.invoice_code} của {exact_paid.supplier_name} đã trả ngày {exact_paid.paid_date}."
                db.add(
                    RiskEvent(
                        merchant_id=merchant.id,
                        scenario="b2b_impersonation",
                        decision="HOLD",
                        risk_score=99.0,
                        layer_triggered="rule_l1",
                        title=f"Nghi trùng hóa đơn đã thanh toán ({exact_paid.invoice_code})",
                        summary=msg,
                        reasons_json=json.dumps([msg], ensure_ascii=False),
                        context_json=json.dumps(
                            {
                                "scenario_code": "scenario_1_exact_duplicate_paid",
                                "invoice_id": inv.id,
                                "invoice_code": inv.invoice_code,
                                "supplier_name": supplier,
                                "account_number": acct,
                                "account_holder": holder,
                                "bank_name": (inv.bank_name or "").strip(),
                                "amount": req_amt,
                                "avoided_duplicate_amount": req_amt,
                                "trusted_accounts": trusted_accounts,
                                "trusted_holders": trusted_holders,
                            },
                            ensure_ascii=False,
                        ),
                        created_by_user_id=user.id,
                    )
                )
            db.commit()
            write_audit_log(
                db,
                actor_email=user.email,
                actor_role=user.role,
                merchant_id=merchant.id,
                action="PAY_BLOCKED_DUPLICATE",
                resource=f"/api/v1/cfo/invoices/{inv.id}/pay",
                status_code=409,
                detail=f"Chặn thanh toán hóa đơn {inv.invoice_code} nghi trùng mã đã trả.",
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Hóa đơn {inv.invoice_code} trùng mã đã thanh toán ({exact_paid.paid_date}). Vui lòng kiểm tra tại mục An toàn.",
            )

    # 1b. Unconfirmed fuzzy duplicate check against recently paid invoice (#2)
    if float(getattr(inv, "paid_amount", 0.0) or 0.0) <= 0.0 and not _has_confirmed_new_obligation(db, merchant.id, inv.id):
        fuzzy_match = _find_fuzzy_duplicate_paid_invoice(all_invoices, supplier, req_amt, exclude_invoice_id=inv.id)
        if fuzzy_match is not None:
            req_period = (getattr(inv, "billing_period", "") or "").strip()
            prior_period = (getattr(fuzzy_match, "billing_period", "") or "").strip()
            is_distinct_new_period = bool(req_period and prior_period and req_period != prior_period)
            cur_date = get_settings().today
            days_since_paid = 999
            if fuzzy_match.paid_date:
                try:
                    days_since_paid = max(0, (cur_date - datetime.strptime(fuzzy_match.paid_date, "%Y-%m-%d").date()).days)
                except ValueError:
                    days_since_paid = 999
            if not is_distinct_new_period and days_since_paid <= 10:
                if not has_pending_for_inv:
                    msg = f"Khoản mới {req_amt:,.0f}đ giống hóa đơn {fuzzy_match.invoice_code} đã trả cách đây {days_since_paid} ngày."
                    db.add(
                        RiskEvent(
                            merchant_id=merchant.id,
                            scenario="b2b_impersonation",
                            decision="CAUTION",
                            risk_score=68.0,
                            layer_triggered="rule_l1",
                            title=f"Nghi trùng khoản đã trả ({fuzzy_match.invoice_code})",
                            summary=msg,
                            reasons_json=json.dumps([msg], ensure_ascii=False),
                            context_json=json.dumps(
                                {
                                    "scenario_code": "scenario_2_fuzzy_duplicate",
                                    "invoice_id": inv.id,
                                    "invoice_code": inv.invoice_code,
                                    "billing_period": req_period,
                                    "supplier_name": supplier,
                                    "account_number": acct,
                                    "account_holder": holder,
                                    "bank_name": (inv.bank_name or "").strip(),
                                    "amount": req_amt,
                                    "avoided_duplicate_amount": req_amt,
                                    "matched_prior_invoice": {
                                        "invoice_id": fuzzy_match.id,
                                        "invoice_code": fuzzy_match.invoice_code,
                                        "supplier_name": fuzzy_match.supplier_name,
                                        "amount": float(fuzzy_match.amount),
                                        "paid_date": fuzzy_match.paid_date,
                                        "billing_period": prior_period,
                                    },
                                    "trusted_accounts": trusted_accounts,
                                    "trusted_holders": trusted_holders,
                                },
                                ensure_ascii=False,
                            ),
                            created_by_user_id=user.id,
                        )
                    )
                db.commit()
                write_audit_log(
                    db,
                    actor_email=user.email,
                    actor_role=user.role,
                    merchant_id=merchant.id,
                    action="PAY_BLOCKED_FUZZY_DUPLICATE",
                    resource=f"/api/v1/cfo/invoices/{inv.id}/pay",
                    status_code=409,
                    detail=f"Chặn thanh toán hóa đơn {inv.invoice_code} nghi trùng mờ với {fuzzy_match.invoice_code}.",
                )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Khoản phải trả nghi trùng với hóa đơn đã thanh toán gần đây. Vui lòng chọn 'Xác nhận đợt mới' hoặc 'Hủy yêu cầu trùng' tại mục An toàn trước khi chi tiền.",
                )

    # 2. Known supplier using an unverified/changed destination account
    if trusted_accounts and acct and acct not in trusted_accounts and not has_approved_event:
        inv.status = "on_hold_verification"
        if not has_pending_for_inv:
            msg = f"Khoản trả {req_amt:,.0f}đ trỏ sang tài khoản lạ {acct} (chưa xác minh qua An toàn)."
            db.add(
                RiskEvent(
                    merchant_id=merchant.id,
                    scenario="b2b_impersonation",
                    decision="HOLD",
                    risk_score=90.0,
                    layer_triggered="rule_l1",
                    title=f"Người nhận đã thay đổi: {supplier}",
                    summary=msg,
                    reasons_json=json.dumps([msg], ensure_ascii=False),
                    context_json=json.dumps(
                        {
                            "scenario_code": "scenario_5_b2b_impersonation",
                            "invoice_id": inv.id,
                            "invoice_code": inv.invoice_code,
                            "supplier_name": supplier,
                            "account_number": acct,
                            "account_holder": holder,
                            "bank_name": (inv.bank_name or "").strip(),
                            "amount": req_amt,
                            "trusted_accounts": trusted_accounts,
                            "trusted_holders": trusted_holders,
                        },
                        ensure_ascii=False,
                    ),
                    created_by_user_id=user.id,
                )
            )
        db.commit()
        write_audit_log(
            db,
            actor_email=user.email,
            actor_role=user.role,
            merchant_id=merchant.id,
            action="PAY_BLOCKED_UNVERIFIED_VENDOR",
            resource=f"/api/v1/cfo/invoices/{inv.id}/pay",
            status_code=409,
            detail=f"Chặn thanh toán STK lạ {acct} của {supplier} vì chưa xác minh.",
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tài khoản nhận chưa khớp lịch sử nhà cung cấp. Vui lòng kiểm tra và xác minh tại mục An toàn trước khi thanh toán.",
        )

    # Only mark ledger entry as verified vendor when destination account is genuinely trusted or explicitly approved
    return bool(acct and ((acct in trusted_accounts) or has_approved_event))


def _event_exec_scope(merchant_id: str, event_id: int, action: str) -> str:
    raw = f"sh_ev:{merchant_id}:{event_id}:{action}"
    return raw if len(raw) <= 64 else f"sh_ev:{event_id}:{action}"[:64]


def _resolve_risk_event_once(db: Session, merchant: Merchant, ev: RiskEvent, action: str, ctx: Dict[str, Any]) -> str:
    exec_scope = _event_exec_scope(merchant.id, ev.id, action)
    executed = ctx.get("executed_actions") or {}
    if action in executed or lookup_idempotent_response(db, "once", exec_scope) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Giao dịch cho sự kiện này đã được thực hiện trước đó. Vui lòng kiểm tra lại để tạo lượt thanh toán mới.",
        )
    return exec_scope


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
    if ev.scenario != "b2b_impersonation":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Thao tác này chỉ áp dụng cho sự kiện kiểm tra nhà cung cấp B2B.",
        )

    action_scope = f"shield_vendor_action:{merchant.id}:{payload.risk_event_id}:{payload.action}"
    cached_action = lookup_idempotent_response(db, payload.idempotency_key, action_scope)
    if cached_action is not None:
        return cached_action["body"]

    ctx = json.loads(ev.context_json or "{}")
    sc_ev = str(ctx.get("scenario_code") or "").strip()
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
        already_rewarded = bool(ctx.get("score_rewarded"))
        was_pending = ev.owner_feedback == "pending"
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

        if was_pending and not already_rewarded:
            merchant.transparency_score = min(100.0, float(merchant.transparency_score or 80.0) + 1.0)
            ctx["score_rewarded"] = True
            ev.context_json = json.dumps(ctx, ensure_ascii=False)
        db.commit()

        msg = f"Đã đẩy STK {acct} lên Hàng đợi Nhãn Đỏ của Admin MoMo (vẫn giữ nguyên khoản nợ trên CFO chờ STK chuẩn)!"
        write_audit_log(db, user.email, user.role, "REPORT_RED_LABEL", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        resp = {
            "ok": True,
            "action": "report_red_label",
            "message": msg,
            "red_label_status": cand.status,
            "dashboard": get_cfo_dashboard(db, merchant),
        }
        save_idempotent_response(db, payload.idempotency_key, action_scope, 200, resp)
        return resp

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
        if ev.owner_feedback not in ("confirmed_fraud", "resolved"):
            ev.owner_feedback = "pending"
        db.commit()
        msg = "Đã giữ lại khoản phải trả chờ xác minh. Tiền chưa chuyển."
        write_audit_log(db, user.email, user.role, "HOLD_FOR_VERIFICATION", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        resp = {
            "ok": True,
            "action": "hold_for_verification",
            "message": msg,
            "dashboard": get_cfo_dashboard(db, merchant),
        }
        save_idempotent_response(db, payload.idempotency_key, action_scope, 200, resp)
        return resp

    if payload.action == "release_hold_to_original":
        if sc_ev in ("scenario_1_exact_duplicate_paid", "scenario_2_fuzzy_duplicate"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Hóa đơn nghi trùng không thể mở lại theo tài khoản cũ — vui lòng chọn Hủy yêu cầu trùng.",
            )
        if invoice_id:
            inv = (
                db.query(SupplierInvoice)
                .filter(SupplierInvoice.id == int(invoice_id), SupplierInvoice.merchant_id == merchant.id)
                .first()
            )
            if inv is not None and inv.status == "on_hold_verification":
                mem = _build_trusted_vendor_memory(db, merchant.id, inv.supplier_name, exclude_invoice_id=inv.id)
                cur_acct = (inv.account_number or "").strip()
                is_cur_trusted = bool(
                    cur_acct
                    and cur_acct in mem["trusted_accounts"]
                    and cur_acct not in mem["approved_red_accts"]
                )
                if not is_cur_trusted:
                    if mem["latest_trusted_acct"]:
                        inv.account_number = mem["latest_trusted_acct"]
                        if mem["latest_trusted_holder"]:
                            inv.account_holder = mem["latest_trusted_holder"]
                        if mem["latest_trusted_bank"]:
                            inv.bank_name = mem["latest_trusted_bank"]
                    else:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail="Chưa có tài khoản gốc đã xác thực của nhà cung cấp để khôi phục.",
                        )
                inv.status = "partial" if float(getattr(inv, "paid_amount", 0.0) or 0.0) > 0 else "pending"
        if ev.owner_feedback == "pending":
            ev.owner_feedback = "confirmed_fraud"
        db.commit()
        msg = "Đã hủy yêu cầu đổi người nhận và mở lại thanh toán theo tài khoản gốc đã lưu."
        write_audit_log(db, user.email, user.role, "RELEASE_HOLD_TO_ORIGINAL", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        resp = {
            "ok": True,
            "action": "release_hold_to_original",
            "message": msg,
            "dashboard": get_cfo_dashboard(db, merchant),
        }
        save_idempotent_response(db, payload.idempotency_key, action_scope, 200, resp)
        return resp

    if payload.action == "reject_duplicate":
        if sc_ev not in ("scenario_1_exact_duplicate_paid", "scenario_2_fuzzy_duplicate"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Thao tác 'Hủy yêu cầu trùng' chỉ áp dụng cho cảnh báo trùng hóa đơn.",
            )
        already_rewarded = bool(ctx.get("score_rewarded"))
        was_pending = ev.owner_feedback == "pending"
        ev.owner_feedback = "confirmed_fraud"
        if invoice_id:
            inv = (
                db.query(SupplierInvoice)
                .filter(SupplierInvoice.id == int(invoice_id), SupplierInvoice.merchant_id == merchant.id)
                .first()
            )
            if inv is not None and inv.status != "paid":
                inv.status = "duplicate_rejected"
            sibling_evs = (
                db.query(RiskEvent)
                .filter(
                    RiskEvent.merchant_id == merchant.id,
                    RiskEvent.scenario == "b2b_impersonation",
                    RiskEvent.owner_feedback == "pending",
                    RiskEvent.id != ev.id,
                )
                .all()
            )
            for sib in sibling_evs:
                try:
                    sib_ctx = json.loads(sib.context_json or "{}")
                except ValueError:
                    sib_ctx = {}
                if sib_ctx.get("invoice_id") == int(invoice_id) and sib_ctx.get("scenario_code") in (
                    "scenario_1_exact_duplicate_paid",
                    "scenario_2_fuzzy_duplicate",
                ):
                    sib.owner_feedback = "confirmed_fraud"
        if was_pending and not already_rewarded:
            merchant.transparency_score = min(100.0, float(merchant.transparency_score or 80.0) + 1.0)
            ctx["score_rewarded"] = True
            ev.context_json = json.dumps(ctx, ensure_ascii=False)
        db.commit()
        msg = f"Đã chặn & từ chối yêu cầu trùng lặp ({req_amt:,.0f}đ) — bảo toàn số dư & sổ thuế!"
        write_audit_log(db, user.email, user.role, "REJECT_DUPLICATE_INVOICE", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        resp = {
            "ok": True,
            "action": "reject_duplicate",
            "avoided_amount": req_amt,
            "message": msg,
            "dashboard": get_cfo_dashboard(db, merchant),
        }
        save_idempotent_response(db, payload.idempotency_key, action_scope, 200, resp)
        return resp

    if payload.action == "pay_confirmed_only":
        if sc_ev != "scenario_7_over_invoiced_dispute":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Thao tác 'Trả đúng phần xác nhận' chỉ áp dụng cho cảnh báo đòi vượt giá trị hóa đơn (Kịch bản #7).",
            )
        if not invoice_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Thiếu hóa đơn CFO liên kết.")
        inv = (
            db.query(SupplierInvoice)
            .filter(SupplierInvoice.id == int(invoice_id), SupplierInvoice.merchant_id == merchant.id)
            .first()
        )
        if inv is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hóa đơn CFO.")
        if inv.status == "on_hold_verification":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Hóa đơn đang tạm giữ xác minh, không thể dùng thao tác trả phần xác nhận.",
            )
        disp_val = float(ctx.get("disputed_amount") or getattr(inv, "disputed_amount", 0.0) or 0.0)
        rem_confirmed = max(0.0, float(inv.amount) - float(getattr(inv, "paid_amount", 0.0) or 0.0))
        exec_scope = _resolve_risk_event_once(db, merchant, ev, "pay_confirmed_only", ctx)
        idem = f"shield-confirmed-{ev.id}-{inv.id}"
        try:
            reserve_idempotent_key(db, "once", exec_scope, 200)
            ctx.setdefault("executed_actions", {})["pay_confirmed_only"] = {"at": now_str}
            ev.context_json = json.dumps(ctx, ensure_ascii=False)
            ev.owner_feedback = "resolved"
            if disp_val > 0:
                inv.disputed_amount = disp_val
            pay_res = pay_payable(
                db,
                merchant,
                user,
                inv.id,
                idempotency_key=idem,
                pay_amount=rem_confirmed,
                payment_channel=pay_ch,
                allow_on_hold=False,
            )
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Giao dịch cho sự kiện này đã được thực hiện trước đó. Vui lòng kiểm tra lại để tạo lượt thanh toán mới.",
            )
        except HTTPException:
            db.rollback()
            raise
        msg = f"Đã thanh toán đúng phần xác nhận {rem_confirmed:,.0f}đ; phần chênh lệch tranh chấp vẫn được tách riêng chờ chứng từ."
        write_audit_log(db, user.email, user.role, "PAY_CONFIRMED_ONLY", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        resp = {
            "ok": True,
            "action": "pay_confirmed_only",
            "message": msg,
            "receipt": _build_receipt(inv, pay_res),
            "dashboard": pay_res["dashboard"],
        }
        save_idempotent_response(db, payload.idempotency_key, action_scope, 200, resp)
        return resp

    if payload.action == "resolve_dispute_reject":
        if sc_ev != "scenario_7_over_invoiced_dispute":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Thao tác 'Từ chối phần vượt' chỉ áp dụng cho cảnh báo đòi vượt giá trị hóa đơn (Kịch bản #7).",
            )
        if not invoice_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Thiếu hóa đơn CFO liên kết.")
        inv = (
            db.query(SupplierInvoice)
            .filter(SupplierInvoice.id == int(invoice_id), SupplierInvoice.merchant_id == merchant.id)
            .first()
        )
        if inv is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hóa đơn CFO.")
        disp_val = float(getattr(inv, "disputed_amount", 0.0) or 0.0)
        inv.disputed_amount = 0.0
        ev.owner_feedback = "resolved"
        db.commit()
        msg = f"Đã từ chối & đóng phần chênh lệch tranh chấp ({disp_val:,.0f}đ) cho {inv.supplier_name}."
        write_audit_log(db, user.email, user.role, "RESOLVE_DISPUTE_REJECT", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        resp = {
            "ok": True,
            "action": "resolve_dispute_reject",
            "message": msg,
            "dashboard": get_cfo_dashboard(db, merchant),
        }
        save_idempotent_response(db, payload.idempotency_key, action_scope, 200, resp)
        return resp

    if payload.action == "resolve_dispute_pay":
        if sc_ev != "scenario_7_over_invoiced_dispute":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Thao tác 'Trả phần chênh lệch' chỉ áp dụng cho cảnh báo đòi vượt giá trị hóa đơn (Kịch bản #7).",
            )
        if not invoice_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Thiếu hóa đơn CFO liên kết.")
        inv = (
            db.query(SupplierInvoice)
            .filter(SupplierInvoice.id == int(invoice_id), SupplierInvoice.merchant_id == merchant.id)
            .first()
        )
        if inv is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hóa đơn CFO.")
        if inv.status == "on_hold_verification":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Hóa đơn đang tạm giữ xác minh người nhận — không thể giải ngân phần tranh chấp cho tới khi xử lý xong cảnh báo giữ xác minh.",
            )
        if inv.status in ("duplicate_rejected", "cancelled"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Hóa đơn đã bị hủy/từ chối trùng — không thể giải ngân phần tranh chấp.",
            )
        newer_pending_holds = (
            db.query(RiskEvent)
            .filter(
                RiskEvent.merchant_id == merchant.id,
                RiskEvent.scenario == "b2b_impersonation",
                RiskEvent.decision == "HOLD",
                RiskEvent.owner_feedback == "pending",
                RiskEvent.id > ev.id,
            )
            .all()
        )
        for h_ev in newer_pending_holds:
            try:
                h_ctx = json.loads(h_ev.context_json or "{}")
            except ValueError:
                h_ctx = {}
            if h_ctx.get("invoice_id") == inv.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Hóa đơn đang có cảnh báo tạm giữ mới hơn chưa xử lý — không thể giải ngân từ tranh chấp cũ.",
                )
        disp_val = float(getattr(inv, "disputed_amount", 0.0) or 0.0)
        if disp_val <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Không còn phần chênh lệch tranh chấp cần thanh toán.")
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
                write_audit_log(
                    db,
                    actor_email=user.email,
                    actor_role=user.role,
                    merchant_id=merchant.id,
                    action="PAY_BLOCKED_RED_LABEL",
                    resource="/api/v1/shield/vendor-action",
                    status_code=403,
                    detail=f"Chặn thanh toán phần tranh chấp vào STK {inv.account_number} dính Nhãn Đỏ.",
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Chặn thanh toán khẩn cấp: STK {inv.account_number} đã bị gắn Nhãn Đỏ toàn mạng MoMo ({red.reason}).",
                )
        exec_scope = _resolve_risk_event_once(db, merchant, ev, "resolve_dispute_pay", ctx)
        idem = f"shield-dispute-pay-{ev.id}-{inv.id}"
        try:
            reserve_idempotent_key(db, "once", exec_scope, 200)
            ctx.setdefault("executed_actions", {})["resolve_dispute_pay"] = {"at": now_str}
            ev.context_json = json.dumps(ctx, ensure_ascii=False)
            inv.amount = round(float(inv.amount) + disp_val, 2)
            inv.disputed_amount = 0.0
            inv.status = "partial"
            ev.owner_feedback = "resolved"
            db.flush()
            pay_res = pay_payable(
                db,
                merchant,
                user,
                inv.id,
                idempotency_key=idem,
                pay_amount=disp_val,
                payment_channel=pay_ch,
                allow_on_hold=False,
            )
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Giao dịch cho sự kiện này đã được thực hiện trước đó. Vui lòng kiểm tra lại để tạo lượt thanh toán mới.",
            )
        except HTTPException:
            db.rollback()
            raise
        msg = f"Đã xác nhận chứng từ bổ sung & thanh toán phần chênh lệch {disp_val:,.0f}đ cho {inv.supplier_name}."
        write_audit_log(db, user.email, user.role, "RESOLVE_DISPUTE_PAY", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        resp = {
            "ok": True,
            "action": "resolve_dispute_pay",
            "message": msg,
            "receipt": _build_receipt(inv, pay_res),
            "dashboard": pay_res["dashboard"],
        }
        save_idempotent_response(db, payload.idempotency_key, action_scope, 200, resp)
        return resp

    if payload.action == "confirm_new_obligation":
        if sc_ev != "scenario_2_fuzzy_duplicate":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Thao tác 'Xác nhận đợt mới' chỉ áp dụng cho cảnh báo nghi trùng mờ (Kịch bản #2).",
            )
        ev.owner_feedback = "false_positive"
        if invoice_id:
            sibling_evs = (
                db.query(RiskEvent)
                .filter(
                    RiskEvent.merchant_id == merchant.id,
                    RiskEvent.scenario == "b2b_impersonation",
                    RiskEvent.owner_feedback == "pending",
                    RiskEvent.id != ev.id,
                )
                .all()
            )
            for sib in sibling_evs:
                try:
                    sib_ctx = json.loads(sib.context_json or "{}")
                except ValueError:
                    sib_ctx = {}
                if sib_ctx.get("invoice_id") == int(invoice_id) and sib_ctx.get("scenario_code") == "scenario_2_fuzzy_duplicate":
                    sib.owner_feedback = "false_positive"
        db.commit()
        msg = "Đã xác nhận đây là đợt nhập hàng/nghĩa vụ mới (không phải trùng) và ghi nhận giảm báo nhầm."
        write_audit_log(db, user.email, user.role, "CONFIRM_NEW_OBLIGATION", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        resp = {"ok": True, "action": "confirm_new_obligation", "message": msg, "dashboard": get_cfo_dashboard(db, merchant)}
        save_idempotent_response(db, payload.idempotency_key, action_scope, 200, resp)
        return resp

    # verify_and_pay (Scenario #3 partial, #6 verified bank switch, or explicitly verified #5)
    if sc_ev == "red_label_blocked":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản nhận đã bị gắn Nhãn Đỏ toàn mạng MoMo, không thể xác minh để chuyển tiền.",
        )
    if sc_ev == "scenario_1_exact_duplicate_paid":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hóa đơn trùng mã đã thanh toán — không thể xác minh để trả lại.",
        )
    if sc_ev == "scenario_7_over_invoiced_dispute":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hóa đơn đang chênh lệch số tiền — hãy chọn 'Trả đúng phần xác nhận'.",
        )
    if sc_ev == "scenario_2_fuzzy_duplicate" and ev.owner_feedback != "false_positive":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hóa đơn nghi trùng mờ — vui lòng xác nhận đợt mới hoặc hủy yêu cầu trùng trước.",
        )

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
        target_acct = acct or (inv.account_number or "").strip()
        if target_acct:
            red = (
                db.query(RedLabelCandidate)
                .filter(
                    RedLabelCandidate.account_number == target_acct,
                    RedLabelCandidate.status == "approved",
                )
                .first()
            )
            if red is not None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Chặn thanh toán khẩn cấp: STK {target_acct} đã bị gắn Nhãn Đỏ toàn mạng MoMo ({red.reason}).",
                )
        exec_scope = _resolve_risk_event_once(db, merchant, ev, "verify_and_pay", ctx)
        try:
            reserve_idempotent_key(db, "once", exec_scope, 200)
            ctx.setdefault("executed_actions", {})["verify_and_pay"] = {"at": now_str}
            ev.context_json = json.dumps(ctx, ensure_ascii=False)
            ev.owner_feedback = "false_positive" if sc_ev == "scenario_6_valid_bank_switch" else "resolved"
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
            idem = f"shield-verify-{ev.id}-{inv.id}"
            pay_res = pay_payable(
                db,
                merchant,
                user,
                inv.id,
                idempotency_key=idem,
                pay_amount=pay_now,
                payment_channel=pay_ch,
                allow_on_hold=True,
            )
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Giao dịch cho sự kiện này đã được thực hiện trước đó. Vui lòng kiểm tra lại để tạo lượt thanh toán mới.",
            )
        except HTTPException:
            db.rollback()
            raise
        dash = pay_res["dashboard"]
        receipt = _build_receipt(inv, pay_res)
        msg = f"Đã xác minh & thanh toán {pay_now:,.0f}đ cho {inv.supplier_name} (cập nhật hồ sơ & sổ CFO)!"
    else:
        if acct:
            red = (
                db.query(RedLabelCandidate)
                .filter(RedLabelCandidate.account_number == acct, RedLabelCandidate.status == "approved")
                .first()
            )
            if red is not None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Chặn khẩn cấp: STK {acct} đã bị gắn Nhãn Đỏ toàn mạng MoMo ({red.reason}).",
                )
        ev.owner_feedback = "false_positive" if sc_ev == "scenario_6_valid_bank_switch" else "resolved"
        if acct:
            ctx["verified_trusted_profile"] = True
            ev.context_json = json.dumps(ctx, ensure_ascii=False)
            msg = f"Đã xác minh hợp lệ và lưu STK {acct} vào Hồ sơ NCC quen (chưa phát sinh chuyển tiền do chưa gắn hóa đơn)."
        else:
            msg = "Đã đóng cảnh báo xác minh (không có số tài khoản để lưu hồ sơ)."
        db.commit()
        dash = get_cfo_dashboard(db, merchant)

    write_audit_log(db, user.email, user.role, "VERIFY_AND_PAY_B2B", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
    resp = {"ok": True, "action": "verify_and_pay", "message": msg, "receipt": receipt, "dashboard": dash}
    save_idempotent_response(db, payload.idempotency_key, action_scope, 200, resp)
    return resp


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
    idempotency_key: str = "",
    idempotency_scope: str = "",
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

    clean_dest = dest_account_number.strip()
    if refund_channel != "cash" and not clean_dest:
        if not (orig is not None and orig.channel != "cash" and orig.account_number):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Hoàn tiền điện tử (MoMo QR / Chuyển khoản) bắt buộc phải có số tài khoản hoặc ví nhận hợp lệ.",
            )

    if idempotency_key and idempotency_scope:
        try:
            reserve_idempotent_key(db, idempotency_key, idempotency_scope, 200)
        except IntegrityError:
            db.rollback()
            for _ in range(3):
                db.expire_all()
                cached = lookup_idempotent_response(db, idempotency_key, idempotency_scope)
                if cached is not None and isinstance(cached.get("body"), dict) and "ok" in cached["body"]:
                    return {"_idempotent_replay": cached["body"]}
                time.sleep(0.02)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Yêu cầu hoàn tiền với khóa chống lặp này đang được xử lý.",
            )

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
        elif refund_channel != "cash":
            # Cash original order being refunded digitally requires owner review
            dest_matches_source = 0.5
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

    # Layer 1 Deterministic Order-Lifecycle Rules (Red Label + #8 + Mule-Trap + Orphan)
    red_dest = (
        db.query(RedLabelCandidate)
        .filter(RedLabelCandidate.account_number == clean_dest, RedLabelCandidate.status == "approved")
        .first()
        if clean_dest
        else None
    )
    l1_reasons: List[str] = []
    scenario_code = "refund_valid"
    if red_dest is not None:
        scenario_code = "red_label_blocked"
        l1_reasons.append(
            f"Chặn hoàn tiền khẩn cấp: STK {clean_dest} đã bị gắn Nhãn Đỏ toàn mạng MoMo ({red_dest.reason})."
        )
    if mule_trap_hit:
        if scenario_code == "refund_valid":
            scenario_code = "mule_trap_wrong_dest"
        src_desc = orig.account_number if (orig and orig.account_number) else "QR MoMo khách hàng"
        l1_reasons.append(
            f"Chặn bẫy hoàn sai nguồn: Đơn gốc thu qua {orig.channel} ({src_desc}), "
            f"nhưng yêu cầu hoàn ra {refund_channel} ({clean_dest or 'Tiền mặt'})."
        )
    if orig is not None and amount > remaining_refundable + 1.0:
        if scenario_code != "red_label_blocked":
            scenario_code = "scenario_8_refund_exceeds_remaining"
        l1_reasons.append(
            f"KỊCH BẢN #8 — VƯỢT SỐ CÒN ĐƯỢC HOÀN: Đơn #{orig.id} trị giá {float(orig.amount):,.0f}đ "
            f"(đã hoàn trước đó {already_refunded_on_order:,.0f}đ, chỉ còn tối đa {remaining_refundable:,.0f}đ) — chặn yêu cầu hoàn {amount:,.0f}đ!"
        )
    if orig is None:
        if scenario_code != "red_label_blocked":
            scenario_code = "orphan_refund"
        l1_reasons.append("Lệnh hoàn tiền KHÔNG gắn mã đơn gốc đối chiếu.")

    # Layer 2 Tabular ML + Exact TreeSHAP
    ml_res = score_refund_features(features)
    ml_score = float(ml_res["ml_score"])

    if red_dest is not None:
        decision = "HOLD"
        final_score = 100.0
        layer = "rule_l1"
    elif l1_reasons:
        decision = "HOLD"
        final_score = max(92.0, ml_score)
        layer = "hybrid" if ml_score >= 45.0 else "rule_l1"
    elif (
        ml_score >= 75.0
        or (smurf_cnt >= 3.0 and prior_order_refund_cnt == 0)
        or (smurf_cnt >= 2.0 and (features["is_unusual_device"] >= 1.0 or ml_score >= 50.0))
    ):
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
        if orig is not None and orig.channel == "cash" and refund_channel != "cash":
            decision = "CAUTION"
            final_score = max(52.0, ml_score)
            layer = "hybrid"
            scenario_code = "cash_to_digital_refund_review"
            l1_reasons.append(
                f"Đơn gốc #{orig.id} thu tiền mặt nhưng hoàn điện tử qua {refund_channel} ({clean_dest}) — chuyển Chủ quán đối chiếu."
            )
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
            holding_escrow = float(
                db.query(func.coalesce(func.sum(CustomerDeposit.amount), 0.0))
                .filter(CustomerDeposit.merchant_id == merchant.id, CustomerDeposit.status == "holding")
                .scalar()
                or 0.0
            )
            escrow = max(float(merchant.escrow_deposit_balance or 0.0), holding_escrow)
            spendable_wallet = max(0.0, float(merchant.wallet_balance) - escrow)
            if spendable_wallet < amount:
                db.rollback()
                if escrow > 0 and float(merchant.wallet_balance) >= amount:
                    detail_msg = (
                        f"Không thể chi lạm vào {escrow:,.0f}đ tiền cọc khách đang khóa cứng! "
                        f"Số dư khả dụng chỉ còn {spendable_wallet:,.0f}đ."
                    )
                else:
                    detail_msg = f"Số dư Ví khả dụng ({spendable_wallet:,.0f}đ) không đủ để thực hiện hoàn tiền."
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=detail_msg,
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
        if scenario_code == "cash_to_digital_refund_review":
            title = f"ĐỔI KÊNH HOÀN TIỀN MẶT → ĐIỆN TỬ {amount:,.0f}đ (Chờ Chủ duyệt)"
            summary = "Đơn gốc thu tiền mặt nhưng hoàn qua tài khoản — cho ghi nhận nhưng yêu cầu Chủ quán đối chiếu."
        else:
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
    has_sensitive = _detect_sensitive_data_request(text_low)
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
            elif cand.status == "rejected":
                cand.status = "pending"
                cand.risk_score = max(float(cand.risk_score), float(ev.risk_score))
                cand.reason = f"Chủ quán {merchant.name} báo cáo lại: {ev.title}"
                cand.updated_at = now_str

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
    b2b_events = (
        db.query(RiskEvent)
        .filter(RiskEvent.merchant_id == merchant.id, RiskEvent.scenario == "b2b_impersonation")
        .order_by(RiskEvent.id.desc())
        .all()
    )
    held_event_by_inv: Dict[int, Dict[str, Any]] = {}
    dispute_event_by_inv: Dict[int, int] = {}
    for ev in b2b_events:
        ser = _serialize_risk_event(ev)
        ctx = ser.get("context") or {}
        inv_id = ctx.get("invoice_id")
        if not inv_id:
            continue
        inv_id_int = int(inv_id)
        sc_ev = ctx.get("scenario_code") or ""
        if (
            inv_id_int not in held_event_by_inv
            and ser["decision"] in ("HOLD", "CAUTION")
            and ser["owner_feedback"] in ("pending", "confirmed_fraud")
        ):
            held_event_by_inv[inv_id_int] = ser
        if inv_id_int not in dispute_event_by_inv and sc_ev == "scenario_7_over_invoiced_dispute":
            dispute_event_by_inv[inv_id_int] = int(ev.id)

    invoices = (
        db.query(SupplierInvoice)
        .filter(SupplierInvoice.merchant_id == merchant.id)
        .order_by(SupplierInvoice.due_date.asc(), SupplierInvoice.id.desc())
        .all()
    )
    active_invoices = []
    paid_invoices = []
    disputed_invoices = []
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
            "billing_period": (getattr(i, "billing_period", "") or "").strip(),
            "account_number": i.account_number,
            "account_holder": i.account_holder,
            "bank_name": i.bank_name,
            "status": i.status,
            "paid_date": i.paid_date,
            "tax_doc_status": getattr(i, "tax_doc_status", "pending_doc"),
            "held_event": held_event_by_inv.get(i.id) if i.status == "on_hold_verification" else None,
            "dispute_event_id": dispute_event_by_inv.get(i.id),
        }
        if disp_amt > 0 and i.status not in ("duplicate_rejected", "cancelled"):
            disputed_total += disp_amt
            disputed_invoices.append(row)
        if i.status in ACTIVE_PAYABLE_STATUSES and rem_amt > 0:
            active_invoices.append(row)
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
    all_merchant_events = (
        db.query(RiskEvent)
        .filter(RiskEvent.merchant_id == merchant.id)
        .order_by(RiskEvent.id.desc())
        .all()
    )
    events_out = [_serialize_risk_event(e) for e in all_merchant_events[:20]]

    avoided_by_invoice: Dict[int, float] = {}
    fp_cnt = 0
    confirmed_cnt = 0
    for ev_row in all_merchant_events:
        if ev_row.owner_feedback != "false_positive" and (ev_row.decision == "HOLD" or ev_row.owner_feedback == "confirmed_fraud"):
            try:
                ctx = json.loads(ev_row.context_json or "{}")
            except ValueError:
                ctx = {}
            prior = ctx.get("matched_prior_invoice") or {}
            invoice_id = prior.get("invoice_id") or ctx.get("invoice_id")
            if invoice_id:
                avoided_by_invoice[invoice_id] = max(avoided_by_invoice.get(invoice_id, 0.0), float(ctx.get("avoided_duplicate_amount") or 0.0))
        if ev_row.owner_feedback == "false_positive":
            fp_cnt += 1
        elif ev_row.owner_feedback == "confirmed_fraud":
            confirmed_cnt += 1

    approved_red_cnt = db.query(RedLabelCandidate).filter(RedLabelCandidate.status == "approved").count()
    pending_red_cnt = db.query(RedLabelCandidate).filter(RedLabelCandidate.status == "pending").count()
    context_facts, _ = _build_merchant_context_facts(db, merchant)

    return {
        "merchant": {"id": merchant.id, "name": merchant.name, "refund_lock": bool(merchant.refund_lock)},
        "pending_invoices": active_invoices,
        "paid_invoices": paid_invoices,
        "disputed_invoices": disputed_invoices,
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
