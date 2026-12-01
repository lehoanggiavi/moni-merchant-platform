"""Cashflow Management Hybrid RAG Service (Google Gemini 3.5 Flash + gemini-embedding-001)."""
from __future__ import annotations

import json
import math
import re
import time
import unicodedata
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.security import mask_pii
from backend.models.entities import LedgerEntry, Merchant, SupplierInvoice, TttTransfer, User
from backend.models.sono import SnDebt, SnRelationship
from backend.schemas.cfo import CashflowRagRequest
from backend.services.audit_service import write_audit_log
from backend.services.cfo_service import (
    get_cfo_dashboard,
    load_industry_profiles,
    simulate_cashflow_plan,
)
from backend.services.gemini_client import call_gemini_generate_json, embed_texts_gemini

ALLOWED_PLAN_ACTIONS = {
    "withdraw_ttt",
    "collect_debt",
    "reschedule_invoice",
    "split_invoice",
    "cut_optional_expense",
    "vay_nhanh",
}

_STOPWORDS = {
    "la", "va", "cua", "cho", "voi", "trong", "nay", "kia", "nao", "sao", "the", "gi",
    "co", "khong", "duoc", "nhung", "cac", "mot", "nhieu", "it", "den", "tu", "ve",
    "thi", "ma", "de", "nhu", "hay", "hoac", "bi", "se", "da", "dang", "toi", "minh",
    "ban", "quan", "dong", "tien",
}


@dataclass(frozen=True)
class CashflowChunk:
    chunk_id: str
    source_type: str
    title: str
    text: str
    pinned: bool = False
    keywords: Tuple[str, ...] = ()


def _strip_accents(text: str) -> str:
    if not text:
        return ""
    norm = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    cleaned = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9\s_]", " ", cleaned.lower()).strip()


def _tokenize_vi(text: str) -> List[str]:
    norm = _strip_accents(text)
    toks = [t for t in norm.split() if len(t) >= 2 and t not in _STOPWORDS]
    bigrams = [f"{toks[i]}_{toks[i + 1]}" for i in range(len(toks) - 1)]
    return toks + bigrams


def _load_tax_rules() -> Dict[str, Any]:
    path = get_settings().tax_config_path
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"threshold": 1_000_000_000, "cash_expense_limit": 5_000_000, "default_ttt_apy": 0.045}


def _build_static_cashflow_kb() -> List[CashflowChunk]:
    """Build domain knowledge chunks from live tax/industry configs & MoMo CFO playbooks."""
    tax_cfg = _load_tax_rules()
    profiles = load_industry_profiles()
    threshold = float(tax_cfg.get("threshold", 1_000_000_000))
    cash_limit = float(tax_cfg.get("cash_expense_limit", 5_000_000))
    ttt_apy_pct = round(float(tax_cfg.get("default_ttt_apy", 0.045)) * 100.0, 2)

    industry_lines = [
        f"- {p.get('label', code)} ({code}): {p.get('cashflow_note', '')}"
        for code, p in profiles.items()
    ]

    return [
        CashflowChunk(
            chunk_id="kb_idle_formula",
            source_type="policy_kb",
            title="Công thức Tiền thảnh thơi & Quỹ phòng thân",
            text=(
                "Công thức chuẩn quản lý dòng tiền Moni CFO: "
                "Tiền khả dụng = Tiền thực Ví Đối Tác - Tiền cọc khách khóa cứng (nếu có). "
                "Tiền thảnh thơi có thể quét = Tiền khả dụng - Tổng hóa đơn phải trả trong 7 ngày tới - Quỹ phòng thân vận hành "
                "(làm tròn xuống bội số 500,000đ). "
                "Quỹ phòng thân = max(6,000,000đ, 30% định phí tháng). "
                "Chỉ đề xuất quét sang Túi Thần Tài khi tiền thảnh thơi >= 2,000,000đ và dự báo 14 ngày không âm."
            ),
            keywords=("thanh thoi", "cong thuc", "phong than", "tien kha dung", "quet"),
        ),
        CashflowChunk(
            chunk_id="kb_ttt_vs_loan",
            source_type="policy_kb",
            title="Túi Thần Tài vs MoMo Vay Nhanh",
            text=(
                f"Túi Thần Tài sinh lời ước tính {ttt_apy_pct}%/năm và rút về Ví Đối Tác 0đ phí/lãi tức thì để trả nhà cung cấp, "
                "nên luôn ưu tiên rút Túi Thần Tài trước khi vay. "
                "MoMo Vay Nhanh Nhà Bán Hàng là hạn mức tín dụng cầu nối mở khóa theo Điểm Minh Bạch và tỷ lệ doanh thu MoMo QR; "
                "chỉ dùng Vay Nhanh khi đã rút hết Túi Thần Tài hoặc cần giữ đúng hẹn/chiết khấu với nhà cung cấp mà không giãn kỳ được."
            ),
            keywords=("tui than tai", "vay nhanh", "lai suat", "sinh loi", "diem minh bach", "casa"),
        ),
        CashflowChunk(
            chunk_id="kb_deficit_playbook",
            source_type="policy_kb",
            title="Thứ tự ưu tiên xử lý thiếu hụt dòng tiền 14 ngày",
            text=(
                "Khi dự báo 14 ngày có ngày âm quỹ, thứ tự xử lý tối ưu chi phí lãi: "
                "(1) Rút tiền từ Túi Thần Tài (0đ lãi); "
                "(2) Nhắc thu công nợ khách hàng đã xác nhận qua link MoMo QR; "
                "(3) Ưu tiên giữ tiền mặt trả lương nhân viên & nguyên liệu thiết yếu, thương lượng giãn hạn (7-21 ngày) hoặc chia kỳ (split_invoice) các hóa đơn lớn chưa khẩn cấp; "
                "(4) Chỉ dùng MoMo Vay Nhanh cho phần thiếu hụt còn lại. Mọi phương án hành động phải chạy mô phỏng lại trước khi chủ quán bấm duyệt."
            ),
            keywords=("thieu hut", "am quy", "uu tien", "luong", "gian han", "chia ky", "nhap hang"),
        ),
        CashflowChunk(
            chunk_id="kb_industry_rules",
            source_type="policy_kb",
            title="Đặc thù dòng tiền 4 ngành & Nguyên tắc khoanh tiền",
            text=(
                "Nguyên tắc dòng tiền thích ứng theo từng ngành:\n"
                + "\n".join(industry_lines)
                + "\nLưu ý: Ngành Dịch vụ khóa cứng tiền cọc khách (escrow_deposit_locked) để tránh tiêu lạm tiền chưa làm dịch vụ; "
                "ngành Online COD tách riêng tiền COD chờ sàn đối soát (cod_pending_excluded) và chỉ cộng vào dự báo đúng ngày sàn giải ngân."
            ),
            keywords=("nganh", "coc", "escrow", "cod", "vo ket", "doi soat"),
        ),
        CashflowChunk(
            chunk_id="kb_sono_two_way",
            source_type="policy_kb",
            title="Liên thông Sổ Nợ Hai Phía vào Dòng tiền",
            text=(
                "Trong hệ thống Sổ Nợ Hai Phía, chỉ các khoản nợ khách đã bấm xác nhận (confirmed_locked hoặc partially_paid) "
                "mới được xem là công nợ đáng tin cậy để đưa vào kế hoạch thu hồi dòng tiền. "
                "Các dòng nợ một phía (one_sided), chờ khách xác nhận (pending_confirm) hoặc đang báo sai (disputed) "
                "chưa được tính vào tiền nhàn rỗi hay dự báo thu chắc chắn. "
                "Khi khách trả nợ qua MoMo QR, giao dịch ghi category='debt_collection' và không tính trùng vào doanh thu bán mới."
            ),
            keywords=("so no", "hai phia", "xac nhan", "tranh chap", "ban chiu", "thu no"),
        ),
        CashflowChunk(
            chunk_id="kb_tax_cashflow",
            source_type="policy_kb",
            title="Quy tắc chi trả & Thuế Hộ kinh doanh 2026 liên quan Dòng tiền",
            text=(
                f"Theo Nghị định 141/2026 & NĐ 68/2026, ngưỡng doanh thu miễn thuế GTGT/TNCN của hộ kinh doanh là {threshold:,.0f}đ/năm. "
                f"Với hóa đơn nhập hàng/chi phí từ {cash_limit:,.0f}đ trở lên, chủ quán nên thanh toán không dùng tiền mặt (chuyển khoản / MoMo) "
                "để đảm bảo chứng từ chi phí hợp lệ khi đối chiếu Sổ Thuế 2026 và giữ Điểm Minh Bạch cao."
            ),
            keywords=("thue", "1 ty", "5 trieu", "tien mat", "chuyen khoan", "nd 68", "nd 141"),
        ),
    ]


