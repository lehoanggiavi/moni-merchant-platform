"""Tax 2026 Service: ND 68 & ND 141/2026 threshold gauge, expense doc audit, and 01/CNKD draft filings."""
from __future__ import annotations

import calendar
import json
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.models.entities import LedgerEntry, Merchant, TaxFiling, User
from backend.schemas.tax import TaxFilingCreateRequest
from backend.services.audit_service import write_audit_log


def load_tax_config() -> Dict[str, Any]:
    path = get_settings().tax_config_path
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {
            "threshold": 1_000_000_000,
            "income_method_threshold": 3_000_000_000,
            "cash_expense_limit": 5_000_000,
            "holidays_2026_2027": [],
            "industries": {
                "ban_le": {"label": "Bán lẻ / Tạp hóa", "vat_rate": 0.01, "pit_rate": 0.005},
                "an_uong": {"label": "F&B / Ăn uống / Sản xuất", "vat_rate": 0.03, "pit_rate": 0.015},
                "dich_vu": {"label": "Dịch vụ / Tư vấn", "vat_rate": 0.05, "pit_rate": 0.02},
                "khac": {"label": "Ngành nghề khác", "vat_rate": 0.02, "pit_rate": 0.01},
            },
        }


def _current_quarter_label(cur_date: date) -> str:
    q = (cur_date.month - 1) // 3 + 1
    return f"Q{q}/{cur_date.year}"


def _compute_quarter_deadline(cur_date: date, holidays: Set[str]) -> str:
    q = (cur_date.month - 1) // 3 + 1
    q_end_month = q * 3
    if q_end_month == 12:
        due_year = cur_date.year + 1
        due_month = 1
    else:
        due_year = cur_date.year
        due_month = q_end_month + 1
    last_day = calendar.monthrange(due_year, due_month)[1]
    deadline = date(due_year, due_month, last_day)
    # NĐ 126 / Luật QLT: lùi sang ngày làm việc kế tiếp nếu trùng cuối tuần hoặc ngày lễ
    for _ in range(14):
        if deadline.weekday() >= 5 or deadline.isoformat() in holidays:
            deadline += timedelta(days=1)
        else:
            break
    return deadline.isoformat()


def _industry_rates(cfg: Dict[str, Any], industry_code: str) -> Tuple[str, float, float]:
    industries = cfg.get("industries") or {}
    mapped = "ban_le" if industry_code == "online_cod" else industry_code
    meta = industries.get(mapped) or industries.get("khac") or {"label": "Ngành nghề khác", "vat_rate": 0.02, "pit_rate": 0.01}
    return (
        str(meta.get("label", mapped)),
        float(meta.get("vat_rate", 0.02)),
        float(meta.get("pit_rate", 0.01)),
    )


def _serialize_filing(f: TaxFiling) -> Dict[str, Any]:
    return {
        "id": f.id,
        "period": f.period,
        "form_code": f.form_code,
        "declared_revenue": float(f.declared_revenue),
        "vat_amount": float(f.vat_amount),
        "pit_amount": float(f.pit_amount),
        "total_tax": round(float(f.vat_amount) + float(f.pit_amount)),
        "status": f.status,
        "saved_at": f.saved_at,
        "note": f.note,
    }


