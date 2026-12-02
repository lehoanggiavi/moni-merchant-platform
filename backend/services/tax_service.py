"""Tax 2026 Service: ND 68 & ND 141/2026 threshold gauge, expense doc audit, and 01/CNKD draft filings."""
from __future__ import annotations

import calendar
import json
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.models.entities import CodBatch, LedgerEntry, Merchant, TaxFiling, User
from backend.models.tax import TaxDocument, TaxOpeningRevenue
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


# ============================================================== Bóc tách doanh thu
# Mỗi khoản doanh thu tính MỘT lần, lúc tiền về: bán chịu tính khi khách trả nợ (debt_collection),
# tiền cọc tính khi dịch vụ hoàn tất (service_completed), COD tính doanh thu gộp của lô đã đối soát.
REVENUE_SOURCES: Dict[str, str] = {
    "pos_sale": "Bán hàng tại quầy (QR, tiền mặt, POS)",
    "consumer_qr": "Khách quét QR MoMo",
    "debt_collection": "Thu nợ bán chịu (tính lúc tiền về)",
    "service_completed": "Dịch vụ hoàn tất (chuyển từ tiền cọc)",
    "quick_cash": "Ghi nhanh trong Moni (gồm tiền mặt tự khai)",
    "cod_gross": "Đơn COD đã đối soát (doanh thu gộp trước phí sàn)",
    "opening": "Tự khai: doanh thu trước khi dùng Moni (sổ giấy)",
    "other_sales": "Doanh thu khác",
}
EXCLUDED_LABELS = {
    "customer_deposit": "Tiền cọc khách đang giữ (chưa làm dịch vụ)",
    "loan_in": "Khoản vay / ứng vốn",
}
NON_REVENUE_REFUND_CATEGORIES = {"deposit_refund"}  # hoàn cọc: cọc chưa từng là doanh thu nên không trừ


def _entry_out(e: LedgerEntry) -> Dict[str, Any]:
    return {"id": e.id, "date": e.entry_date, "amount": float(e.amount), "channel": e.channel,
            "category": e.category, "note": e.note}


def _is_linked_revenue_refund(e: LedgerEntry) -> bool:
    """Chỉ hoàn tiền có gắn đơn gốc mới được giảm trừ doanh thu (chống hoàn khống); hoàn cọc không trừ."""
    return bool(e.is_refund and e.original_entry_id is not None and e.category not in NON_REVENUE_REFUND_CATEGORIES)


