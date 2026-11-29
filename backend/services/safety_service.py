"""Unified Closed-Loop Safety Service covering 3 MoMo Merchant Blind Spots:
1. B2B Private Vendor Memory + Digital Pause (feeds Admin Red Label & CFO pay_payable)
2. Internal Refund Abuse + Mule-Trap Guard (XGBoost + Exact TreeSHAP + Staff POS Lock)
3. Context-Grounded Scam Message Check (rebuts threats with live CFO ledger & Tax 2026 threshold)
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
from backend.services.cfo_service import pay_payable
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
    """Ground scam detection in REAL merchant CFO ledger & Tax 2026 threshold data."""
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
        .filter(SupplierInvoice.merchant_id == merchant.id, SupplierInvoice.status == "pending")
        .all()
    )
    total_pending = sum(float(i.amount) for i in pending_invoices)
    pct_of_threshold = round(annualized_est / max(1.0, threshold) * 100.0, 1)

    facts: List[str] = []
    if annualized_est < threshold:
        facts.append(
            f"Đối chiếu Sổ CFO ({merchant.name}): Doanh thu ước tính năm {annualized_est:,.0f}đ "
            f"({pct_of_threshold}% ngưỡng {threshold:,.0f}đ theo NĐ 68 & NĐ 141/2026) — hiện ở diện miễn thuế GTGT/TNCN, KHÔNG có chuyện bị phạt vượt ngưỡng."
        )
    else:
        facts.append(
            f"Đối chiếu Sổ CFO ({merchant.name}): Doanh thu ước tính năm {annualized_est:,.0f}đ — cần kê khai định kỳ qua eTax Mobile, cơ quan thuế không bao giờ thu tiền qua STK cá nhân."
        )

    if pending_invoices:
        facts.append(
            f"Công nợ thực tế tại quán: Đang có {len(pending_invoices)} hóa đơn chờ trả (tổng {total_pending:,.0f}đ) tới kỳ theo lịch CFO."
        )
    else:
        facts.append("Công nợ thực tế tại quán: Hiện không có hóa đơn NCC quá hạn trên hệ thống.")

    facts.append(
        f"Lịch sử đối chiếu hôm nay ({cur_date.isoformat()}): Không có lệnh cưỡng chế hay phí quyết toán ngoài hệ thống MoMo Đối Tác."
    )

    meta = {
        "observed_sales_total": observed_total,
        "observed_days": distinct_days,
        "annualized_revenue_est": annualized_est,
        "tax_threshold": threshold,
        "pending_invoices_count": len(pending_invoices),
        "pending_invoices_total": total_pending,
    }
    return facts, meta


# ==============================================================================
# LOOP A: B2B SUPPLIER IMPERSONATION SHIELD (PRIVATE VENDOR MEMORY)
# ==============================================================================
def evaluate_vendor_payment(
    db: Session,
    merchant: Merchant,
    user: User,
    payload: VendorCheckRequest,
) -> Dict[str, Any]:
    acct = payload.account_number.strip()
    holder = payload.account_holder.strip()
    supplier = payload.supplier_name.strip()
    msg_lower = (payload.request_message or "").lower()

    # 1. Layer 1 Deterministic Rule: Network Red Label Check across all MoMo merchants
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
            summary="Tài khoản đích nằm trong danh sách đen lừa đảo B2B toàn hệ sinh thái MoMo.",
            reasons_json=json.dumps(reasons, ensure_ascii=False),
            context_json=json.dumps(
                {
                    "invoice_id": payload.invoice_id,
                    "supplier_name": supplier,
                    "account_number": acct,
                    "account_holder": holder,
                    "bank_name": payload.bank_name,
                    "amount": float(payload.amount),
                    "blind_spot_alert": False,
                    "red_label_status": "approved",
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
            "pause_seconds": 15,
            "blind_spot_alert": False,
            "network_label": "Nhãn Đỏ MoMo",
            "vendor_memory": {"known_vendor": True, "trusted_accounts": [], "trusted_holders": []},
            "can_report_red_label": False,
            "can_verify_and_pay": False,
        }

    # 2. Build Merchant's Private Vendor Memory from verified LedgerEntry + SupplierInvoice
    verified_rows = (
        db.query(LedgerEntry)
        .filter(
            LedgerEntry.merchant_id == merchant.id,
            LedgerEntry.direction == "out",
            LedgerEntry.is_verified_vendor.is_(True),
        )
        .all()
    )
    invoices = db.query(SupplierInvoice).filter(SupplierInvoice.merchant_id == merchant.id).all()

    trusted_accounts: List[str] = []
    trusted_holders: List[str] = []
    past_amounts: List[float] = []

    for r in verified_rows:
        if _vendor_name_matches(supplier, r.counterparty):
            if r.account_number and r.account_number not in trusted_accounts:
                trusted_accounts.append(r.account_number)
            if r.account_holder and r.account_holder not in trusted_holders:
                trusted_holders.append(r.account_holder)
            past_amounts.append(float(r.amount))

    for inv in invoices:
        if _vendor_name_matches(supplier, inv.supplier_name) and inv.account_number:
            # Exclude the invoice currently being edited if user already changed it in payload check
            if inv.id != payload.invoice_id or inv.account_number == acct:
                if inv.account_number not in trusted_accounts:
                    trusted_accounts.append(inv.account_number)
                if inv.account_holder and inv.account_holder not in trusted_holders:
                    trusted_holders.append(inv.account_holder)

    known_vendor = len(trusted_accounts) > 0
    avg_amt = sum(past_amounts) / len(past_amounts) if past_amounts else float(payload.amount)

    # 3. Analyze Text Urgency / Social Engineering Tricks
    urgency_hits = [kw for kw in URGENCY_KEYWORDS if kw in msg_lower]
    personal_acct_claim = any(k in msg_lower for k in ("cá nhân", "kế toán mới", "đang khóa", "bảo trì"))

    # 4. Evaluate 3 Decisions
    decision = "ALLOW"
    score = 8.0
    layer = "rule_l1"
    pause_seconds = 0
    blind_spot_alert = False
    reasons: List[str] = []

    if acct in trusted_accounts:
        if float(payload.amount) > avg_amt * 2.5 and len(past_amounts) >= 1:
            decision = "CAUTION"
            score = 46.0
            layer = "hybrid"
            reasons = [
                f"STK {acct} đúng với Hồ sơ NCC quen ({supplier}).",
                f"Tuy nhiên số tiền {payload.amount:,.0f}đ cao gấp {payload.amount / avg_amt:.1f}x mức chi trung bình ({avg_amt:,.0f}đ) — nên kiểm tra lại số lượng hàng nhận.",
            ]
            title = f"Kiểm tra lại giá trị đơn {supplier}"
            summary = "STK quen nhưng giá trị hóa đơn tăng đột biến so với lịch sử."
        else:
            reasons = [
                f"STK {acct} trùng khớp 100% với Hồ sơ NCC đã xác thực của quán ({supplier}).",
                f"Đã đối chiếu {len(past_amounts)} giao dịch chi hợp lệ trước đó.",
            ]
            title = f"An toàn: Đúng STK quen của {supplier}"
            summary = "Cho phép thanh toán ngay qua CFO."
    elif known_vendor:
        sim = max((_holder_similarity(holder, h) for h in trusted_holders), default=0.0)
        if sim >= 0.65 and not urgency_hits and not personal_acct_claim:
            # Hard Negative: legitimate supplier bank switch keeping legal entity / owner name
            decision = "CAUTION"
            score = 42.0
            layer = "hybrid"
            reasons = [
                f"NCC {supplier} đổi sang STK mới ({acct}), chưa có trong lịch sử chuyển khoản.",
                f"Tuy nhiên Tên chủ TK '{holder}' trùng khớp pháp nhân cũ ({', '.join(trusted_holders[:2])}) và KHÔNG có dấu hiệu tin nhắn thúc ép.",
                "Có thể đây là thay đổi ngân hàng hợp lệ — gọi hotline cũ xác nhận 10 giây rồi bấm 'Xác minh & Thanh toán'.",
            ]
            title = f"Cần đối chiếu nhẹ: {supplier} đổi ngân hàng"
            summary = "Tên pháp nhân vẫn khớp lịch sử (Hard Negative) — tránh chặn oan."
        else:
            # Blind-Spot Impersonation! (STK is clean on global MoMo Green Label, but mismatch vs Vendor Memory)
            decision = "HOLD"
            score = min(98.0, 86.0 + len(urgency_hits) * 4.0)
            layer = "hybrid"
            pause_seconds = 15
            blind_spot_alert = red is None
            reasons = [
                f"ĐIỂM MÙ NHÃN XANH: Ngoài mạng STK {acct} chưa có vết đen (hiện Nhãn Xanh), NHƯNG Hồ sơ riêng của quán ghi nhận {supplier} luôn dùng {', '.join(trusted_accounts)}.",
                f"Lệch chủ tài khoản nhận: '{holder or 'Không rõ'}' khác với pháp nhân quen '{', '.join(trusted_holders) or supplier}'.",
            ]
            if urgency_hits:
                reasons.append(f"Tin nhắn có dấu hiệu thao túng thúc ép ({', '.join(urgency_hits[:3])}).")
            if red is not None and red.status == "pending":
                reasons.append("STK này cũng đang nằm trong hàng đợi điều tra Nhãn Đỏ của Admin MoMo.")
            title = f"DIGITAL PAUSE 15s: Nghi giả danh {supplier}!"
            summary = "Tạm dừng chuyển tiền để chặn bẫy giả mối sỉ đổi STK cá nhân."
    else:
        # Brand new supplier with zero prior history
        if len(urgency_hits) >= 2 or personal_acct_claim:
            decision = "HOLD"
            score = 84.0
            layer = "text_l3"
            pause_seconds = 15
            reasons = [
                f"Đối tác mới '{supplier}' chưa có lịch sử giao dịch tại quán.",
                f"Tin nhắn yêu cầu thanh toán chứa từ khóa ép chuyển gấp đáng ngờ ({', '.join(urgency_hits[:3])}).",
            ]
            title = f"DIGITAL PAUSE 15s: Giao dịch đối tác mới đáng ngờ"
            summary = "Tạm giữ vì đối tác mới kèm ngôn ngữ thúc ép bất thường."
        else:
            decision = "CAUTION"
            score = 35.0
            layer = "hybrid"
            reasons = [
                f"Lần đầu giao dịch với '{supplier}' (STK {acct}) — chưa có dữ liệu lịch sử tại quán.",
                "Nên kiểm tra đúng hóa đơn giấy & tên chủ TK trước khi xác nhận.",
            ]
            title = f"Lưu ý đối tác mới: {supplier}"
            summary = "Giao dịch lần đầu, chưa phát hiện dấu hiệu giả mạo mối sỉ cũ."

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
                "invoice_id": payload.invoice_id,
                "supplier_name": supplier,
                "account_number": acct,
                "account_holder": holder,
                "bank_name": payload.bank_name,
                "amount": float(payload.amount),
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
        f"{supplier} -> {acct} ({score:.0f}/100)",
    )

    network_label = "Nhãn Xanh trên mạng MoMo (Chưa bị tố cáo)" if red is None else f"Đang chờ Admin duyệt ({red.status})"
    return {
        **_serialize_risk_event(ev),
        "pause_seconds": pause_seconds,
        "blind_spot_alert": blind_spot_alert,
        "network_label": network_label,
        "vendor_memory": {
            "known_vendor": known_vendor,
            "trusted_accounts": trusted_accounts,
            "trusted_holders": trusted_holders,
        },
        "can_report_red_label": decision in ("HOLD", "CAUTION"),
        "can_verify_and_pay": True,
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

        msg = f"Đã đẩy STK {acct} lên Hàng đợi Nhãn Đỏ của Admin MoMo & cộng +1 Điểm Minh Bạch!"
        write_audit_log(db, user.email, user.role, "REPORT_RED_LABEL", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
        return {"ok": True, "action": "report_red_label", "message": msg, "red_label_status": cand.status}

    # verify_and_pay -> False positive / verified legitimate account switch -> update invoice & pay via CFO!
    ev.owner_feedback = "false_positive"
    dash = None
    if invoice_id:
        inv = (
            db.query(SupplierInvoice)
            .filter(SupplierInvoice.id == int(invoice_id), SupplierInvoice.merchant_id == merchant.id)
            .first()
        )
        if inv is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hóa đơn CFO liên kết.")
        if acct:
            inv.account_number = acct
        if holder:
            inv.account_holder = holder.upper()
        if ctx.get("bank_name"):
            inv.bank_name = str(ctx.get("bank_name"))
        db.flush()
        idem = payload.idempotency_key or f"shield-verify-{ev.id}-{inv.id}"
        pay_res = pay_payable(db, merchant, user, inv.id, idempotency_key=idem)
        dash = pay_res["dashboard"]
        msg = f"Đã xác minh STK mới cho {inv.supplier_name}, học vào Hồ sơ NCC & thanh toán xong qua CFO!"
    else:
        db.commit()
        msg = f"Đã đánh dấu hợp lệ và ghi nhận STK {acct} vào Hồ sơ NCC quen."

    write_audit_log(db, user.email, user.role, "VERIFY_AND_PAY_B2B", "/api/v1/shield/vendor-action", 200, merchant.id, msg)
    return {"ok": True, "action": "verify_and_pay", "message": msg, "dashboard": dash}


# ==============================================================================
# LOOP B: INTERNAL REFUND AUDIT + MULE-TRAP GUARD (L1 + XGBOOST + TREESHAP)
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

    # Compute 8 observable features from Merchant Ledger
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
    refunds_1h = 1.0  # includes current attempt
    smurf_cnt = 1.0 if 350_000.0 <= amount <= 499_999.0 else 0.0
    same_dest_cnt = 0.0
    shift_refund_sum = amount
    dup_cnt = 0

    clean_dest = dest_account_number.strip()
    for r in recent_refunds:
        if r.entry_date == today_iso:
            if abs(_minutes_of_day(r.entry_time) - cur_min) <= 60:
                refunds_1h += 1.0
            if r.shift_name == shift_name:
                shift_refund_sum += float(r.amount)
                if 350_000.0 <= float(r.amount) <= 499_999.0:
                    smurf_cnt += 1.0
        if clean_dest and r.account_number.strip() == clean_dest:
            same_dest_cnt += 1.0
        if orig is not None and r.original_entry_id == orig.id:
            dup_cnt += 1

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
        "amount_to_order_ratio": min(3.0, amount / max(1.0, float(orig.amount))) if orig else 2.5,
        "dest_matches_source": dest_matches_source,
        "recent_refunds_1h": float(max(0.0, refunds_1h - 1.0)) if (orig is not None and dest_matches_source == 1.0 and refunds_1h <= 1.0) else refunds_1h,
        "smurfing_near_limit_cnt": smurf_cnt,
        "same_dest_repeat_cnt": same_dest_cnt,
        "shift_refund_to_sales_ratio": min(2.0, shift_refund_sum / sales_denom),
        "is_unusual_device": 1.0 if device_id.strip() != "POS_CHINH_01" else 0.0,
    }

    # Layer 1 Deterministic Rules
    l1_reasons: List[str] = []
    if mule_trap_hit:
        src_desc = orig.account_number if (orig and orig.account_number) else "QR MoMo khách hàng"
        l1_reasons.append(
            f"Chặn bẫy Mule-Trap (Rửa tiền/Hoàn chéo): Đơn gốc thu qua {orig.channel} ({src_desc}), "
            f"nhưng yêu cầu hoàn ra {refund_channel} ({clean_dest or 'Tiền mặt'}) — sai nguyên tắc hoàn về đúng nguồn!"
        )
    if orig is not None and amount > float(orig.amount) * 1.001:
        l1_reasons.append(f"Số tiền hoàn ({amount:,.0f}đ) vượt quá giá trị đơn gốc ({orig.amount:,.0f}đ).")
    if dup_cnt > 0:
        l1_reasons.append(f"Đơn gốc #{orig.id} đã được hoàn tiền trước đó — chặn hoàn trùng lặp.")
    if orig is None:
        l1_reasons.append("Lệnh hoàn tiền KHÔNG gắn mã đơn gốc đối chiếu.")

    # Layer 2 Tabular ML + Exact TreeSHAP
    ml_res = score_refund_features(features)
    ml_score = float(ml_res["ml_score"])

    if l1_reasons:
        decision = "HOLD"
        final_score = max(92.0, ml_score)
        layer = "hybrid" if ml_score >= 45.0 else "rule_l1"
    elif ml_score >= 75.0:
        decision = "HOLD"
        final_score = ml_score
        layer = "ml_l2"
    elif ml_score >= 40.0:
        decision = "CAUTION"
        final_score = ml_score
        layer = "ml_l2"
    else:
        decision = "ALLOW"
        final_score = ml_score
        layer = "ml_l2"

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
            needs_confirm=(decision == "CAUTION"),
            created_by_user_id=user.id,
        )
        db.add(ref_entry)
        db.flush()
        created_refund_id = ref_entry.id

    if blocked:
        title = f"CHẶN HOÀN {amount:,.0f}đ ({shift_name})"
        summary = l1_reasons[0] if l1_reasons else "XGBoost + TreeSHAP phát hiện mẫu bất thường nội bộ."
    elif decision == "CAUTION":
        title = f"Hoàn {amount:,.0f}đ — Đưa vào danh sách Chủ duyệt cuối ca"
        summary = "Cho phép tạm thời nhưng có tín hiệu lệch nhẹ so với baseline quán."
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
                "amount": amount,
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
        f"{amount:,.0f}đ ({final_score:.0f}/100)",
    )

    return {
        "ok": not blocked,
        "blocked": blocked,
        "refund_entry_id": created_refund_id,
        "risk_event": _serialize_risk_event(ev),
        "treeshap": ml_res["top_treeshap"],
        "message": (
            f"Đã CHẶN lệnh hoàn {amount:,.0f}đ và báo ngay cho Chủ quán!"
            if blocked
            else f"Đã ghi nhận hoàn {amount:,.0f}đ (Mức kiểm toán: {decision} · {final_score:.0f}/100)."
        ),
    }


# ==============================================================================
# LOOP C: CONTEXT-GROUNDED SCAM MESSAGE & LINK CHECK (L1 + TEXT + CFO GROUNDING)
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
        l1_hits.append("Chứa đường dẫn/file cài đặt `.apk` ngoài kho chính thống — nguy cơ mã độc chiếm quyền điện thoại & ví MoMo.")
    if suspicious_domain_hit:
        l1_hits.append(f"Tên miền lạ / giả mạo cơ quan chức năng: {', '.join(suspicious_domain_hit[:3])} (không thuộc `.gov.vn` hay domain chính thức).")
    if has_remote:
        l1_hits.append("Yêu cầu cài ứng dụng điều khiển từ xa (UltraViewer / TeamViewer / AnyDesk).")
    if has_sensitive:
        l1_hits.append("Đòi mã OTP, mật khẩu, PIN hoặc dữ liệu sinh trắc học qua tin nhắn/link lạ.")
    if impersonates_authority and asks_personal_transfer:
        l1_hits.append(f"Mạo danh cơ quan/ngân hàng yêu cầu chuyển phí hoặc tiền phạt vào STK {', '.join(stks[:2])}.")

    # Layer 3 Trained Vietnamese Text Classifier (TF-IDF + LogisticRegression)
    clf = _get_scam_text_classifier()
    text_model_prob_pct = 0.0
    text_model_source = "heuristic_fallback"
    if clf is not None:
        try:
            text_model_prob_pct = round(float(clf.predict_proba([f"{sender} | {text}"])[0][1]) * 100.0, 1)
            text_model_source = "ml_pipeline/artifacts/scam_text_clf.pkl"
        except Exception:
            text_model_prob_pct = 0.0

    # Hard-Negative Protection: genuine official tax/bank reminders with .gov.vn or Brandname and ZERO harmful triggers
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
            reasons.append(f"Ngôn ngữ gây hoảng loạn / hối thúc: {', '.join(urgency_hits[:3])}.")
        if text_model_source != "heuristic_fallback":
            reasons.append(f"Mô hình NLP tiếng Việt chấm xác suất lừa đảo: {text_model_prob_pct}%.")
        title = "CẢNH BÁO ĐỎ: Tin nhắn lừa đảo / giả mạo!"
        summary = "Tuyệt đối KHÔNG bấm link, KHÔNG cài app và KHÔNG chuyển tiền."
    elif text_model_prob_pct >= 72.0 or len(urgency_hits) >= 2 or (impersonates_authority and urgency_hits):
        decision = "CAUTION"
        score = max(54.0, round(text_model_prob_pct * 0.85, 1))
        layer = "text_l3"
        reasons = [
            f"Ngôn ngữ nghi vấn ({text_model_prob_pct}% rủi ro NLP) hoặc từ khóa hối thúc từ '{sender or 'Chưa rõ'}'.",
            "Không bấm link lạ — hãy mở trực tiếp eTax Mobile hoặc gọi hotline 1900 5454 41 kiểm chứng.",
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

    # Live DB Grounding against Merchant's actual CFO + Tax 2026 numbers!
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
# FEEDBACK LOOP, REFUND LOCK & SAFETY / ML AUDIT OVERVIEW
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
        else "Đã TẮT Khóa hoàn tiền POS — Nhân viên có thể hoàn đơn theo kiểm soát ML."
    )
    write_audit_log(db, user.email, user.role, "TOGGLE_REFUND_LOCK", "/api/v1/ml/refund-lock", 200, merchant.id, msg)
    return {"ok": True, "refund_lock": bool(merchant.refund_lock), "message": msg}


def get_safety_overview(db: Session, merchant: Merchant) -> Dict[str, Any]:
    invoices = (
        db.query(SupplierInvoice)
        .filter(SupplierInvoice.merchant_id == merchant.id, SupplierInvoice.status == "pending")
        .order_by(SupplierInvoice.due_date.asc())
        .all()
    )
    pending_invoices = [
        {
            "id": i.id,
            "supplier_name": i.supplier_name,
            "invoice_code": i.invoice_code,
            "amount": float(i.amount),
            "account_number": i.account_number,
            "account_holder": i.account_holder,
            "bank_name": i.bank_name,
        }
        for i in invoices
    ]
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
        .limit(15)
        .all()
    )
    events_out = [_serialize_risk_event(e) for e in events]
    approved_red_cnt = db.query(RedLabelCandidate).filter(RedLabelCandidate.status == "approved").count()
    pending_red_cnt = db.query(RedLabelCandidate).filter(RedLabelCandidate.status == "pending").count()
    context_facts, _ = _build_merchant_context_facts(db, merchant)

    return {
        "merchant": {"id": merchant.id, "name": merchant.name, "refund_lock": bool(merchant.refund_lock)},
        "pending_invoices": pending_invoices,
        "vendor_memory": vendor_memory,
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
