"""MoMo Admin Ecosystem Ops service (CASA aggregation, Red Label Network Loop, Dynamic Tax Policy)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.models.entities import Merchant, RedLabelCandidate, RiskEvent, SupplierInvoice, User
from backend.services.audit_service import write_audit_log
from backend.services.cfo_service import get_industry_profile
from backend.services.safety_service import _serialize_risk_event, get_refund_ml_bundle


def _serialize_admin_risk_events(
    db: Session,
    merchant_map: Dict[str, str],
    merchant_id: Optional[str] = None,
    decision: Optional[str] = None,
    scenario: Optional[str] = None,
    limit: int = 60,
) -> List[Dict[str, Any]]:
    query = db.query(RiskEvent)
    if merchant_id:
        query = query.filter(RiskEvent.merchant_id == merchant_id)
    if decision:
        query = query.filter(RiskEvent.decision == decision)
    if scenario:
        query = query.filter(RiskEvent.scenario == scenario)
    rows = query.order_by(RiskEvent.id.desc()).limit(max(1, min(int(limit or 60), 200))).all()
    items: List[Dict[str, Any]] = []
    for ev in rows:
        item = _serialize_risk_event(ev)
        item["merchant_id"] = ev.merchant_id
        item["merchant_name"] = merchant_map.get(ev.merchant_id, ev.merchant_id)
        items.append(item)
    return items


def get_admin_risk_events(
    db: Session,
    merchant_id: Optional[str] = None,
    decision: Optional[str] = None,
    scenario: Optional[str] = None,
    limit: int = 60,
) -> Dict[str, Any]:
    merchants = db.query(Merchant).all()
    merchant_map = {m.id: m.name for m in merchants}
    return {
        "items": _serialize_admin_risk_events(
            db,
            merchant_map,
            merchant_id=merchant_id,
            decision=decision,
            scenario=scenario,
            limit=limit,
        ),
        "server_time": datetime.now(timezone.utc).isoformat(),
    }


def get_admin_overview(db: Session) -> Dict[str, Any]:
    merchants = db.query(Merchant).order_by(Merchant.id.asc()).all()
    merchant_map = {m.id: m.name for m in merchants}
    total_wallet = sum(float(m.wallet_balance) for m in merchants)
    total_ttt = sum(float(m.ttt_balance) for m in merchants)
    total_unlocked_credit = 0.0

    merchant_rows: List[Dict[str, Any]] = []
    for m in merchants:
        score = float(m.transparency_score or 80.0)
        base_limit = float(m.base_credit_limit or 50_000_000.0)
        unlocked = round(base_limit * (0.65 + 0.55 * (score / 100.0)), -5)
        total_unlocked_credit += unlocked
        prof = get_industry_profile(m.industry)
        merchant_rows.append({
            "id": m.id,
            "name": m.name,
            "industry_label": prof["short_label"],
            "city": m.city,
            "wallet_balance": float(m.wallet_balance),
            "ttt_balance": float(m.ttt_balance),
            "transparency_score": score,
            "unlocked_limit": unlocked,
            "refund_lock": bool(m.refund_lock),
        })

    red_rows = db.query(RedLabelCandidate).order_by(RedLabelCandidate.id.desc()).all()
    pending_red = sum(1 for r in red_rows if r.status == "pending")
    approved_red = sum(1 for r in red_rows if r.status == "approved")

    risk_events = db.query(RiskEvent).all()
    hold_cnt = sum(1 for e in risk_events if e.decision == "HOLD")
    active_hold_cnt = sum(1 for e in risk_events if e.decision == "HOLD" and e.owner_feedback == "pending")
    caution_cnt = sum(1 for e in risk_events if e.decision == "CAUTION")
    pending_cnt = sum(1 for e in risk_events if e.owner_feedback == "pending")
    fp_cnt = sum(1 for e in risk_events if e.owner_feedback == "false_positive")
    confirmed_cnt = sum(1 for e in risk_events if e.owner_feedback == "confirmed_fraud")

    with open(get_settings().tax_config_path, "r", encoding="utf-8") as f:
        tax_cfg = json.load(f)

    return {
        "kpis": {
            "merchant_count": len(merchants),
            "total_wallet_balance": total_wallet,
            "total_ttt_casa": total_ttt,
            "total_unlocked_vay_nhanh": total_unlocked_credit,
            "pending_red_labels": pending_red,
            "approved_red_labels": approved_red,
            "total_risk_events": len(risk_events),
            "hold_events_count": hold_cnt,
            "active_hold_events_count": active_hold_cnt,
            "caution_events_count": caution_cnt,
            "pending_events_count": pending_cnt,
            "confirmed_fraud_feedback": confirmed_cnt,
            "false_positive_feedback": fp_cnt,
        },
        "merchants": merchant_rows,
        "red_labels": [
            {
                "id": r.id,
                "account_number": r.account_number,
                "account_holder": r.account_holder,
                "impersonated_supplier": r.impersonated_supplier,
                "reported_merchant_id": r.reported_merchant_id,
                "risk_score": float(r.risk_score),
                "reason": r.reason,
                "status": r.status,
                "created_at": r.created_at,
                "updated_at": r.updated_at,
            }
            for r in red_rows
        ],
        "risk_events": _serialize_admin_risk_events(db, merchant_map, limit=60),
        "ml_benchmark": get_refund_ml_bundle().offline_metrics,
        "tax_config": tax_cfg,
        "server_time": datetime.now(timezone.utc).isoformat(),
    }


def decide_red_label(db: Session, user: User, candidate_id: int, decision: str) -> Dict[str, Any]:
    cand = db.query(RedLabelCandidate).filter(RedLabelCandidate.id == candidate_id).first()
    if cand is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hồ sơ Nhãn Đỏ.")
    cand.status = "approved" if decision == "approve" else "rejected"
    cand.updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")

    if cand.status == "approved" and cand.account_number:
        affected_invoices = (
            db.query(SupplierInvoice)
            .filter(
                SupplierInvoice.account_number == cand.account_number,
                SupplierInvoice.status.in_(("pending", "partial")),
            )
            .all()
        )
        for inv in affected_invoices:
            inv.status = "on_hold_verification"
            existing_evs = (
                db.query(RiskEvent)
                .filter(
                    RiskEvent.merchant_id == inv.merchant_id,
                    RiskEvent.scenario == "b2b_impersonation",
                    RiskEvent.owner_feedback == "pending",
                )
                .all()
            )
            already_flagged = False
            for ev in existing_evs:
                try:
                    ctx = json.loads(ev.context_json or "{}")
                except ValueError:
                    ctx = {}
                if ctx.get("invoice_id") == inv.id and ctx.get("scenario_code") == "red_label_blocked":
                    already_flagged = True
                    break
            if not already_flagged:
                msg = f"STK {cand.account_number} đã bị gắn Nhãn Đỏ toàn mạng MoMo ({cand.reason})."
                db.add(
                    RiskEvent(
                        merchant_id=inv.merchant_id,
                        scenario="b2b_impersonation",
                        decision="HOLD",
                        risk_score=100.0,
                        layer_triggered="rule_l1",
                        title=f"Chặn tài khoản cảnh báo lừa đảo: {cand.account_number}",
                        summary=f"Khoản phải trả cho {inv.supplier_name} ({float(inv.amount):,.0f}đ) trỏ tới STK bị chặn toàn mạng.",
                        reasons_json=json.dumps([msg], ensure_ascii=False),
                        context_json=json.dumps(
                            {
                                "scenario_code": "red_label_blocked",
                                "invoice_id": inv.id,
                                "invoice_code": inv.invoice_code,
                                "supplier_name": inv.supplier_name,
                                "account_number": inv.account_number,
                                "account_holder": inv.account_holder,
                                "bank_name": inv.bank_name,
                                "amount": float(inv.amount),
                                "blind_spot_alert": False,
                            },
                            ensure_ascii=False,
                        ),
                        created_by_user_id=user.id,
                    )
                )

    db.commit()

    msg = (
        f"Đã DUYỆT gắn Nhãn Đỏ toàn mạng MoMo cho STK {cand.account_number} — tự động chặn trên tất cả các quán!"
        if cand.status == "approved"
        else f"Đã bác bỏ cảnh báo cho STK {cand.account_number}."
    )
    write_audit_log(db, user.email, user.role, f"ADMIN_RED_LABEL_{cand.status.upper()}", f"/api/v1/admin/red-labels/{candidate_id}", 200, None, msg)
    return {"ok": True, "message": msg, "overview": get_admin_overview(db)}


def update_tax_policy(db: Session, user: User, threshold: float, cash_expense_limit: float) -> Dict[str, Any]:
    path = get_settings().tax_config_path
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["threshold"] = float(threshold)
    cfg["cash_expense_limit"] = float(cash_expense_limit)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    msg = f"Đã cập nhật chính sách thuế động: Ngưỡng {threshold:,.0f}đ · Trần chi tiền mặt {cash_expense_limit:,.0f}đ."
    write_audit_log(db, user.email, user.role, "ADMIN_UPDATE_TAX_POLICY", "/api/v1/admin/tax-config", 200, None, msg)
    return {"ok": True, "message": msg, "tax_config": cfg}