def _build_dynamic_merchant_chunks(db: Session, merchant: Merchant, dash: Dict[str, Any]) -> List[CashflowChunk]:
    # Tên khách không bao giờ rời máy chủ: thay bằng mã tạm, bảng tra ngược giữ trong dash["_rag_pseudonyms"].
    pseudonyms: Dict[str, str] = dash.setdefault("_rag_pseudonyms", {})
    """Extract merchant-scoped, PII-masked cashflow chunks from live SQLAlchemy state."""
    chunks: List[CashflowChunk] = []
    cur_date = get_settings().today
    bal = dash["balances"]
    f = dash["formula"]
    fc = dash["forecast"]
    ag = dash["agent_action"]
    vn = dash["vay_nhanh"]
    prof = dash["profile"]

    # 1. Pinned Core Liquidity & Formula Summary
    core_lines = [
        f"Cửa hàng: {merchant.name} (Ngành: {prof['label']}, {merchant.city}). Ngày hệ thống: {cur_date.isoformat()}.",
        f"Ví Đối Tác tổng: {bal['wallet_balance']:,.0f}đ | Tiền khả dụng: {bal['spendable_wallet']:,.0f}đ | Túi Thần Tài: {bal['ttt_balance']:,.0f}đ (+{bal['ttt_apy'] * 100:.1f}%/năm).",
        f"Phải trả 7 ngày tới: {f['upcoming_payables_7d']:,.0f}đ | Tổng phải trả chờ thanh toán: {f['total_pending_payables']:,.0f}đ | Quỹ phòng thân: {f['safety_buffer']:,.0f}đ.",
        f"Tiền thảnh thơi có thể quét: {f['idle_cash_available']:,.0f}đ (ước tính lãi 14 ngày: {ag.get('est_yield_delta', 0):,.0f}đ, lãi năm hiện tại: {bal['est_annual_yield']:,.0f}đ).",
    ]
    if f["escrow_deposit_locked"] > 0:
        core_lines.append(f"Tiền cọc khách khóa cứng (không được tiêu): {f['escrow_deposit_locked']:,.0f}đ.")
    if f["cod_pending_excluded"] > 0:
        core_lines.append(f"Tiền COD sàn đang giữ chờ đối soát (chưa cộng vào Ví): {f['cod_pending_excluded']:,.0f}đ.")
    core_lines.append(
        f"Trạng thái dòng tiền 14 ngày [{ag['mode']} - {ag['severity']}]: {ag['title']} — {ag['message']} "
        f"(Số dư dự báo thấp nhất: {fc['min_projected_wallet']:,.0f}đ, số ngày âm: {fc['negative_days']}, ngày âm đầu: {fc['first_negative_date'] or 'Không có'})."
    )
    core_lines.append(
        f"MoMo Vay Nhanh: hạn mức mở khóa {vn['unlocked_limit']:,.0f}đ, lãi suất {vn['apr_pct']}%/năm, Điểm Minh Bạch {vn['transparency_score']}/100, tỷ lệ thu QR {vn['momo_qr_ratio_pct']}%."
    )
    chunks.append(
        CashflowChunk(
            chunk_id="merchant_core_summary",
            source_type="core_summary",
            title="Tổng quan Thanh khoản, Công thức Tiền thảnh thơi & Trạng thái CFO",
            text=mask_pii("\n".join(core_lines)),
            pinned=True,
            keywords=("tong quan", "so du", "vi", "tui than tai", "thanh thoi", "vay nhanh"),
        )
    )

    # 2. 14-day Forecast & Daily Cashflow Bottlenecks
    meta = fc.get("model_meta") or {}
    notable_days = [
        d
        for d in fc.get("days", [])
        if float(d["projected_wallet"]) < float(f["safety_buffer"])
        or d.get("due_notes")
        or float(d["inflow"]) > float(meta.get("weekend_avg", 0) or 0) * 1.3
    ]
    day_lines = [
        f"Phương pháp dự báo: {meta.get('method', 'fallback')} ({meta.get('observed_days', 0)} ngày lịch sử). "
        f"Doanh thu trung bình ngày thường: {float(meta.get('weekday_avg', 0)):,.0f}đ/ngày | Cuối tuần: {float(meta.get('weekend_avg', 0)):,.0f}đ/ngày | Xu hướng gần đây: {meta.get('trend_pct', 0)}%.",
        f"Mức dự báo thấp nhất 14 ngày: {fc['min_projected_wallet']:,.0f}đ | Thiếu hụt tối đa: {ag.get('deficit_amount', 0):,.0f}đ.",
    ]
    for d in notable_days[:8]:
        notes = f" · Đến hạn: {', '.join(d['due_notes'])}" if d.get("due_notes") else ""
        day_lines.append(
            f"- Ngày {d['date']} ({d['label']}): Thu dự kiến {d['inflow']:,.0f}đ, Chi dự kiến {d['outflow']:,.0f}đ -> Số dư dự báo {d['projected_wallet']:,.0f}đ{notes}."
        )
    chunks.append(
        CashflowChunk(
            chunk_id="merchant_forecast_14d",
            source_type="forecast",
            title="Chi tiết Dự báo Dòng tiền 14 ngày & Ngày điểm nghẽn",
            text=mask_pii("\n".join(day_lines)),
            keywords=("du bao", "14 ngay", "am quy", "diem nghen", "ngay nao", "tuan toi"),
        )
    )

    # 3. Pending Supplier Invoices (Payables)
    pending_invs = [p for p in dash["payables"] if p["status"] == "pending"]
    if pending_invs:
        inv_lines = [
            f"Tổng {len(pending_invs)} hóa đơn NCC chờ trả (tổng {f['total_pending_payables']:,.0f}đ):"
        ]
        for p in pending_invs[:12]:
            recover_tag = " [Cọc vỏ két thu hồi được]" if p["expense_group"] == "coc_vo_ket" else ""
            cash_tag = " [>=5tr nên chuyển khoản]" if float(p["amount"]) >= 5_000_000 else ""
            inv_lines.append(
                f"- ID={p['id']} | {p['supplier_name']} | Nhóm: {p['expense_group']} | Số tiền: {p['amount']:,.0f}đ | Hạn: {p['due_date']} (còn {p['days_left']} ngày){recover_tag}{cash_tag}. Ghi chú: {p['note']}."
            )
        chunks.append(
            CashflowChunk(
                chunk_id="merchant_pending_payables",
                source_type="payable",
                title=f"Danh sách {len(pending_invs)} Khoản phải trả NCC & Lương chờ thanh toán",
                text=mask_pii("\n".join(inv_lines)),
                keywords=("phai tra", "hoa don", "ncc", "nha cung cap", "luong", "nguyen lieu", "nhap hang", "5 trieu"),
            )
        )

    # Group summary for payables
    grp_lines = [
        f"- {g['label']} ({g['code']}): {g['pending_amount']:,.0f}đ ({g['share_pct']}% tổng phải trả)"
        for g in dash.get("payables_by_group", [])
        if float(g["pending_amount"]) > 0
    ]
    if grp_lines:
        chunks.append(
            CashflowChunk(
                chunk_id="merchant_payables_by_group",
                source_type="payable",
                title="Cơ cấu Khoản phải trả theo Nhóm chi phí",
                text=mask_pii("Phân bổ công nợ phải trả theo nhóm ngành:\n" + "\n".join(grp_lines)),
                keywords=("co cau", "nhom chi", "ty trong", "luong", "nguyen lieu", "mat bang"),
            )
        )

    # 4. Customer Debts (Partner CustomerDebt + Two-sided Sổ Nợ SnDebt)
    unpaid_debts = [d for d in dash.get("customer_debts", []) if d["status"] == "unpaid"]
    if unpaid_debts:
        d_lines = [
            f"Sổ nợ khách lẻ (CustomerDebt) chưa thu: {len(unpaid_debts)} khoản, tổng {dash['total_customer_receivables']:,.0f}đ:"
        ]
        for d in unpaid_debts[:10]:
            code = f"Khách #{d['id']}"
            pseudonyms[code] = str(d["customer_name"])
            d_lines.append(
                f"- ID={d['id']} | {code} | Số tiền: {d['amount']:,.0f}đ | Hạn: {d['due_date']}."
            )
        chunks.append(
            CashflowChunk(
                chunk_id="merchant_customer_debts",
                source_type="receivable",
                title="Công nợ Khách hàng mua chịu (Phải thu)",
                text=mask_pii("\n".join(d_lines)),
                keywords=("cong no", "khach no", "phai thu", "thu no", "mua chiu"),
            )
        )

    try:
        sn_rows = (
            db.query(SnDebt, SnRelationship)
            .join(SnRelationship, SnDebt.relationship_id == SnRelationship.id)
            .filter(
                SnRelationship.merchant_id == merchant.id,
                SnDebt.status.in_(("one_sided", "pending_confirm", "disputed", "confirmed_locked", "partially_paid")),
            )
            .all()
        )
        if sn_rows:
            confirmed_total = 0
            unconfirmed_total = 0
            sn_lines: List[str] = []
            for sd, rel in sn_rows[:12]:
                rem = max(0, int(sd.amount) - int(sd.paid))
                if sd.status in ("confirmed_locked", "partially_paid"):
                    confirmed_total += rem
                    tag = "Đã xác nhận 2 phía (tin cậy)"
                else:
                    unconfirmed_total += rem
                    tag = f"Chưa chốt ({sd.status}) — KHÔNG tính vào dòng tiền chắc chắn"
                code = f"Sổ khách #{rel.id}"
                pseudonyms[code] = rel.merchant_alias
                sn_lines.append(
                    f"- {code}: còn {rem:,.0f}đ / {sd.amount:,.0f}đ | Trạng thái: {tag} | Hạn: {sd.due_date or 'Chưa hẹn'}."
                )
            header = (
                f"Sổ Nợ Hai Phía (SnDebt): Tổng đã xác nhận hai bên = {confirmed_total:,.0f}đ; "
                f"Chưa xác nhận / đang tranh chấp = {unconfirmed_total:,.0f}đ."
            )
            chunks.append(
                CashflowChunk(
                    chunk_id="merchant_sono_two_way",
                    source_type="sono_debt",
                    title="Công nợ từ Sổ Nợ Hai Phía (Phân tách Đã khớp vs Chờ xác nhận)",
                    text=mask_pii(header + "\n" + "\n".join(sn_lines)),
                    keywords=("so no", "hai phia", "xac nhan", "khach no", "thu no", "tranh chap"),
                )
            )
    except Exception:
        pass

    # 5. Industry Special Buckets: Deposits & COD Batches
    holding_deps = [dp for dp in dash.get("customer_deposits", []) if dp["status"] == "holding"]
    if holding_deps:
        dep_lines = [
            f"Phiếu cọc khách đang giữ khóa cứng (tổng {bal['escrow_deposit_balance']:,.0f}đ):"
        ] + [
            f"- {dp['customer_name']} | Dịch vụ: {dp['service_name']} | Tiền cọc: {dp['amount']:,.0f}đ | Ngày hẹn: {dp['appt_date']}."
            for dp in holding_deps[:10]
        ]
        chunks.append(
            CashflowChunk(
                chunk_id="merchant_escrow_deposits",
                source_type="liquidity",
                title="Chi tiết Tiền cọc khách hàng đang khóa cứng (Escrow)",
                text=mask_pii("\n".join(dep_lines)),
                keywords=("tien coc", "escrow", "khoa cung", "dich vu", "hoan coc"),
            )
        )

    pending_cods = [cb for cb in dash.get("cod_batches", []) if cb["status"] == "pending"]
    if pending_cods:
        cod_lines = [
            f"Các lô COD sàn thương mại điện tử đang chờ đối soát (tổng thực nhận {bal['cod_pending_balance']:,.0f}đ):"
        ] + [
            f"- {cb['platform_name']} ({cb['order_count']} đơn): Gross {cb['gross_amount']:,.0f}đ - Phí {cb['fee_amount']:,.0f}đ = Net {cb['net_amount']:,.0f}đ | Dự kiến về Ví: {cb['expected_date']}."
            for cb in pending_cods[:10]
        ]
        chunks.append(
            CashflowChunk(
                chunk_id="merchant_cod_batches",
                source_type="liquidity",
                title="Chi tiết Lô COD chờ sàn giải ngân",
                text=mask_pii("\n".join(cod_lines)),
                keywords=("cod", "san", "giai ngan", "tiktok", "shopee", "lazada", "ship", "hoan hang"),
            )
        )

    # 6. TttTransfer History
    ttt_hist = dash.get("ttt_history") or []
    if ttt_hist:
        t_lines = ["Lịch sử điều chuyển Túi Thần Tài gần nhất:"] + [
            f"- {t['action_date']}: {'Quét vào Túi TT' if t['direction'] == 'in_to_ttt' else 'Rút về Ví'} {t['amount']:,.0f}đ (Kỳ {t['hold_days']} ngày, lãi ước tính {t['est_yield']:,.0f}đ) — {t['note']}."
            for t in ttt_hist[:6]
        ]
        chunks.append(
            CashflowChunk(
                chunk_id="merchant_ttt_history",
                source_type="liquidity",
                title="Lịch sử Quét & Rút Túi Thần Tài",
                text=mask_pii("\n".join(t_lines)),
                keywords=("tui than tai", "lich su", "quet", "rut", "lai"),
            )
        )

    # 7. Historical Ledger Summary (Last 30 days + Notable recent entries)
    cutoff_30d = (cur_date - timedelta(days=30)).isoformat()
    ledger_rows = (
        db.query(LedgerEntry)
        .filter(LedgerEntry.merchant_id == merchant.id, LedgerEntry.entry_date >= cutoff_30d)
        .order_by(LedgerEntry.entry_date.desc(), LedgerEntry.id.desc())
        .all()
    )
    if ledger_rows:
        inflow_by_type: Dict[str, float] = {}
        outflow_by_type: Dict[str, float] = {}
        channel_totals: Dict[str, float] = {}
        for row in ledger_rows:
            amt = float(row.amount)
            channel_totals[row.channel] = channel_totals.get(row.channel, 0.0) + amt
            if row.direction == "in":
                inflow_by_type[row.flow_type] = inflow_by_type.get(row.flow_type, 0.0) + amt
            else:
                outflow_by_type[row.flow_type] = outflow_by_type.get(row.flow_type, 0.0) + amt

        total_in = sum(inflow_by_type.values())
        total_out = sum(outflow_by_type.values())
        l_lines = [
            f"Tổng hợp Sổ thu chi 30 ngày qua ({len(ledger_rows)} giao dịch từ {cutoff_30d} đến {cur_date.isoformat()}):",
            f"- Tổng thu: {total_in:,.0f}đ ("
            + ", ".join(f"{k}: {v:,.0f}đ" for k, v in sorted(inflow_by_type.items(), key=lambda x: -x[1]))
            + ")",
            f"- Tổng chi: {total_out:,.0f}đ ("
            + ", ".join(f"{k}: {v:,.0f}đ" for k, v in sorted(outflow_by_type.items(), key=lambda x: -x[1]))
            + ")",
            "- Theo kênh: " + ", ".join(f"{k}: {v:,.0f}đ" for k, v in sorted(channel_totals.items(), key=lambda x: -x[1])),
            "Một số giao dịch đáng chú ý gần đây:",
        ]
        top_recent = sorted(ledger_rows[:25], key=lambda r: float(r.amount), reverse=True)[:5]
        for r in top_recent:
            sign = "+" if r.direction == "in" else "-"
            l_lines.append(
                f"  * {r.entry_date} {r.entry_time}: {sign}{float(r.amount):,.0f}đ ({r.channel} · {r.flow_type} · {r.category})"
            )
        chunks.append(
            CashflowChunk(
                chunk_id="merchant_ledger_30d",
                source_type="ledger",
                title="Lịch sử Dòng tiền Thu/Chi thực tế 30 ngày gần nhất",
                text=mask_pii("\n".join(l_lines)),
                keywords=("lich su", "30 ngay", "thu chi", "doanh thu", "chi phi", "hoan don", "tien mat", "qr"),
            )
        )

    return chunks