def revenue_lines(db: Session, merchant: Merchant, year: int) -> Dict[str, Any]:
    """Doanh thu tính thuế trong năm, kèm từng bút gốc để trả lời 'số này lấy từ đâu'."""
    entries = (db.query(LedgerEntry)
               .filter(LedgerEntry.merchant_id == merchant.id, LedgerEntry.entry_date.like(f"{year}-%"))
               .order_by(LedgerEntry.entry_date, LedgerEntry.id).all())
    sources: Dict[str, Dict[str, Any]] = {}
    refunds: List[Dict[str, Any]] = []
    excluded: Dict[str, Dict[str, Any]] = {}
    by_month = [0.0] * 12

    def add(code: str, label: str, item: Dict[str, Any], month: int, extra: Optional[Dict[str, Any]] = None) -> None:
        s = sources.setdefault(code, {"code": code, "label": label, "amount": 0.0, "entries": [], **(extra or {})})
        s["amount"] += item["amount"]
        s["entries"].append(item)
        by_month[month - 1] += item["amount"]

    for e in entries:
        month = int(e.entry_date[5:7])
        if e.direction == "in" and e.flow_type == "sales_rev":
            if e.category == "cod_settlement":
                continue  # thay bằng doanh thu gộp của lô COD bên dưới (ví chỉ nhận số đã trừ phí sàn)
            code = e.category if e.category in REVENUE_SOURCES else "other_sales"
            add(code, REVENUE_SOURCES[code], _entry_out(e), month)
        elif _is_linked_revenue_refund(e):
            refunds.append(_entry_out(e))
            by_month[month - 1] -= float(e.amount)
        elif e.direction == "in":
            x = excluded.setdefault(e.flow_type, {"code": e.flow_type, "amount": 0.0, "entries": [],
                                                  "label": EXCLUDED_LABELS.get(e.flow_type, f"Tiền vào không phải doanh thu ({e.flow_type})")})
            x["amount"] += float(e.amount)
            x["entries"].append(_entry_out(e))

    for b in (db.query(CodBatch).filter(CodBatch.merchant_id == merchant.id, CodBatch.status == "settled",
                                        CodBatch.settled_date.like(f"{year}-%")).all()):
        add("cod_gross", REVENUE_SOURCES["cod_gross"],
            {"id": f"cod-{b.id}", "date": b.settled_date, "amount": float(b.gross_amount), "channel": "cod",
             "category": "cod_batch", "note": f"{b.platform_name}: {b.order_count} đơn, phí sàn {float(b.fee_amount):,.0f}đ"},
            int(b.settled_date[5:7]))

    opening = (db.query(TaxOpeningRevenue)
               .filter(TaxOpeningRevenue.merchant_id == merchant.id, TaxOpeningRevenue.year == year)
               .order_by(TaxOpeningRevenue.month).all())
    for o in opening:
        if float(o.amount) > 0:
            add("opening", REVENUE_SOURCES["opening"],
                {"id": f"open-{o.id}", "date": f"{year}-{o.month:02d}-01", "amount": float(o.amount),
                 "channel": "tu_khai", "category": "opening", "note": f"Tháng {o.month}: {o.note or 'tự khai'}"},
                o.month, {"self_declared": True})

    app_gross = sum(s["amount"] for c, s in sources.items() if c != "opening")
    refund_total = sum(r["amount"] for r in refunds)
    opening_total = sources.get("opening", {}).get("amount", 0.0)
    return {
        "app_gross": app_gross, "refunds": refund_total, "app_net": max(0.0, app_gross - refund_total),
        "opening_total": opening_total, "ytd_net": max(0.0, app_gross - refund_total) + opening_total,
        "by_month": [round(v) for v in by_month],
        "sources": sorted(sources.values(), key=lambda s: -s["amount"]),
        "refund_entries": refunds,
        "excluded": sorted(excluded.values(), key=lambda s: -s["amount"]),
        "opening_months": [o.month for o in opening if float(o.amount) > 0],
        "entries": entries,
    }


def _app_revenue_points(lines: Dict[str, Any]) -> List[Tuple[str, float]]:
    pts = [(e["date"], e["amount"]) for s in lines["sources"] if s["code"] != "opening" for e in s["entries"]]
    return pts + [(r["date"], -r["amount"]) for r in lines["refund_entries"]]


def projection(lines: Dict[str, Any], today: date, year: int) -> Dict[str, Any]:
    """Dự báo doanh thu cả năm. Không dùng số mặc định khi chưa có dữ liệu.

    - Nhịp: doanh thu trong app theo NGÀY LỊCH (tính cả ngày không bán), tối đa 90 ngày gần nhất.
    - Đã tự khai đủ các tháng trước khi dùng app: đầu năm (gồm tự khai) + nhịp × số ngày còn lại.
    - Chưa khai đủ: nhịp × 365, kèm danh sách tháng còn thiếu.
    - Chỉ có tự khai: các tháng còn lại tính bằng trung bình tháng đã khai."""
    pts = [(date.fromisoformat(d), a) for d, a in _app_revenue_points(lines) if d <= today.isoformat()]
    if not pts:
        if lines["opening_months"]:
            avg = lines["ytd_net"] / len(lines["opening_months"])
            last = max(lines["opening_months"])
            return {"method": "opening_monthly_avg", "window_days": 0, "data_since": None, "daily_run_rate": 0,
                    "monthly_avg": round(avg), "annual_estimate": round(lines["ytd_net"] + avg * (12 - last)),
                    "missing_months": [m for m in range(1, last) if m not in lines["opening_months"]]}
        return {"method": "no_data", "window_days": 0, "data_since": None, "daily_run_rate": 0,
                "annual_estimate": 0, "missing_months": []}
    first = min(d for d, _ in pts)
    start = max(first, today - timedelta(days=89))
    window = (today - start).days + 1
    daily = sum(a for d, a in pts if d >= start) / window
    first_app_month = first.month if first.year == year else 1
    missing = [m for m in range(1, first_app_month) if m not in lines["opening_months"]]
    if first.year == year and not missing:
        remaining = (date(year, 12, 31) - today).days if today.year == year else 0
        annual, method = lines["ytd_net"] + daily * max(0, remaining), "ytd_plus_run_rate"
    else:
        annual, method = daily * 365, "calendar_run_rate_90d"
    return {"method": method, "window_days": window, "data_since": first.isoformat(), "daily_run_rate": round(daily),
            "annual_estimate": round(annual), "missing_months": missing}


