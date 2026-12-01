"""Sổ Thuế 2026: bóc tách doanh thu tính thuế từ sổ quỹ (ledger_entries) của quán.

Nguyên tắc:
- Mỗi khoản doanh thu chỉ tính MỘT lần, vào lúc tiền về (revenue_basis = "cash").
  Bán chịu chưa sinh doanh thu; khi khách trả nợ (debt_collection) mới tính. Tiền cọc chỉ thành doanh thu
  khi dịch vụ hoàn tất (service_completed). COD tính doanh thu gộp của lô đã đối soát, phí sàn là chi phí.
- Không tính: tiền cọc đang giữ, khoản vay, hoàn cọc. Hoàn tiền bán hàng thì trừ.
- Mọi ngưỡng, tỷ lệ, cách tính đọc từ config/tax_2026.json (admin chỉnh được). Cách tính chưa đối chiếu văn bản
  gốc thì gắn verified=false và giao diện ghi rõ "ước tính".
- Chỉ lập NHÁP số liệu. Không tự nộp thay chủ quán.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.models.accounts import TaxOpeningRevenue
from backend.models.entities import CodBatch, LedgerEntry, Merchant, SupplierInvoice, TaxFiling

# Nguồn doanh thu (flow_type="sales_rev") -> nhãn hiển thị. cod_settlement không dùng: thay bằng doanh thu gộp từ cod_batches.
REVENUE_SOURCES: Dict[str, str] = {
    "pos_sale": "Bán hàng tại quầy (QR, tiền mặt, POS)",
    "consumer_qr": "Khách quét QR MoMo",
    "general": "Bán hàng qua QR (Sổ Nợ)",
    "debt_collection": "Thu nợ bán chịu (tính lúc tiền về)",
    "service_completed": "Dịch vụ hoàn tất (chuyển từ tiền cọc)",
    "cod_gross": "Đơn COD đã đối soát (doanh thu gộp trước phí sàn)",
    "opening": "Tự khai: doanh thu trước khi dùng Moni (sổ giấy)",
    "other_sales": "Doanh thu khác",
}
NON_REVENUE_REFUND_CATEGORIES = {"deposit_refund"}  # hoàn cọc: tiền cọc chưa từng là doanh thu nên không trừ
DEFAULT_LEGAL = [
    {"ref": "NĐ 141/2026/NĐ-CP: ngưỡng miễn thuế hộ kinh doanh 1 tỷ đồng/năm (thay mức 500 triệu)", "verified": True},
    {"ref": "TT 18/2026/TT-BTC, sửa đổi bởi TT 50/2026/TT-BTC: mẫu 01/CNKD", "verified": True},
    {"ref": "Tỷ lệ % theo ngành và cách tính thuế khi vượt ngưỡng", "verified": False},
    {"ref": "Thời điểm ghi nhận doanh thu (lúc bán hay lúc thu tiền)", "verified": False},
]


def load_config() -> Dict[str, Any]:
    with open(get_settings().tax_config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _rates(cfg: Dict[str, Any], industry: str) -> Dict[str, Any]:
    inds = cfg.get("industries", {})
    r = inds.get(industry) or inds.get("khac") or {"label": "Ngành nghề khác", "vat_rate": 0.0, "pit_rate": 0.0}
    return {"code": industry if industry in inds else "khac", **r}


def _method(cfg: Dict[str, Any]) -> Dict[str, Any]:
    m = {"revenue_basis": "cash", "vat_base": "full_revenue", "pit_base": "revenue_above_threshold", "verified": False}
    m.update(cfg.get("estimate_method", {}))
    return m


def _year_entries(db: Session, merchant_id: str, year: int) -> List[LedgerEntry]:
    return (db.query(LedgerEntry)
            .filter(LedgerEntry.merchant_id == merchant_id, LedgerEntry.entry_date.like(f"{year}-%"))
            .order_by(LedgerEntry.entry_date, LedgerEntry.entry_time, LedgerEntry.id).all())


def _classify(e: LedgerEntry) -> Tuple[str, Optional[str]]:
    """(nhóm, mã nguồn). nhóm: revenue | refund | excluded | ignore."""
    if e.direction == "in" and e.flow_type == "sales_rev":
        if e.category == "cod_settlement":
            return "ignore", None  # thay bằng doanh thu gộp của lô COD
        return "revenue", e.category if e.category in REVENUE_SOURCES else "other_sales"
    if e.flow_type == "refund" and e.direction == "out":
        return ("excluded", "deposit_refund") if e.category in NON_REVENUE_REFUND_CATEGORIES else ("refund", e.category)
    if e.direction == "in":
        return "excluded", e.flow_type  # customer_deposit, loan_in, ...
    return "ignore", None


EXCLUDED_LABELS = {
    "customer_deposit": "Tiền cọc khách đang giữ (chưa làm dịch vụ)",
    "loan_in": "Khoản vay / ứng vốn",
    "deposit_refund": "Hoàn cọc cho khách",
}


def _entry_out(e: LedgerEntry) -> Dict[str, Any]:
    return {"id": e.id, "date": e.entry_date, "time": e.entry_time, "amount": float(e.amount), "channel": e.channel,
            "category": e.category, "note": e.note}


def _cod_batches(db: Session, merchant_id: str, year: int) -> List[CodBatch]:
    return (db.query(CodBatch)
            .filter(CodBatch.merchant_id == merchant_id, CodBatch.status == "settled",
                    CodBatch.settled_date.like(f"{year}-%")).all())


def revenue_lines(db: Session, merchant: Merchant, year: int) -> Dict[str, Any]:
    """Doanh thu tính thuế trong năm, kèm từng bút gốc để trả lời 'số này lấy từ đâu'."""
    by_source: Dict[str, Dict[str, Any]] = {}
    refunds: List[Dict[str, Any]] = []
    excluded: Dict[str, Dict[str, Any]] = {}
    by_month = [0.0] * 12
    for e in _year_entries(db, merchant.id, year):
        group, code = _classify(e)
        month = int(e.entry_date[5:7]) - 1
        if group == "revenue":
            s = by_source.setdefault(code, {"code": code, "label": REVENUE_SOURCES[code], "amount": 0.0, "entries": []})
            s["amount"] += float(e.amount)
            s["entries"].append(_entry_out(e))
            by_month[month] += float(e.amount)
        elif group == "refund":
            refunds.append(_entry_out(e))
            by_month[month] -= float(e.amount)
        elif group == "excluded":
            x = excluded.setdefault(code, {"code": code, "label": EXCLUDED_LABELS.get(code, code), "amount": 0.0,
                                           "entries": []})
            x["amount"] += float(e.amount)
            x["entries"].append(_entry_out(e))
    for b in _cod_batches(db, merchant.id, year):
        s = by_source.setdefault("cod_gross", {"code": "cod_gross", "label": REVENUE_SOURCES["cod_gross"],
                                               "amount": 0.0, "entries": []})
        s["amount"] += float(b.gross_amount)
        s["entries"].append({"id": f"cod-{b.id}", "date": b.settled_date, "amount": float(b.gross_amount),
                             "channel": "cod", "category": "cod_batch",
                             "note": f"{b.platform_name}: {b.order_count} đơn, phí sàn {float(b.fee_amount):,.0f}đ"})
        by_month[int(b.settled_date[5:7]) - 1] += float(b.gross_amount)
    opening = (db.query(TaxOpeningRevenue)
               .filter(TaxOpeningRevenue.merchant_id == merchant.id, TaxOpeningRevenue.year == year)
               .order_by(TaxOpeningRevenue.month).all())
    for o in opening:
        if float(o.amount) <= 0:
            continue
        s = by_source.setdefault("opening", {"code": "opening", "label": REVENUE_SOURCES["opening"], "amount": 0.0,
                                             "entries": [], "self_declared": True})
        s["amount"] += float(o.amount)
        s["entries"].append({"id": f"open-{o.id}", "date": f"{year}-{o.month:02d}-01", "amount": float(o.amount),
                             "channel": "tu_khai", "category": "opening", "note": f"Tháng {o.month}: {o.note or 'tự khai'}"})
        by_month[o.month - 1] += float(o.amount)
    gross = sum(s["amount"] for s in by_source.values())
    refund_total = sum(r["amount"] for r in refunds)
    return {
        "gross": round(gross), "refunds": round(refund_total), "net": round(gross - refund_total),
        "by_month": [round(v) for v in by_month],
        "sources": sorted(by_source.values(), key=lambda s: -s["amount"]),
        "refund_entries": refunds,
        "excluded": sorted(excluded.values(), key=lambda s: -s["amount"]),
        "opening_months": [o.month for o in opening if float(o.amount) > 0],
    }


def _app_revenue_points(lines: Dict[str, Any]) -> List[Tuple[str, float]]:
    """Giao dịch thật trong app (không gồm doanh thu tự khai)."""
    out = [(e["date"], e["amount"]) for s in lines["sources"] if s["code"] != "opening" for e in s["entries"]]
    out += [(r["date"], -r["amount"]) for r in lines["refund_entries"]]
    return out


def projection(lines: Dict[str, Any], today: date, year: int) -> Dict[str, Any]:
    """Dự báo doanh thu cả năm.

    - Nhịp: doanh thu trong app theo NGÀY LỊCH trong tối đa 90 ngày gần nhất (tính cả ngày không bán).
    - Nếu chủ quán đã tự khai đủ các tháng trước khi dùng app: cả năm = đã có từ đầu năm + nhịp × số ngày còn lại.
    - Chưa khai: cả năm = nhịp × 365 (giả định cả năm bán như hiện tại) và nhắc khai các tháng trước.
    - Không có giao dịch nào: không đoán (level no_data). Không dùng số mặc định."""
    pts = [(date.fromisoformat(d), a) for d, a in _app_revenue_points(lines) if d <= today.isoformat()]
    if not pts:
        if lines["opening_months"]:
            # Chỉ có doanh thu tự khai: các tháng còn lại tính bằng trung bình tháng đã khai.
            avg = lines["net"] / len(lines["opening_months"])
            remaining = 12 - max(lines["opening_months"])
            return {"method": "opening_monthly_avg", "window_days": 0, "data_since": None, "daily_run_rate": 0,
                    "monthly_avg": round(avg), "annual_estimate": round(lines["net"] + avg * remaining),
                    "missing_months": [m for m in range(1, max(lines["opening_months"])) if m not in lines["opening_months"]]}
        return {"method": "no_data", "window_days": 0, "data_since": None, "daily_run_rate": 0,
                "annual_estimate": 0, "missing_months": []}
    first = min(d for d, _ in pts)
    start = max(first, today - timedelta(days=89))
    window = (today - start).days + 1
    daily = sum(a for d, a in pts if d >= start) / window
    # Các tháng trước khi có dữ liệu trong app mà chủ quán chưa tự khai
    first_app_month = first.month if first.year == year else 1
    missing = [m for m in range(1, first_app_month) if m not in lines["opening_months"]]
    if first.year == year and not missing:
        remaining = (date(year, 12, 31) - today).days if today.year == year else 0
        annual, method = lines["net"] + daily * max(0, remaining), "ytd_plus_run_rate"
    else:
        annual, method = daily * 365, "calendar_run_rate_90d"
    return {"method": method, "window_days": window, "data_since": first.isoformat(), "daily_run_rate": round(daily),
            "annual_estimate": round(annual), "missing_months": missing}


def _vnd(v: float) -> str:
    return f"{v:,.0f}đ".replace(",", ".")


def _pct(r: float) -> str:
    return f"{r * 100:g}%".replace(".", ",")


def estimate_tax(revenue: float, cfg: Dict[str, Any], rates: Dict[str, Any]) -> Dict[str, Any]:
    threshold = float(cfg["threshold"])
    m = _method(cfg)
    if revenue <= threshold:
        return {"applies": False, "vat": 0, "pit": 0, "total": 0, "method": m,
                "formula": f"Doanh thu {_vnd(revenue)} chưa vượt ngưỡng {_vnd(threshold)}: không phải nộp thuế GTGT, TNCN."}
    vat_base = revenue if m["vat_base"] == "full_revenue" else revenue - threshold
    pit_base = revenue - threshold if m["pit_base"] == "revenue_above_threshold" else revenue
    vat, pit = vat_base * float(rates["vat_rate"]), pit_base * float(rates["pit_rate"])
    return {"applies": True, "vat": round(vat), "pit": round(pit), "total": round(vat + pit), "method": m,
            "formula": (f"GTGT = {_vnd(vat_base)} × {_pct(float(rates['vat_rate']))}; "
                        f"TNCN = {_vnd(pit_base)} × {_pct(float(rates['pit_rate']))}.")}


def cash_expense_alerts(db: Session, merchant_id: str, year: int, limit: float) -> List[Dict[str, Any]]:
    """Khoản chi tiền mặt từ ngưỡng trở lên (mặc định 5 triệu): nên chuyển khoản để có chứng từ."""
    out = []
    for e in _year_entries(db, merchant_id, year):
        if e.direction == "out" and e.channel == "cash" and float(e.amount) >= limit:
            out.append({"source": "ledger", "id": e.id, "date": e.entry_date, "amount": float(e.amount),
                        "counterparty": e.counterparty, "note": e.note})
    invs = (db.query(SupplierInvoice)
            .filter(SupplierInvoice.merchant_id == merchant_id, SupplierInvoice.payment_method == "cash",
                    SupplierInvoice.paid_date.like(f"{year}-%")).all())
    for i in invs:
        if float(i.paid_amount or i.amount) >= limit:
            out.append({"source": "invoice", "id": i.id, "date": i.paid_date, "amount": float(i.paid_amount or i.amount),
                        "counterparty": i.supplier_name, "note": i.invoice_code})
    return sorted(out, key=lambda x: x["date"])


def summary(db: Session, merchant: Merchant, year: Optional[int] = None) -> Dict[str, Any]:
    cfg = load_config()
    today = get_settings().today
    year = year or today.year
    rates = _rates(cfg, merchant.industry)
    lines = revenue_lines(db, merchant, year)
    proj = projection(lines, today, year)
    threshold = float(cfg["threshold"])
    income_threshold = float(cfg.get("income_method_threshold", 3_000_000_000))
    annual = proj["annual_estimate"]
    if proj["method"] == "no_data":
        level = "no_data"
    elif annual > income_threshold:
        level = "income_method"
    elif annual > threshold:
        level = "above_threshold"
    elif annual > threshold * 0.8:
        level = "near_threshold"
    else:
        level = "below_threshold"
    return {
        "merchant_id": merchant.id, "merchant_name": merchant.name, "year": year, "as_of": today.isoformat(),
        "industry": rates,
        "config": {"threshold": threshold, "income_method_threshold": income_threshold,
                   "cash_expense_limit": float(cfg.get("cash_expense_limit", 5_000_000)), "method": _method(cfg)},
        "revenue": lines,
        "projection": {**proj, "pct_of_threshold": round(annual / threshold * 100, 1) if threshold else None,
                       "level": level},
        "tax_estimate": {"on_recorded": estimate_tax(lines["net"], cfg, rates),
                         "on_projection": estimate_tax(annual, cfg, rates)},
        "quarters": [{"quarter": q, "revenue": round(sum(lines["by_month"][3 * q - 3:3 * q]))} for q in (1, 2, 3, 4)],
        "cash_expense_alerts": cash_expense_alerts(db, merchant.id, year,
                                                   float(cfg.get("cash_expense_limit", 5_000_000))),
        "legal": cfg.get("legal_refs", DEFAULT_LEGAL),
        "disclaimer": ("Số liệu bóc tách từ giao dịch ghi trong Moni; giao dịch ngoài app không có ở đây. "
                       "Thuế là ước tính theo cấu hình, chưa phải tờ khai. Chủ quán tự kê khai trên eTax."),
    }


def annual_revenue_estimate(db: Session, merchant: Merchant) -> Dict[str, Any]:
    """Một nguồn số duy nhất cho các module khác (vd khiên tin nhắn)."""
    s = summary(db, merchant)
    return {"annual_estimate": s["projection"]["annual_estimate"], "threshold": s["config"]["threshold"],
            "pct_of_threshold": s["projection"]["pct_of_threshold"], "recorded_net": s["revenue"]["net"],
            "level": s["projection"]["level"], "window_days": s["projection"]["window_days"]}


def _period_range(period: str) -> Tuple[str, str]:
    """'2026' (cả năm) hoặc '2026-Q4'."""
    try:
        if "-Q" in period:
            y, q = period.split("-Q")
            y, q = int(y), int(q)
            if q not in (1, 2, 3, 4):
                raise ValueError
            return f"{y}-{3 * q - 2:02d}", f"{y}-{3 * q:02d}"
        y = int(period)
        return f"{y}-01", f"{y}-12"
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Kỳ kê khai dạng 2026 hoặc 2026-Q4.")


def save_filing_draft(db: Session, merchant: Merchant, period: str, note: str = "") -> Dict[str, Any]:
    first_m, last_m = _period_range(period)
    year = int(first_m[:4])
    s = summary(db, merchant, year)
    months = range(int(first_m[5:]) - 1, int(last_m[5:]))
    revenue = float(sum(s["revenue"]["by_month"][m] for m in months))
    est = estimate_tax(revenue if "-Q" not in period else s["projection"]["annual_estimate"], load_config(),
                       s["industry"])
    # Theo quý: thuế ước tính phân bổ theo tỷ trọng doanh thu quý trên dự báo năm (chỉ để tham khảo).
    if "-Q" in period and est["applies"] and s["projection"]["annual_estimate"]:
        share = revenue / s["projection"]["annual_estimate"]
        est = {**est, "vat": round(est["vat"] * share), "pit": round(est["pit"] * share)}
    f = TaxFiling(merchant_id=merchant.id, period=period, form_code="01/CNKD", declared_revenue=round(revenue),
                  vat_amount=est["vat"], pit_amount=est["pit"], status="draft",
                  saved_at=get_settings().today.isoformat(),
                  note=(note or "Nháp số liệu từ Moni, chưa nộp. Chủ quán tự kê khai trên eTax.")[:500])
    db.add(f)
    db.commit()
    db.refresh(f)
    return filing_out(f)


def filing_out(f: TaxFiling) -> Dict[str, Any]:
    return {"id": f.id, "period": f.period, "form_code": f.form_code, "declared_revenue": f.declared_revenue,
            "vat_amount": f.vat_amount, "pit_amount": f.pit_amount, "status": f.status, "saved_at": f.saved_at,
            "note": f.note}


def list_filings(db: Session, merchant_id: str) -> List[Dict[str, Any]]:
    rows = db.query(TaxFiling).filter(TaxFiling.merchant_id == merchant_id).order_by(TaxFiling.id.desc()).all()
    return [filing_out(f) for f in rows]


def set_opening_revenue(db: Session, merchant: Merchant, year: int, months: Dict[int, float],
                        note: str = "") -> Dict[str, Any]:
    """Chủ quán tự khai doanh thu các tháng TRƯỚC khi dùng Moni. Tháng đã có giao dịch trong app thì không khai được
    (tránh tính hai lần). Số 0 = xóa dòng tự khai của tháng đó."""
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
    now = get_settings().today.isoformat()
    for m, amount in months.items():
        row = (db.query(TaxOpeningRevenue)
               .filter(TaxOpeningRevenue.merchant_id == merchant.id, TaxOpeningRevenue.year == year,
                       TaxOpeningRevenue.month == m).first())
        if amount == 0:
            if row is not None:
                db.delete(row)
            continue
        if row is None:
            row = TaxOpeningRevenue(merchant_id=merchant.id, year=year, month=m, amount=float(amount),
                                    note=note[:200], updated_at=now)
            db.add(row)
        else:
            row.amount, row.note, row.updated_at = float(amount), note[:200], now
    db.commit()
    return summary(db, merchant, year)