def build_cashflow_corpus(db: Session, merchant: Merchant, dash: Optional[Dict[str, Any]] = None) -> Tuple[List[CashflowChunk], Dict[str, Any]]:
    """Build combined static KB + merchant-scoped dynamic cashflow chunks."""
    resolved_dash = dash or get_cfo_dashboard(db, merchant)
    chunks = _build_static_cashflow_kb() + _build_dynamic_merchant_chunks(db, merchant, resolved_dash)
    return chunks, resolved_dash


def _lexical_score(query: str, chunks: Sequence[CashflowChunk]) -> List[float]:
    q_tokens = _tokenize_vi(query)
    q_norm = _strip_accents(query)
    if not q_tokens:
        return [1.0 if c.pinned else 0.2 for c in chunks]

    doc_tokens = [_tokenize_vi(f"{c.title} {c.text} {' '.join(c.keywords)}") for c in chunks]
    n_docs = len(chunks)
    df: Dict[str, int] = {}
    for toks in doc_tokens:
        for tok in set(toks):
            df[tok] = df.get(tok, 0) + 1

    avg_dl = max(1.0, sum(len(t) for t in doc_tokens) / max(1, n_docs))
    raw_scores: List[float] = []
    for chunk, toks in zip(chunks, doc_tokens):
        tf: Dict[str, int] = {}
        for t in toks:
            tf[t] = tf.get(t, 0) + 1
        dl = max(1, len(toks))
        score = 0.0
        for qt in set(q_tokens):
            f_val = tf.get(qt, 0)
            if f_val <= 0:
                continue
            idf = math.log(1.0 + (n_docs - df.get(qt, 0) + 0.5) / (df.get(qt, 0) + 0.5))
            k1 = 1.3
            b = 0.6
            score += idf * (f_val * (k1 + 1.0)) / (f_val + k1 * (1.0 - b + b * dl / avg_dl))
        for kw in chunk.keywords:
            if kw in q_norm:
                score += 1.5
        raw_scores.append(score)

    max_s = max(raw_scores) if raw_scores else 0.0
    if max_s <= 0:
        return [0.5 if c.pinned else 0.0 for c in chunks]
    return [s / max_s for s in raw_scores]