def get_tax_summary(db: Session, merchant: Merchant) -> Dict[str, Any]:
    cfg = load_tax_config()
    cur_date = get_settings().today
    threshold = float(cfg.get("threshold", 1_000_000_000))
    income_threshold = float(cfg.get("income_method_threshold", 3_000_000_000))
    cash_limit = float(cfg.get("cash_expense_limit", 5_000_000))
    holidays = {str(h) for h in (cfg.get("holidays_2026_2027") or [])}

    ind_label, vat_rate, pit_rate = _industry_rates(cfg, merchant.industry)

    entries = (
        db.query(LedgerEntry)
        .filter(LedgerEntry.merchant_id == merchant.id)
        .order_by(LedgerEntry.entry_date.desc(), LedgerEntry.id.desc())
        .all()
    )

    sales_rows = [e for e in entries if e.direction == "in" and e.flow_type == "sales_rev"]
    refund_rows = [e for e in entries if e.is_refund and e.original_entry_id is not None]
    non_sales_inflows = [e for e in entries if e.direction == "in" and e.flow_type != "sales_rev"]

    gross_sales_observed = sum(float(e.amount) for e in sales_rows)
    linked_refunds_total = sum(float(e.amount) for e in refund_rows)
    taxable_revenue_observed = max(0.0, gross_sales_observed - linked_refunds_total)

    distinct_sales_days = max(1, len({e.entry_date for e in sales_rows})) if sales_rows else 0
    if sales_rows:
        daily_avg_revenue = taxable_revenue_observed / max(1, distinct_sales_days)
    else:
        daily_avg_revenue = float(merchant.avg_daily_revenue or 0.0)
    annualized_revenue_est = round(daily_avg_revenue * 365.0)

    threshold_pct = round(annualized_revenue_est / max(1.0, threshold) * 100.0, 1)
    if annualized_revenue_est < threshold:
        regime_code = "exempt_under_1b"
        regime_label = f"Diện miễn thuế GTGT/TNCN (ước tính < {threshold / 1_000_000_000:.0f} tỷ/năm)"
    elif annualized_revenue_est < income_threshold:
        regime_code = "direct_revenue_1b_3b"
        regime_label = f"Kê khai trực tiếp theo % doanh thu ({vat_rate * 100:.1f}% GTGT + {pit_rate * 100:.1f}% TNCN)"
    else:
        regime_code = "income_method_over_3b"
        regime_label = "Nhóm >= 3 tỷ/năm · Khuyến nghị sổ kế toán doanh thu − chi phí hợp lệ"

    quarter_est_revenue = round(annualized_revenue_est / 4.0)
    if annualized_revenue_est < threshold:
        est_vat = 0.0
        est_pit = 0.0
    else:
        est_vat = round(quarter_est_revenue * vat_rate)
        est_pit = round(quarter_est_revenue * pit_rate)

    non_taxable_ledger_total = sum(float(e.amount) for e in non_sales_inflows)
    escrow_locked = float(merchant.escrow_deposit_balance or 0.0)
    cod_pending = float(merchant.cod_pending_balance or 0.0)

    out_expenses = [e for e in entries if e.direction == "out" and not e.is_refund]
    tax_eligible_rows = [e for e in out_expenses if getattr(e, "tax_doc_status", "") in ("tax_eligible", "ready")]
    cash_warn_rows = [e for e in out_expenses if getattr(e, "tax_doc_status", "") == "cash_over_5m_warn"]
    missing_doc_rows = [e for e in out_expenses if getattr(e, "tax_doc_status", "") == "missing_doc"]

    flagged_expenses = []
    for e in cash_warn_rows + missing_doc_rows:
        flagged_expenses.append(
            {
                "id": e.id,
                "entry_date": e.entry_date,
                "counterparty": e.counterparty,
                "amount": float(e.amount),
                "channel": e.channel,
                "tax_doc_status": e.tax_doc_status,
                "note": e.note,
                "reason": (
                    f"Chi tiền mặt >= {cash_limit:,.0f}đ — NĐ 68 yêu cầu chuyển khoản để được tính chi phí hợp lệ"
                    if e.tax_doc_status == "cash_over_5m_warn"
                    else "Chưa có hóa đơn / chứng từ đầu vào đối chiếu"
                ),
            }
        )
        if len(flagged_expenses) >= 8:
            break

    filings = (
        db.query(TaxFiling)
        .filter(TaxFiling.merchant_id == merchant.id)
        .order_by(TaxFiling.id.desc())
        .limit(10)
        .all()
    )

    return {
        "merchant_id": merchant.id,
        "merchant_name": merchant.name,
        "industry": merchant.industry,
        "industry_label": ind_label,
        "today": cur_date.isoformat(),
        "current_period": _current_quarter_label(cur_date),
        "filing_deadline": _compute_quarter_deadline(cur_date, holidays),
        "threshold": threshold,
        "income_method_threshold": income_threshold,
        "cash_expense_limit": cash_limit,
        "gross_sales_observed": round(gross_sales_observed),
        "linked_refunds_total": round(linked_refunds_total),
        "taxable_revenue_observed": round(taxable_revenue_observed),
        "observed_days": distinct_sales_days,
        "daily_avg_revenue": round(daily_avg_revenue),
        "annualized_revenue_est": annualized_revenue_est,
        "threshold_pct": threshold_pct,
        "regime_code": regime_code,
        "regime_label": regime_label,
        "vat_rate": vat_rate,
        "pit_rate": pit_rate,
        "quarter_est_revenue": quarter_est_revenue,
        "est_quarter_vat": est_vat,
        "est_quarter_pit": est_pit,
        "est_quarter_total_tax": round(est_vat + est_pit),
        "excluded_inflows": {
            "non_sales_ledger_total": round(non_taxable_ledger_total),
            "escrow_deposit_locked": round(escrow_locked),
            "cod_pending_excluded": round(cod_pending),
            "total_excluded": round(non_taxable_ledger_total + escrow_locked + cod_pending),
        },
        "expense_audit": {
            "total_expenses_count": len(out_expenses),
            "tax_eligible_count": len(tax_eligible_rows),
            "tax_eligible_total": round(sum(float(e.amount) for e in tax_eligible_rows)),
            "cash_over_5m_count": len(cash_warn_rows),
            "cash_over_5m_total": round(sum(float(e.amount) for e in cash_warn_rows)),
            "missing_doc_count": len(missing_doc_rows),
            "missing_doc_total": round(sum(float(e.amount) for e in missing_doc_rows)),
            "flagged_expenses": flagged_expenses,
        },
        "filings": [_serialize_filing(f) for f in filings],
    }