def threshold_usage(lines: Dict[str, Any], proj: Dict[str, Any], threshold: float, today: date,
                    year: int) -> Dict[str, Any]:
    """Ngưỡng như 'usage': đã dùng bao nhiêu % ngưỡng năm, và với nhịp hiện tại thì bao giờ chạm ngưỡng.

    - Đã dùng = doanh thu thật từ đầu năm (gồm phần tự khai), không phải số ước tính.
    - Ngày chạm = hôm nay + (phần ngưỡng còn lại ÷ doanh thu trung bình mỗi ngày); ngưỡng làm mới 01/01 năm sau."""
    used = float(lines["ytd_net"])
    resets_on = date(year + 1, 1, 1).isoformat()
    base = {"used": round(used), "used_pct": round(used / threshold * 100, 1) if threshold else 0.0,
            "remaining": round(max(0.0, threshold - used)), "daily_rate": proj.get("daily_run_rate", 0),
            "projected_pct": round(proj["annual_estimate"] / threshold * 100, 1) if threshold else 0.0,
            "resets_on": resets_on, "eta_date": None, "days_left": None, "passed_on": None}
    if used >= threshold:
        # Ngày vượt: cộng dồn theo ngày (phần tự khai tính vào ngày 01 của tháng đó)
        pts = sorted([(e["date"], e["amount"]) for s in lines["sources"] for e in s["entries"]]
                      + [(r["date"], -r["amount"]) for r in lines["refund_entries"]])
        run = 0.0
        for d, a in pts:
            run += a
            if run >= threshold:
                base["passed_on"] = d
                break
        return {**base, "status": "passed"}
    if proj["method"] == "no_data":
        return {**base, "status": "no_data"}
    rate = float(proj.get("daily_run_rate") or 0)
    if rate <= 0 and proj.get("monthly_avg"):
        rate = float(proj["monthly_avg"]) / 30.0
    if rate <= 0:
        return {**base, "status": "safe"}
    days = int(-(-(threshold - used) // rate))  # làm tròn lên
    eta = today + timedelta(days=days)
    base = {**base, "eta_date": eta.isoformat(), "days_left": days}
    # Ngưỡng tính theo năm: chạm sau 31/12 nghĩa là năm nay không vượt (ngưỡng làm mới 01/01)
    return {**base, "status": "safe" if eta.year > year else "will_pass"}


def get_tax_summary(db: Session, merchant: Merchant, year: Optional[int] = None) -> Dict[str, Any]:
    cfg = load_tax_config()
    cur_date = get_settings().today
    year = year or cur_date.year
    threshold = float(cfg.get("threshold", 1_000_000_000))
    income_threshold = float(cfg.get("income_method_threshold", 3_000_000_000))
    cash_limit = float(cfg.get("cash_expense_limit", 5_000_000))
    holidays = {str(h) for h in (cfg.get("holidays_2026_2027") or [])}

    ind_label, vat_rate, pit_rate = _industry_rates(cfg, merchant.industry)

    lines = revenue_lines(db, merchant, year)
    entries = lines["entries"]
    proj = projection(lines, cur_date, year)
    annualized_revenue_est = proj["annual_estimate"]

    threshold_pct = round(annualized_revenue_est / max(1.0, threshold) * 100.0, 1)
    if proj["method"] == "no_data":
        regime_code = "no_data"
        regime_label = "Chưa có dữ liệu để ước tính: bán hàng qua Moni hoặc tự khai doanh thu các tháng trước"
    elif annualized_revenue_est < threshold:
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

    non_taxable_ledger_total = sum(x["amount"] for x in lines["excluded"])
    escrow_locked = float(merchant.escrow_deposit_balance or 0.0)
    cod_pending = float(merchant.cod_pending_balance or 0.0)

    out_expenses = [e for e in entries if e.direction == "out" and not e.is_refund]
    tax_eligible_rows = [e for e in out_expenses if getattr(e, "tax_doc_status", "") in ("tax_eligible", "ready")]
    cash_warn_rows = [e for e in out_expenses if getattr(e, "tax_doc_status", "") == "cash_over_5m_warn"]
    missing_doc_rows = [e for e in out_expenses if getattr(e, "tax_doc_status", "") == "missing_doc"]

    docs = documents_by_entry(db, merchant.id)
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
                "documents": docs.get(e.id, []),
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
        "year": year,
        "current_period": _current_quarter_label(cur_date),
        "filing_deadline": _compute_quarter_deadline(cur_date, holidays),
        "threshold": threshold,
        "income_method_threshold": income_threshold,
        "cash_expense_limit": cash_limit,
        # Doanh thu ghi nhận trong app (năm hiện tại), không gồm phần tự khai
        "gross_sales_observed": round(lines["app_gross"]),
        "linked_refunds_total": round(lines["refunds"]),
        "taxable_revenue_observed": round(lines["app_net"]),
        # Gồm cả phần tự khai các tháng trước khi dùng Moni
        "self_declared_revenue": round(lines["opening_total"]),
        "revenue_ytd": round(lines["ytd_net"]),
        "observed_days": proj["window_days"],
        "daily_avg_revenue": proj["daily_run_rate"],
        "annualized_revenue_est": annualized_revenue_est,
        "projection": proj,
        "threshold_usage": threshold_usage(lines, proj, threshold, cur_date, year),
        "threshold_pct": threshold_pct,
        "regime_code": regime_code,
        "regime_label": regime_label,
        "vat_rate": vat_rate,
        "pit_rate": pit_rate,
        "quarter_est_revenue": quarter_est_revenue,
        "est_quarter_vat": est_vat,
        "est_quarter_pit": est_pit,
        "est_quarter_total_tax": round(est_vat + est_pit),
        "estimate_verified": bool(cfg.get("estimate_verified", False)),
        "revenue_sources": lines["sources"],
        "refund_entries": lines["refund_entries"],
        "by_month": lines["by_month"],
        "quarters": [{"quarter": q, "revenue": round(sum(lines["by_month"][3 * q - 3:3 * q]))} for q in (1, 2, 3, 4)],
        "excluded_inflows": {
            "non_sales_ledger_total": round(non_taxable_ledger_total),
            "escrow_deposit_locked": round(escrow_locked),
            "cod_pending_excluded": round(cod_pending),
            "total_excluded": round(non_taxable_ledger_total + escrow_locked + cod_pending),
            "details": [{k: v for k, v in x.items()} for x in lines["excluded"]],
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
            "documented_count": sum(1 for e in out_expenses if e.id in docs),
        },
        "filings": [_serialize_filing(f) for f in filings],
    }


# ============================================================== Phân loại dòng tiền (bảng chi tiết, CSV)
CHANNEL_LABELS = {"momo_qr": "QR MoMo", "cash": "Tiền mặt", "bank_transfer": "Chuyển khoản", "momo_wallet": "Ví MoMo",
                  "escrow_release": "Giải phóng tiền cọc", "momo_loan": "Khoản vay MoMo", "cod": "COD (sàn đối soát)",
                  "tu_khai": "Tự khai (sổ giấy)"}
DOC_LABELS = {"tax_eligible": "Có chứng từ, hợp lệ", "ready": "Hợp lệ", "cash_over_5m_warn": "Tiền mặt ≥ 5tr: thiếu chứng từ ngân hàng",
              "missing_doc": "Thiếu hóa đơn / chứng từ", "pending_doc": "Chờ chứng từ", "tax_adjustment_linked": "Điều chỉnh có đơn gốc"}
FLOW_LABELS = {"cogs": "Giá vốn / nhập hàng", "opex": "Chi phí vận hành", "refund": "Hoàn tiền", "customer_deposit": "Tiền cọc khách",
               "loan_in": "Khoản vay", "sales_rev": "Doanh thu"}


def classify_entry(e: LedgerEntry) -> Dict[str, Any]:
    """Một dòng của bảng dòng tiền: nhóm, loại, có tính vào doanh thu thuế không và vì sao."""
    amt = float(e.amount)
    if e.direction == "in" and e.flow_type == "sales_rev":
        if e.category == "cod_settlement":
            group, taxable, reason, signed = "Tiền về (không cộng thêm)", "Không", "Đã tính bằng doanh thu gộp của lô COD", amt
        else:
            group, taxable, reason, signed = "Doanh thu", "Có", "Tiền bán hàng đã về", amt
        kind = REVENUE_SOURCES.get(e.category, REVENUE_SOURCES["other_sales"])
    elif _is_linked_revenue_refund(e):
        group, kind, taxable, reason, signed = "Giảm trừ doanh thu", "Hoàn tiền có đơn gốc", "Trừ", "Hoàn cho khách, gắn đơn gốc", -amt
    elif e.is_refund:
        group, kind, taxable = "Hoàn tiền (không trừ)", "Hoàn tiền", "Không"
        reason = "Hoàn cọc, cọc chưa từng là doanh thu" if e.category in NON_REVENUE_REFUND_CATEGORIES else "Không gắn đơn gốc"
        signed = -amt
    elif e.direction == "in":
        group, kind, taxable = "Tiền vào không phải doanh thu", EXCLUDED_LABELS.get(e.flow_type, FLOW_LABELS.get(e.flow_type, e.flow_type)), "Không"
        reason, signed = "Không phải tiền bán hàng", amt
    else:
        group, kind, taxable = "Chi phí", FLOW_LABELS.get(e.flow_type, e.flow_type), "—"
        reason, signed = "Khoản chi, không ảnh hưởng doanh thu", -amt
    return {"date": e.entry_date, "time": e.entry_time, "group": group, "kind": kind,
            "channel": CHANNEL_LABELS.get(e.channel, e.channel), "counterparty": e.counterparty,
            "amount": round(signed), "taxable": taxable, "reason": reason,
            "doc_status": DOC_LABELS.get(e.tax_doc_status or "", e.tax_doc_status or ""), "note": e.note, "ref": f"L{e.id}"}


def cashflow_table(db: Session, merchant: Merchant, year: Optional[int] = None) -> Dict[str, Any]:
    """Toàn bộ dòng tiền trong năm đã phân loại, cộng các dòng COD gộp và doanh thu tự khai."""
    year = year or get_settings().today.year
    lines = revenue_lines(db, merchant, year)
    docs = documents_by_entry(db, merchant.id)
    rows = []
    for e in lines["entries"]:
        r = classify_entry(e)
        if docs.get(e.id):
            r["doc_status"] = f"{r['doc_status']} · đã đính {len(docs[e.id])} tệp".strip(" ·")
        rows.append(r)
    for src in lines["sources"]:
        if src["code"] in ("cod_gross", "opening"):
            for x in src["entries"]:
                rows.append({"date": x["date"], "time": "", "group": "Doanh thu", "kind": src["label"],
                             "channel": CHANNEL_LABELS.get(x["channel"], x["channel"]), "counterparty": "",
                             "amount": round(x["amount"]), "taxable": "Có",
                             "reason": "Tự khai, chưa có giao dịch trong app" if src["code"] == "opening" else "Doanh thu gộp trước phí sàn",
                             "doc_status": "Tự khai" if src["code"] == "opening" else "Đối soát sàn",
                             "note": x["note"], "ref": str(x["id"])})
    rows.sort(key=lambda r: (r["date"], r["time"]))
    groups: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        g = groups.setdefault(r["group"], {"group": r["group"], "count": 0, "amount": 0})
        g["count"] += 1
        g["amount"] += r["amount"]
    return {"year": year, "rows": rows, "groups": sorted(groups.values(), key=lambda g: -abs(g["amount"]))}


CSV_COLUMNS = [("date", "Ngày"), ("time", "Giờ"), ("group", "Nhóm"), ("kind", "Loại"), ("channel", "Kênh"),
               ("counterparty", "Đối tác"), ("amount", "Số tiền (đ)"), ("taxable", "Tính doanh thu thuế"),
               ("reason", "Lý do"), ("doc_status", "Chứng từ"), ("note", "Ghi chú"), ("ref", "Mã bút")]


def cashflow_csv(db: Session, merchant: Merchant, year: Optional[int] = None) -> str:
    """CSV UTF-8 có BOM (Excel đọc đúng tiếng Việt). Ô bắt đầu bằng = + - @ được chặn để không thành công thức."""
    import csv
    import io

    def cell(v: Any) -> Any:
        if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
            return "'" + v
        return v

    t = cashflow_table(db, merchant, year)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow([h for _, h in CSV_COLUMNS])
    for r in t["rows"]:
        w.writerow([cell(r[k]) for k, _ in CSV_COLUMNS])
    w.writerow([])
    w.writerow(["Tổng theo nhóm", "", "", "", "", "", "", "", "", "", "", ""])
    for g in t["groups"]:
        w.writerow(["", "", g["group"], f"{g['count']} bút", "", "", g["amount"], "", "", "", "", ""])
    return "﻿" + buf.getvalue()


TAX_INTENT_WORDS = ("thue", "nguong", "1 ty", "mot ty", "ke khai", "to khai", "01/cnkd", "gtgt", "tncn", "etax")


def is_tax_question(question: str) -> bool:
    import unicodedata

    q = unicodedata.normalize("NFD", (question or "").lower())
    q = "".join(c for c in q if unicodedata.category(c) != "Mn").replace("đ", "d")
    return any(w in q for w in TAX_INTENT_WORDS)


def tax_brief(db: Session, merchant: Merchant) -> Dict[str, Any]:
    """Tóm tắt Sổ Thuế để trợ lý Moni và RAG trả lời bằng đúng con số của Sổ Thuế (không để LLM tự tính)."""
    s = get_tax_summary(db, merchant)
    u = s["threshold_usage"]
    d = lambda iso: "/".join(reversed(iso.split("-"))) if iso else ""  # noqa: E731
    vnd = lambda v: f"{float(v):,.0f}đ".replace(",", ".")  # noqa: E731
    lines = [f"Sổ Thuế {s['year']} của {s['merchant_name']} ({s['industry_label']}), số liệu đến {d(s['today'])}."]
    if s["regime_code"] == "no_data":
        lines.append("Quán chưa có giao dịch trong Moni nên chưa ước tính được; có thể tự khai doanh thu các tháng trước ở tab Thuế 2026.")
    else:
        own = f" (trong đó tự khai {vnd(s['self_declared_revenue'])})" if s["self_declared_revenue"] else ""
        lines.append(f"Doanh thu tính thuế từ đầu năm: {vnd(s['revenue_ytd'])}{own}, đã dùng {u['used_pct']}% ngưỡng {vnd(s['threshold'])}.")
        miss = s["projection"].get("missing_months") or []
        if miss:
            lines.append(f"Chưa gồm tháng {miss[0]}–{miss[-1]} (trước khi dùng Moni, chưa tự khai), nên 'đã dùng' đang thấp hơn thực tế.")
        lines.append(f"Ước tính cả năm: {vnd(s['annualized_revenue_est'])} ({s['threshold_pct']}% ngưỡng).")
        if u["status"] == "passed":
            lines.append(f"Đã vượt ngưỡng từ {d(u['passed_on'])}.")
        elif u["status"] == "will_pass":
            lines.append(f"Với nhịp {vnd(u['daily_rate'])}/ngày, dự kiến chạm ngưỡng khoảng {d(u['eta_date'])} (còn {u['days_left']} ngày).")
        else:
            lines.append(f"Còn {vnd(u['remaining'])} nữa mới chạm ngưỡng; năm nay dự kiến chưa vượt (ngưỡng làm mới {d(u['resets_on'])}).")
        if s["est_quarter_total_tax"]:
            lines.append(f"Thuế ước tính quý {s['current_period']}: GTGT {vnd(s['est_quarter_vat'])} + TNCN {vnd(s['est_quarter_pit'])} "
                         f"= {vnd(s['est_quarter_total_tax'])} (tỷ lệ {s['vat_rate'] * 100:g}% + {s['pit_rate'] * 100:g}% theo ngành).")
        else:
            lines.append("Thuế ước tính hiện là 0đ vì doanh thu ước tính dưới ngưỡng miễn thuế.")
    lines.append(f"Hạn kê khai kỳ {s['current_period']} theo cấu hình: {d(s['filing_deadline'])}. "
                 "Nháp tờ khai 01/CNKD lập ở tab Thuế 2026; Moni không nộp thay, chủ quán tự kê khai trên eTax.")
    if not s["estimate_verified"]:
        lines.append("Lưu ý: số thuế là ƯỚC TÍNH theo cấu hình, chưa đối chiếu văn bản gốc.")
    return {"text": " ".join(lines), "summary": s}


# ============================================================== Chứng từ chi phí
DOC_MAX_BYTES = 3 * 1024 * 1024
DOC_TYPES = {"image/jpeg": (b"\xff\xd8\xff", ".jpg"), "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
             "application/pdf": (b"%PDF-", ".pdf")}


def _doc_dir():
    """Thư mục lưu chứng từ: cạnh file SQLite (trên Fly là volume /data), ngoài ra instance/tax_docs."""
    import os
    from pathlib import Path

    from backend.core.config import INSTANCE_DIR

    override = os.environ.get("MONI_TAX_DOC_DIR", "").strip()
    url = os.environ.get("DATABASE_URL", "")
    base = Path(url.replace("sqlite:///", "", 1)).parent if url.startswith("sqlite:///") else INSTANCE_DIR
    d = Path(override) if override else base / "tax_docs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def attach_document(db: Session, merchant: Merchant, user: User, entry_id: int, filename: str, content_type: str,
                    data_b64: str) -> Dict[str, Any]:
    """Đính chứng từ vào một khoản chi của chính quán. Khoản 'thiếu chứng từ' thành 'hợp lệ';
    khoản chi tiền mặt từ ngưỡng 5tr vẫn giữ cảnh báo (chứng từ không thay được yêu cầu chuyển khoản)."""
    import base64
    import secrets as _secrets

    entry = db.query(LedgerEntry).filter(LedgerEntry.id == entry_id, LedgerEntry.merchant_id == merchant.id).first()
    if entry is None or entry.direction != "out":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy khoản chi.")
    if content_type not in DOC_TYPES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Chỉ nhận ảnh JPG, PNG hoặc PDF.")
    try:
        raw = base64.b64decode(data_b64, validate=True)
    except Exception:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Tệp không hợp lệ.")
    if not raw or len(raw) > DOC_MAX_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Tệp tối đa 3 MB.")
    magic, ext = DOC_TYPES[content_type]
    if not raw.startswith(magic):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Nội dung tệp không khớp định dạng.")
    key = f"{merchant.id}_{entry.id}_{_secrets.token_hex(8)}{ext}"
    (_doc_dir() / key).write_bytes(raw)
    safe_name = "".join(c for c in (filename or "chung-tu") if c.isalnum() or c in " ._-()")[:120] or "chung-tu"
    doc = TaxDocument(merchant_id=merchant.id, ledger_entry_id=entry.id, filename=safe_name, content_type=content_type,
                      size_bytes=len(raw), storage_key=key, uploaded_by_user_id=user.id,
                      uploaded_at=get_settings().today.isoformat())
    db.add(doc)
    if entry.tax_doc_status in ("missing_doc", "pending_doc"):
        entry.tax_doc_status = "tax_eligible"
    db.commit()
    write_audit_log(db, actor_email=user.email, actor_role=user.role, action="TAX_DOC_ATTACHED",
                    resource=f"/api/v1/tax/expenses/{entry.id}/documents", status_code=201, merchant_id=merchant.id,
                    detail=f"Đính chứng từ {content_type} {len(raw)} byte vào khoản chi #{entry.id}")
    return {"ok": True, "document": _doc_out(doc), "entry_tax_doc_status": entry.tax_doc_status,
            "summary": get_tax_summary(db, merchant)}