def _cosine_similarities(query_vec: List[float], doc_vecs: Sequence[List[float]]) -> List[float]:
    q_arr = np.asarray(query_vec, dtype=np.float32)
    q_norm = float(np.linalg.norm(q_arr))
    if q_norm <= 1e-9:
        return [0.0] * len(doc_vecs)
    sims: List[float] = []
    for vec in doc_vecs:
        d_arr = np.asarray(vec, dtype=np.float32)
        d_norm = float(np.linalg.norm(d_arr))
        if d_norm <= 1e-9:
            sims.append(0.0)
        else:
            raw_cos = float(np.dot(q_arr, d_arr) / (q_norm * d_norm))
            sims.append(max(0.0, min(1.0, (raw_cos + 1.0) * 0.5)))
    return sims


def retrieve_cashflow_chunks(
    query: str,
    chunks: Sequence[CashflowChunk],
    *,
    top_k: int = 6,
) -> Tuple[List[Dict[str, Any]], str]:
    """Retrieve top-K chunks via Hybrid Google Embedding + Vietnamese Lexical fusion."""
    if not chunks:
        return [], "lexical_only"

    lex_scores = _lexical_score(query, chunks)
    vec_scores: Optional[List[float]] = None
    embedding_mode = "lexical_only"

    cfg = get_settings()
    if cfg.gemini_api_key:
        doc_texts = [f"{c.title}\n{c.text}" for c in chunks]
        doc_vecs = embed_texts_gemini(doc_texts, task_type="RETRIEVAL_DOCUMENT")
        q_vecs = embed_texts_gemini([query], task_type="RETRIEVAL_QUERY") if doc_vecs else None
        if doc_vecs and q_vecs and len(doc_vecs) == len(chunks):
            vec_scores = _cosine_similarities(q_vecs[0], doc_vecs)
            embedding_mode = "gemini_embedding"

    scored: List[Tuple[float, int, CashflowChunk]] = []
    for idx, chunk in enumerate(chunks):
        lex = lex_scores[idx]
        if vec_scores is not None:
            combined = 0.65 * vec_scores[idx] + 0.35 * lex
        else:
            combined = lex
        if chunk.pinned:
            combined = max(combined, 0.72)
        scored.append((combined, idx, chunk))

    pinned_items = [item for item in scored if item[2].pinned]
    non_pinned = sorted([item for item in scored if not item[2].pinned], key=lambda x: (-x[0], x[1]))

    selected = (pinned_items + non_pinned)[: max(1, min(top_k, len(chunks)))]
    retrieved: List[Dict[str, Any]] = []
    for idx, (score, _, chunk) in enumerate(selected, start=1):
        snippet = chunk.text.replace("\n", " ").strip()
        if len(snippet) > 260:
            snippet = snippet[:257].rstrip() + "..."
        retrieved.append({
            "ref": f"S{idx}",
            "chunk_id": chunk.chunk_id,
            "source_type": chunk.source_type,
            "title": chunk.title,
            "text": chunk.text,
            "snippet": snippet,
            "score": round(float(score), 3),
            "retrieval_method": embedding_mode,
        })
    return retrieved, embedding_mode