def create_tax_filing_draft(
    db: Session,
    merchant: Merchant,
    user: User,
    payload: Optional[TaxFilingCreateRequest] = None,
) -> Dict[str, Any]:
    summary = get_tax_summary(db, merchant)
    req = payload or TaxFilingCreateRequest()
    period = (req.period or "").strip() or summary["current_period"]
    form_code = (req.form_code or "").strip() or "01/CNKD"
    declared_rev = float(req.declared_revenue) if req.declared_revenue is not None else float(summary["quarter_est_revenue"])

    threshold = float(summary["threshold"])
    if declared_rev * 4.0 < threshold and float(summary["annualized_revenue_est"]) < threshold:
        vat_amt = 0.0
        pit_amt = 0.0
    else:
        vat_amt = round(declared_rev * float(summary["vat_rate"]))
        pit_amt = round(declared_rev * float(summary["pit_rate"]))

    today_iso = get_settings().today.isoformat()
    filing = TaxFiling(
        merchant_id=merchant.id,
        period=period,
        form_code=form_code,
        declared_revenue=round(declared_rev),
        vat_amount=vat_amt,
        pit_amount=pit_amt,
        status="draft",
        saved_at=today_iso,
        note=(req.note or "").strip() or f"Nháp tờ khai {form_code} kỳ {period} (NĐ 68 & NĐ 141/2026)",
    )
    db.add(filing)
    db.commit()
    db.refresh(filing)

    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=merchant.id,
        action="TAX_FILING_DRAFT_SAVED",
        resource="/api/v1/tax/filings",
        status_code=200,
        detail=f"Lưu nháp {form_code} kỳ {period}: doanh thu {declared_rev:,.0f}đ, thuế {vat_amt + pit_amt:,.0f}đ",
    )

    return {
        "ok": True,
        "message": f"Đã lưu nháp tờ khai {form_code} ({period}).",
        "filing": _serialize_filing(filing),
        "summary": get_tax_summary(db, merchant),
    }