def _doc_out(d: TaxDocument) -> Dict[str, Any]:
    return {"id": d.id, "ledger_entry_id": d.ledger_entry_id, "filename": d.filename, "content_type": d.content_type,
            "size_bytes": d.size_bytes, "uploaded_at": d.uploaded_at}


def document_file(db: Session, merchant: Merchant, doc_id: int):
    d = db.query(TaxDocument).filter(TaxDocument.id == doc_id, TaxDocument.merchant_id == merchant.id).first()
    if d is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy chứng từ.")
    path = _doc_dir() / d.storage_key
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tệp chứng từ không còn trên máy chủ.")
    return d, path


def documents_by_entry(db: Session, merchant_id: str) -> Dict[int, List[Dict[str, Any]]]:
    out: Dict[int, List[Dict[str, Any]]] = {}
    for d in db.query(TaxDocument).filter(TaxDocument.merchant_id == merchant_id).order_by(TaxDocument.id).all():
        out.setdefault(d.ledger_entry_id, []).append(_doc_out(d))
    return out


def annual_revenue_estimate(db: Session, merchant: Merchant) -> Dict[str, Any]:
    """Một nguồn số duy nhất cho module khác (khiên tin nhắn đọc cùng con số với Sổ Thuế)."""
    s = get_tax_summary(db, merchant)
    return {"annual_estimate": s["annualized_revenue_est"], "threshold": s["threshold"],
            "pct_of_threshold": s["threshold_pct"], "recorded_net": s["revenue_ytd"],
            "window_days": s["observed_days"], "regime_code": s["regime_code"]}