def _build_deterministic_rag_plan(dash: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Build deterministic candidate steps for deficit or idle-cash sweep."""
    fc = dash["forecast"]
    f = dash["formula"]
    ttt = float(dash["balances"]["ttt_balance"])
    unlocked = float(dash["vay_nhanh"]["unlocked_limit"])
    min_proj = float(fc["min_projected_wallet"])
    deficit = max(0.0, -min_proj)
    pending = sorted(
        [p for p in dash["payables"] if p["status"] == "pending"],
        key=lambda x: (-float(x["amount"]), x["days_left"]),
    )
    debts = [d for d in dash["customer_debts"] if d["status"] == "unpaid"]

    if deficit > 0:
        steps: List[Dict[str, Any]] = []
        prio = 1
        covered = 0.0
        if ttt > 0:
            steps.append({
                "priority": prio,
                "action_type": "withdraw_ttt",
                "target_id": None,
                "amount": ttt,
                "defer_days": None,
                "deadline": "Ngay hôm nay",
                "why": f"Rút {ttt:,.0f}đ từ Túi Thần Tài về Ví (0đ lãi vay).",
            })
            covered += ttt
            prio += 1
        for d in debts[:2]:
            steps.append({
                "priority": prio,
                "action_type": "collect_debt",
                "target_id": d["id"],
                "amount": float(d["amount"]),
                "defer_days": None,
                "deadline": f"Trước {d['due_date']}",
                "why": f"Thu hồi công nợ {float(d['amount']):,.0f}đ từ {mask_pii(d['customer_name'])}.",
            })
            covered += float(d["amount"])
            prio += 1
        rem_need = max(0.0, deficit - covered)
        deferrable = [p for p in pending if p["expense_group"] not in ("luong", "luong_tho")] or pending
        for inv in deferrable:
            if rem_need <= 0:
                break
            inv_amt = float(inv["amount"])
            pay_now = max(0.0, round(inv_amt - rem_need - 5_000_000.0, -5))
            if inv_amt <= rem_need * 1.15 or pay_now < 500_000.0:
                steps.append({
                    "priority": prio,
                    "action_type": "reschedule_invoice",
                    "target_id": inv["id"],
                    "amount": inv_amt,
                    "defer_days": 16,
                    "deadline": f"Trước {inv['due_date']}",
                    "why": f"Giãn hạn hóa đơn '{mask_pii(inv['supplier_name'])}' ({inv_amt:,.0f}đ) +16 ngày để ưu tiên dòng tiền thiết yếu.",
                })
                rem_need = max(0.0, rem_need - inv_amt)
            else:
                steps.append({
                    "priority": prio,
                    "action_type": "split_invoice",
                    "target_id": inv["id"],
                    "amount": pay_now,
                    "defer_days": 16,
                    "deadline": f"Trước {inv['due_date']}",
                    "why": f"Chia kỳ '{mask_pii(inv['supplier_name'])}': trả trước {pay_now:,.0f}đ, giãn phần còn lại +16 ngày.",
                })
                rem_need = 0.0
            prio += 1
        if rem_need > 0 and unlocked > 0:
            steps.append({
                "priority": prio,
                "action_type": "vay_nhanh",
                "target_id": None,
                "amount": min(unlocked, rem_need + 2_000_000.0),
                "defer_days": None,
                "deadline": f"Trước {fc['first_negative_date']}",
                "why": "Bù phần thiếu hụt còn lại bằng MoMo Vay Nhanh.",
            })
        if steps:
            return {
                "title": "Phương án gỡ thiếu hụt dòng tiền (Ưu tiên 0đ lãi)",
                "summary": "Kết hợp rút Túi Thần Tài, thu nợ khách và giãn/chia kỳ hóa đơn không thiết yếu.",
                "steps": steps,
            }
    elif float(f["idle_cash_available"]) >= 2_000_000.0 and debts:
        return {
            "title": "Tăng vùng đệm & thu sớm công nợ",
            "summary": "Thu công nợ quá/sắp hạn để gia tăng tiền thảnh thơi quét Túi Thần Tài.",
            "steps": [
                {
                    "priority": 1,
                    "action_type": "collect_debt",
                    "target_id": debts[0]["id"],
                    "amount": float(debts[0]["amount"]),
                    "defer_days": None,
                    "deadline": f"Trước {debts[0]['due_date']}",
                    "why": f"Thu {float(debts[0]['amount']):,.0f}đ từ {mask_pii(debts[0]['customer_name'])}.",
                }
            ],
        }
    return None


def _build_local_rag_fallback(
    question: str,
    retrieved: List[Dict[str, Any]],
    dash: Dict[str, Any],
) -> Dict[str, Any]:
    """Synthesize a citation-grounded cashflow answer when Gemini API is offline or unavailable."""
    bal = dash["balances"]
    f = dash["formula"]
    fc = dash["forecast"]
    ag = dash["agent_action"]

    ref_by_id = {item["chunk_id"]: item["ref"] for item in retrieved}
    core_ref = ref_by_id.get("merchant_core_summary", retrieved[0]["ref"] if retrieved else "S1")
    fc_ref = ref_by_id.get("merchant_forecast_14d", core_ref)

    key_metrics = [
        f"Ví khả dụng: {bal['spendable_wallet']:,.0f}đ",
        f"Túi Thần Tài: {bal['ttt_balance']:,.0f}đ",
        f"Tiền thảnh thơi: {f['idle_cash_available']:,.0f}đ",
        f"Thấp nhất 14 ngày: {fc['min_projected_wallet']:,.0f}đ",
    ]

    highlights: List[str] = []
    for item in retrieved:
        if item["chunk_id"] == "merchant_core_summary":
            continue
        first_line = item["text"].splitlines()[0].strip()
        highlights.append(f"[{item['ref']}] {item['title']}: {first_line}")
        if len(highlights) >= 3:
            break

    if float(fc["min_projected_wallet"]) < 0:
        answer = (
            f"[{core_ref}] Dòng tiền 14 ngày tới của {dash['merchant']['name']} dự báo âm thấp nhất "
            f"{abs(float(fc['min_projected_wallet'])):,.0f}đ ({fc['negative_days']} ngày âm, bắt đầu từ {fc['first_negative_date']}) [{fc_ref}]. "
            f"Ví khả dụng hiện có {bal['spendable_wallet']:,.0f}đ và Túi Thần Tài có {bal['ttt_balance']:,.0f}đ."
        )
        recs = [
            f"Ưu tiên rút {bal['ttt_balance']:,.0f}đ từ Túi Thần Tài (0đ lãi) trước khi dùng Vay Nhanh [{core_ref}]."
            if bal["ttt_balance"] > 0
            else f"Túi Thần Tài đang bằng 0đ — cần thu hồi công nợ hoặc giãn/chia kỳ hóa đơn lớn [{core_ref}].",
            f"Xem chi tiết nguồn trích dẫn: " + "; ".join(highlights) if highlights else ag["message"],
        ]
    elif float(f["idle_cash_available"]) >= 2_000_000.0:
        answer = (
            f"[{core_ref}] Dòng tiền 14 ngày tới an toàn (thấp nhất {fc['min_projected_wallet']:,.0f}đ) [{fc_ref}]. "
            f"Sau khi trừ {f['upcoming_payables_7d']:,.0f}đ phải trả 7 ngày và {f['safety_buffer']:,.0f}đ quỹ phòng thân"
            + (f" (cùng {f['escrow_deposit_locked']:,.0f}đ tiền cọc khóa cứng)" if f["escrow_deposit_locked"] > 0 else "")
            + f", quán còn {f['idle_cash_available']:,.0f}đ tiền thảnh thơi có thể quét sang Túi Thần Tài (+{ag.get('est_yield_delta', 0):,.0f}đ/14 ngày)."
        )
        recs = highlights or [ag["message"]]
    else:
        answer = (
            f"[{core_ref}] {ag['title']}: {ag['message']} [{fc_ref}]. "
            + (" | ".join(highlights) if highlights else "")
        )
        recs = highlights or [ag["message"]]

    return {
        "answer": answer.strip(),
        "key_metrics": key_metrics,
        "action_recommendations": recs[:4],
        "suggested_plan": _build_deterministic_rag_plan(dash),
        "follow_up_questions": [
            "Ngày nào trong 14 ngày tới cần chuẩn bị tiền nhiều nhất?",
            "Có khoản phải trả nào từ 5 triệu trở lên cần chuyển khoản không?",
        ],
    }


def _sanitize_plan_steps(raw_steps: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw_steps, list):
        return []
    clean: List[Dict[str, Any]] = []
    for idx, step in enumerate(raw_steps[:6], start=1):
        if not isinstance(step, dict):
            continue
        act = str(step.get("action_type") or "").strip()
        if act not in ALLOWED_PLAN_ACTIONS:
            continue
        target_id = step.get("target_id")
        if target_id is not None:
            try:
                target_id = int(target_id)
            except (TypeError, ValueError):
                target_id = None
        amount = step.get("amount")
        if amount is not None:
            try:
                amount = max(0.0, float(amount))
            except (TypeError, ValueError):
                amount = None
        defer_days = step.get("defer_days")
        if defer_days is not None:
            try:
                defer_days = max(1, min(30, int(defer_days)))
            except (TypeError, ValueError):
                defer_days = None
        clean.append({
            "priority": int(step.get("priority") or idx),
            "action_type": act,
            "target_id": target_id,
            "amount": amount,
            "defer_days": defer_days,
            "deadline": str(step.get("deadline") or "")[:80],
            "why": str(step.get("why") or "")[:360],
        })
    return clean


def _generate_gemini_rag_answer(
    question: str,
    retrieved: List[Dict[str, Any]],
) -> Tuple[Optional[Dict[str, Any]], str]:
    context_blocks = "\n\n".join(
        f"[{item['ref']}] ({item['source_type']}) {item['title']}\n{item['text']}"
        for item in retrieved
    )

    system_prompt = (
        "Bạn là Trợ lý RAG Quản lý Dòng tiền (Moni CFO) của hộ kinh doanh Việt Nam trên MoMo.\n"
        "NGUYÊN TẮC BẮT BUỘC:\n"
        "1. Chỉ trả lời dựa CHÍNH XÁC vào các đoạn tài liệu & số liệu được truy xuất [S1], [S2]... ở bên dưới. KHÔNG bịa số tiền, ID hóa đơn, ngày tháng.\n"
        "2. Luôn gắn trích dẫn nguồn dạng [S1], [S2] ngay trong câu trả lời và khuyến nghị.\n"
        "3. Viết văn bản thuần tiếng Việt dễ đọc, KHÔNG dùng ký hiệu Markdown như ** hoặc ##.\n"
        "4. Nếu dữ liệu truy xuất không đủ để kết luận một chi tiết nào đó, nói rõ phần còn thiếu thay vì đoán.\n"
        "5. Chỉ đề xuất `suggested_plan` nếu câu hỏi liên quan đến xử lý thiếu hụt, tối ưu dòng tiền, quét Túi Thần Tài, giãn/trả hóa đơn hoặc thu nợ; "
        "chỉ dùng `action_type` trong {withdraw_ttt, collect_debt, reschedule_invoice, split_invoice, cut_optional_expense, vay_nhanh} và đúng ID xuất hiện trong nguồn "
        "(với reschedule_invoice/split_invoice, dùng defer_days từ 15 đến 21 để dời qua hẳn cửa sổ dự báo 14 ngày).\n"
        "LUÔN trả JSON đúng cấu trúc:\n"
        "{\n"
        '  "answer": "Câu trả lời tiếng Việt súc tích, rõ ràng, có [S1], [S2]...",\n'
        '  "key_metrics": ["Chỉ số 1: ...", "Chỉ số 2: ..."],\n'
        '  "action_recommendations": ["Khuyến nghị 1 [S1]", "Khuyến nghị 2 [S2]"],\n'
        '  "suggested_plan": null hoặc {\n'
        '    "title": "Tên phương án ngắn",\n'
        '    "summary": "Tóm tắt đánh đổi",\n'
        '    "steps": [\n'
        '      {"priority": 1, "action_type": "withdraw_ttt", "target_id": null, "amount": 5000000, "defer_days": null, "deadline": "Hôm nay", "why": "..."}\n'
        "    ]\n"
        "  },\n"
        '  "follow_up_questions": ["Câu hỏi gợi ý tiếp theo 1", "Câu hỏi gợi ý 2"]\n'
        "}"
    )

    user_prompt = (
        f"Câu hỏi của chủ quán trên trang Dòng tiền: {mask_pii(question)}\n\n"
        f"=== CÁC NGUỒN DỮ LIỆU ĐÃ TRUY XUẤT (RAG CONTEXT) ===\n{context_blocks}"
    )

    parsed, note = call_gemini_generate_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.2,
        thinking_level="LOW",
        timeout=22.0,
    )
    if parsed is None or not str(parsed.get("answer") or "").strip():
        return None, note
    return parsed, note


def get_cashflow_rag_status(db: Session, merchant: Merchant, user: User) -> Dict[str, Any]:
    """Return readiness & corpus coverage stats for Cashflow RAG on the CFO page."""
    cfg = get_settings()
    chunks, _ = build_cashflow_corpus(db, merchant)
    static_cnt = sum(1 for c in chunks if c.source_type == "policy_kb")
    dynamic_cnt = len(chunks) - static_cnt
    has_key = bool(cfg.gemini_api_key)
    mode_label = (
        f"Google Gemini RAG ({cfg.gemini_model} + {cfg.gemini_embedding_model})"
        if has_key
        else "RAG Nội bộ Offline (chưa gắn GEMINI_API_KEY)"
    )
    return {
        "ok": True,
        "ready": True,
        "has_api_key": has_key,
        "model": cfg.gemini_model,
        "embedding_model": cfg.gemini_embedding_model,
        "mode_label": mode_label,
        "corpus": {
            "total_chunks": len(chunks),
            "static_kb_chunks": static_cnt,
            "dynamic_merchant_chunks": dynamic_cnt,
        },
        "notes": f"Sẵn sàng truy xuất {len(chunks)} nguồn dữ liệu dòng tiền cho {merchant.name} ({user.email}).",
    }


def _mask_names_in_text(text: str, pseudonyms: Dict[str, str]) -> str:
    """Thay tên khách đã biết trong câu hỏi bằng mã tạm (không phân biệt hoa thường, tên dài trước)."""
    out = text or ""
    for code, name in sorted(pseudonyms.items(), key=lambda kv: -len(kv[1])):
        if name and len(name.strip()) >= 2:
            out = re.sub(re.escape(name.strip()), code, out, flags=re.IGNORECASE)
    return out


def _unmask_codes(value: Any, pseudonyms: Dict[str, str]) -> Any:
    """Đổi mã tạm về tên thật cho chủ quán đọc (mã dài trước để 'Khách #12' không bị 'Khách #1' ăn mất)."""
    if isinstance(value, str):
        out = value
        for code in sorted(pseudonyms, key=len, reverse=True):
            out = out.replace(code, pseudonyms[code])
        return out
    if isinstance(value, list):
        return [_unmask_codes(v, pseudonyms) for v in value]
    if isinstance(value, dict):
        return {k: _unmask_codes(v, pseudonyms) for k, v in value.items()}
    return value


def ask_cashflow_rag(
    db: Session,
    merchant: Merchant,
    user: User,
    payload: CashflowRagRequest,
) -> Dict[str, Any]:
    """Run end-to-end Hybrid RAG + Gemini 3.5 Flash + Deterministic Simulation on the Cashflow page."""
    t0 = time.perf_counter()
    cfg = get_settings()

    chunks, dash = build_cashflow_corpus(db, merchant)
    pseudonyms: Dict[str, str] = dash.get("_rag_pseudonyms", {})
    masked_question = _mask_names_in_text(payload.question, pseudonyms)
    retrieved, embedding_mode = retrieve_cashflow_chunks(masked_question, chunks, top_k=payload.top_k)

    if cfg.gemini_api_key:
        gen_res, status_note = _generate_gemini_rag_answer(masked_question, retrieved)
    else:
        gen_res = None
        status_note = "Chưa cấu hình GEMINI_API_KEY — đang dùng RAG truy xuất nội bộ."

    if gen_res is not None:
        engine_mode = "gemini_rag"
        rag_out = gen_res
        status_note = f"{status_note} · Retrieval: {embedding_mode}."
    else:
        engine_mode = "local_rag_fallback"
        rag_out = _build_local_rag_fallback(payload.question, retrieved, dash)
        if cfg.gemini_api_key:
            status_note = f"{status_note} Đã chuyển sang tổng hợp trực tiếp từ {len(retrieved)} nguồn truy xuất."

    verified_plan: Optional[Dict[str, Any]] = None
    raw_plan = rag_out.get("suggested_plan")
    if payload.include_plan_simulation and isinstance(raw_plan, dict):
        clean_steps = _sanitize_plan_steps(raw_plan.get("steps"))
        if clean_steps:
            sim = simulate_cashflow_plan(db, merchant, clean_steps)
            if any(s.get("feasible", True) for s in sim["validated_steps"]):
                verified_plan = {
                    "title": str(raw_plan.get("title") or "Phương án từ RAG Dòng tiền")[:180],
                    "summary": str(raw_plan.get("summary") or "")[:360],
                    "steps": sim["validated_steps"],
                    "simulation": {
                        "before": sim["before"],
                        "after": sim["after"],
                        "solves_deficit": sim["solves_deficit"],
                        "improvement_amount": sim["improvement_amount"],
                    },
                }

    has_deficit = float(dash["forecast"]["min_projected_wallet"]) < 0.0
    if payload.include_plan_simulation and has_deficit and (verified_plan is None or not verified_plan["simulation"]["solves_deficit"]):
        det_plan = _build_deterministic_rag_plan(dash)
        if det_plan and det_plan.get("steps"):
            det_sim = simulate_cashflow_plan(db, merchant, det_plan["steps"])
            if any(s.get("feasible", True) for s in det_sim["validated_steps"]) and (
                verified_plan is None
                or det_sim["solves_deficit"]
                or det_sim["after"]["min_projected_wallet"] > verified_plan["simulation"]["after"]["min_projected_wallet"]
            ):
                verified_plan = {
                    "title": det_plan["title"],
                    "summary": det_plan["summary"],
                    "steps": det_sim["validated_steps"],
                    "simulation": {
                        "before": det_sim["before"],
                        "after": det_sim["after"],
                        "solves_deficit": det_sim["solves_deficit"],
                        "improvement_amount": det_sim["improvement_amount"],
                    },
                }

    elapsed_ms = round((time.perf_counter() - t0) * 1000)
    rag_out = _unmask_codes(rag_out, pseudonyms)
    verified_plan = _unmask_codes(verified_plan, pseudonyms)

    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=merchant.id,
        action=f"CFO_RAG_{engine_mode.upper()}",
        resource="/api/v1/cfo/rag/ask",
        status_code=200,
        detail=mask_pii(payload.question)[:200],
    )

    return {
        "ok": True,
        "engine_mode": engine_mode,
        "model": cfg.gemini_model,
        "embedding_model": cfg.gemini_embedding_model,
        "embedding_mode": embedding_mode,
        "status_note": status_note,
        "question": payload.question,
        "answer": str(rag_out.get("answer") or ""),
        "key_metrics": [str(x) for x in (rag_out.get("key_metrics") or [])[:6]],
        "action_recommendations": [str(x) for x in (rag_out.get("action_recommendations") or [])[:5]],
        "follow_up_questions": [str(x) for x in (rag_out.get("follow_up_questions") or [])[:3]],
        "sources": [
            {
                "ref": item["ref"],
                "chunk_id": item["chunk_id"],
                "source_type": item["source_type"],
                "title": item["title"],
                "snippet": _unmask_codes(item["snippet"], pseudonyms),
                "score": item["score"],
                "retrieval_method": item["retrieval_method"],
            }
            for item in retrieved
        ],
        "retrieval_stats": {
            "total_chunks": len(chunks),
            "retrieved_count": len(retrieved),
            "vector_used": embedding_mode == "gemini_embedding",
            "latency_ms": elapsed_ms,
        },
        "verified_plan": verified_plan,
    }