def set_opening_revenue(db: Session, merchant: Merchant, year: int, months: Dict[int, float],
                        note: str = "") -> Dict[str, Any]:
    """Chủ quán tự khai doanh thu các tháng TRƯỚC khi dùng Moni. Tháng đã có giao dịch trong app thì không
    khai được (tránh tính hai lần). Số 0 = xóa dòng tự khai của tháng đó."""
    today = get_settings().today
    if year > today.year:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Chưa đến năm này.")
    lines = revenue_lines(db, merchant, year)
    app_months = {int(d[5:7]) for d, _ in _app_revenue_points(lines)}
    first_app_month = min(app_months) if app_months else 13
    for m, amount in months.items():
        if not 1 <= m <= 12:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Tháng từ 1 đến 12.")
        if m >= first_app_month:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"Tháng {m} đã có giao dịch trong Moni; chỉ tự khai các tháng trước tháng {first_app_month}.")
        if year == today.year and m > today.month:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Tháng {m} chưa đến.")
        if amount < 0 or amount > 50_000_000_000:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Số tiền không hợp lệ.")
    now = today.isoformat()
    for m, amount in months.items():
        row = (db.query(TaxOpeningRevenue)
               .filter(TaxOpeningRevenue.merchant_id == merchant.id, TaxOpeningRevenue.year == year,
                       TaxOpeningRevenue.month == m).first())
        if amount == 0:
            if row is not None:
                db.delete(row)
            continue
        if row is None:
            db.add(TaxOpeningRevenue(merchant_id=merchant.id, year=year, month=m, amount=float(amount),
                                     note=note[:200], updated_at=now))
        else:
            row.amount, row.note, row.updated_at = float(amount), note[:200], now
    db.commit()
    return get_tax_summary(db, merchant, year)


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
