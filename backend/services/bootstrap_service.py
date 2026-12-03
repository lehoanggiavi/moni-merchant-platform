"""Bootstrap development seed & dev-only safe reset across 4 demo merchants + Consumer + Admin."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Optional, Sequence

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.security import hash_password
from backend.models.entities import (
    TaxFiling,
    CodBatch,
    CustomerDebt,
    CustomerDeposit,
    IdempotencyRecord,
    LedgerEntry,
    Merchant,
    MoniActionDraft,
    MoniConversation,
    MoniMessage,
    RedLabelCandidate,
    RiskEvent,
    SupplierInvoice,
    TttTransfer,
    User,
)
from backend.models.tax import TaxDocument, TaxOpeningRevenue
from backend.models.recurring import RecurringExpense

DEMO_MERCHANT_IDS = ("cafe_moc", "taphoa_giahung", "spa_anyen", "shop_linhcod")


def _seed_year_history(db: Session, today: date, sales_profiles: dict, targets: Sequence[str]) -> None:
    """Backfill demo days only; imported history is already reflected in the wallet snapshot."""
    start = date(today.year, 1, 1)
    season = (1.04, 0.82, 0.94, 0.97, 1.00, 1.03, 1.02, 1.00, 1.03, 1.07, 1.10, 1.16)
    cost_profiles = {
        "an_uong": (0.40, "nguyen_lieu", "Nguyên liệu"),
        "ban_le": (0.68, "moi_si", "Nhập hàng bán lẻ"),
        "dich_vu": (0.30, "vat_tu", "Vật tư dịch vụ"),
        "online_cod": (0.60, "nhap_hang", "Nhập hàng online"),
    }
    for mid in targets:
        if mid not in DEMO_MERCHANT_IDS:
            continue
        merchant = db.get(Merchant, mid)
        if merchant is None:
            continue
        # A day already present remains intact, including the POS/refund demonstration cases.
        covered = {d for (d,) in db.query(LedgerEntry.entry_date).filter(
            LedgerEntry.merchant_id == mid, LedgerEntry.direction == "in",
            LedgerEntry.flow_type == "sales_rev", LedgerEntry.entry_date >= start.isoformat(),
            LedgerEntry.entry_date <= today.isoformat(),
        ).distinct()}
        declared = {m for (m,) in db.query(TaxOpeningRevenue.month).filter(
            TaxOpeningRevenue.merchant_id == mid, TaxOpeningRevenue.year == today.year,
            TaxOpeningRevenue.amount > 0,
        )}
        cogs_share, cogs_category, cogs_label = cost_profiles[merchant.industry]
        qr_ratio = min(1.0, max(0.0, float(merchant.momo_qr_ratio)))
        day = start
        while day <= today:
            iso = day.isoformat()
            if iso not in covered and day.month not in declared:
                jitter = 0.90 + ((day.toordinal() * 17 + len(mid)) % 21) / 100
                weekend = 1.18 if day.weekday() >= 5 else 0.96
                total = float(round(sales_profiles[mid][0] * season[day.month - 1] * jitter * weekend, -3))
                qr = float(round(total * qr_ratio, -3))
                for channel, revenue in (("momo_qr", qr), ("cash", total - qr)):
                    if revenue <= 0:
                        continue
                    common = dict(merchant_id=mid, entry_date=iso, entry_time="12:00",
                                  device_id="DEMO_HISTORY", shift_name="Tổng hợp ngày")
                    db.add(LedgerEntry(**common, direction="in", amount=revenue, channel=channel,
                                       counterparty="Khách hàng tổng hợp (mô phỏng)", flow_type="sales_rev",
                                       category="pos_sale", note="DEMO-YTD | Doanh thu tổng hợp ngày, dữ liệu mô phỏng"))
                    cogs = float(round(revenue * cogs_share, -3))
                    # Operating costs include owner pay; a small surplus stays in the business.
                    opex = revenue - cogs - float(round(revenue * 0.03, -3))
                    payment = "cash" if channel == "cash" else "bank_transfer"
                    for amount, flow, category, label in (
                        (cogs, "cogs", cogs_category, cogs_label),
                        (opex, "opex", "van_hanh", "Lương, mặt bằng và vận hành"),
                    ):
                        db.add(LedgerEntry(**common, direction="out", amount=amount, channel=payment,
                                           counterparty=f"{label} (mô phỏng)", flow_type=flow,
                                           category=category, tax_doc_status="ready",
                                           note="DEMO-YTD | Chi phí tổng hợp ngày, dữ liệu mô phỏng"))
            day += timedelta(days=1)


def _upsert_merchant(db: Session, m_data: dict, reset_existing: bool = False) -> Merchant:
    existing = db.query(Merchant).filter(Merchant.id == m_data["id"]).first()
    if existing is not None:
        if reset_existing:
            for k, v in m_data.items():
                if k != "id":
                    setattr(existing, k, v)
            db.flush()
        return existing
    m = Merchant(**m_data)
    db.add(m)
    db.flush()
    return m


def _ensure_user(
    db: Session,
    email: str,
    full_name: str,
    password: str,
    role: str,
    merchant_id: str | None,
    reset_balance: bool = False,
) -> None:
    existing = db.query(User).filter(User.email == email).first()
    if existing is not None:
        if reset_balance and role == "consumer":
            existing.personal_balance = 15_000_000.0
        return
    db.add(
        User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
            role=role,
            merchant_id=merchant_id,
        )
    )


def ensure_dev_seed(db: Session, reset_targets: Sequence[str] | None = None) -> None:
    today = get_settings().today
    today_iso = today.isoformat()
    reset_set = set(reset_targets or ())

    merchant_defs = [
        {
            "id": "cafe_moc",
            "name": "Mộc Specialty Café",
            "owner_name": "Nguyễn Thu Thảo",
            "industry": "an_uong",
            "city": "Quận 3, TP.HCM",
            "wallet_balance": 68_500_000.0,
            "ttt_balance": 42_000_000.0,
            "ttt_apy": 0.045,
            "base_credit_limit": 120_000_000.0,
            "transparency_score": 89.0,
            "refund_lock": False,
            "momo_qr_ratio": 0.78,
            "avg_daily_revenue": 3_100_000.0,
            "monthly_fixed_cost": 26_000_000.0,
            "escrow_deposit_balance": 0.0,
            "cod_pending_balance": 0.0,
        },
        {
            "id": "taphoa_giahung",
            "name": "Tạp Hóa & Đại Lý Gia Hưng",
            "owner_name": "Lê Thị Kim Chi",
            "industry": "ban_le",
            "city": "Thủ Đức, TP.HCM",
            "wallet_balance": 46_000_000.0,
            "ttt_balance": 15_000_000.0,
            "ttt_apy": 0.045,
            "base_credit_limit": 85_000_000.0,
            "transparency_score": 76.0,
            "refund_lock": False,
            "momo_qr_ratio": 0.58,
            "avg_daily_revenue": 2_400_000.0,
            "monthly_fixed_cost": 16_000_000.0,
            "escrow_deposit_balance": 0.0,
            "cod_pending_balance": 0.0,
        },
        {
            "id": "spa_anyen",
            "name": "An Yên Hair & Spa",
            "owner_name": "Phạm Ngọc Hân",
            "industry": "dich_vu",
            "city": "Hải Châu, Đà Nẵng",
            "wallet_balance": 54_000_000.0,
            "ttt_balance": 24_000_000.0,
            "ttt_apy": 0.045,
            "base_credit_limit": 95_000_000.0,
            "transparency_score": 84.0,
            "refund_lock": False,
            "momo_qr_ratio": 0.81,
            "avg_daily_revenue": 2_900_000.0,
            "monthly_fixed_cost": 24_000_000.0,
            "escrow_deposit_balance": 16_500_000.0,
            "cod_pending_balance": 0.0,
        },
        {
            "id": "shop_linhcod",
            "name": "Linh Boutique Online COD",
            "owner_name": "Đỗ Khánh Linh",
            "industry": "online_cod",
            "city": "Đống Đa, Hà Nội",
            "wallet_balance": 29_500_000.0,
            "ttt_balance": 18_000_000.0,
            "ttt_apy": 0.045,
            "base_credit_limit": 90_000_000.0,
            "transparency_score": 82.0,
            "refund_lock": False,
            "momo_qr_ratio": 0.62,
            "avg_daily_revenue": 1_200_000.0,
            "monthly_fixed_cost": 14_000_000.0,
            "escrow_deposit_balance": 0.0,
            "cod_pending_balance": 19_210_000.0,
        },
    ]
    for m_def in merchant_defs:
        _upsert_merchant(db, m_def, reset_existing=(m_def["id"] in reset_set))
    db.flush()

    reset_consumer = (reset_targets is not None and len(reset_set) == len(DEMO_MERCHANT_IDS))
    _ensure_user(db, "owner@moc.vn", "Nguyễn Thu Thảo (F&B)", "Moni@2026", "owner", "cafe_moc")
    _ensure_user(db, "staff@moc.vn", "Trần Minh Anh (Thu ngân Mộc)", "Moni@2026", "staff", "cafe_moc")
    _ensure_user(db, "taphoa@giahung.vn", "Lê Thị Kim Chi (Tạp hóa)", "Moni@2026", "owner", "taphoa_giahung")
    _ensure_user(db, "spa@anyen.vn", "Phạm Ngọc Hân (Dịch vụ)", "Moni@2026", "owner", "spa_anyen")
    _ensure_user(db, "staff@anyen.vn", "Lê Thảo My (Lễ tân An Yên)", "Moni@2026", "staff", "spa_anyen")
    _ensure_user(db, "online@linhcod.vn", "Đỗ Khánh Linh (Online COD)", "Moni@2026", "owner", "shop_linhcod")
    _ensure_user(db, "user@momo.vn", "Cô Hạnh (Khách hàng MoMo)", "Moni@2026", "consumer", None, reset_balance=reset_consumer)
    _ensure_user(db, "admin@momo.vn", "Quản trị viên Hệ sinh thái MoMo", "Admin@2026", "admin", None)
    db.flush()

    if db.query(SupplierInvoice).filter(SupplierInvoice.merchant_id == "cafe_moc").count() == 0:
        db.add_all([
            SupplierInvoice(
                merchant_id="cafe_moc",
                supplier_name="Cà Phê Đà Lạt Roastery",
                invoice_code="NL-2611",
                amount=12_500_000.0,
                due_date=(today + timedelta(days=3)).isoformat(),
                account_number="190344556677",
                account_holder="CONG TY CA PHE DA LAT",
                bank_name="Techcombank",
                expense_group="nguyen_lieu",
                note="Hạt Arabica & sữa tươi pha chế",
            ),
            SupplierInvoice(
                merchant_id="cafe_moc",
                supplier_name="Bao Bì Xanh Sài Gòn",
                invoice_code="BB-2612",
                amount=3_800_000.0,
                due_date=(today + timedelta(days=5)).isoformat(),
                account_number="0909334455",
                account_holder="BAO BI XANH",
                bank_name="MoMo",
                expense_group="bao_bi",
                note="Ly giấy, nắp cầu & túi mang đi",
            ),
            SupplierInvoice(
                merchant_id="cafe_moc",
                supplier_name="Quỹ Lương Ca Part-time T11",
                invoice_code="LUONG-11",
                amount=9_200_000.0,
                due_date=(today + timedelta(days=6)).isoformat(),
                account_number="0912001122",
                account_holder="NHAN SU MOC CAFE",
                bank_name="MoMo Payroll",
                expense_group="luong",
                note="Chi lương 4 nhân viên pha chế theo ca",
            ),
            SupplierInvoice(
                merchant_id="cafe_moc",
                supplier_name="Tiền Thuê Mặt Bằng Q.3",
                invoice_code="MB-11",
                amount=15_000_000.0,
                due_date=(today + timedelta(days=11)).isoformat(),
                account_number="007100223344",
                account_holder="TRAN HUU TAI",
                bank_name="Vietcombank",
                expense_group="mat_bang",
                billing_period="2026-11",
                note="Tiền thuê mặt bằng & điện nước T11",
            ),
            SupplierInvoice(
                merchant_id="cafe_moc",
                supplier_name="Cà Phê Đà Lạt Roastery",
                invoice_code="NL-2610",
                amount=11_500_000.0,
                paid_amount=11_500_000.0,
                due_date=(today - timedelta(days=3)).isoformat(),
                account_number="190344556677",
                account_holder="CONG TY CA PHE DA LAT",
                bank_name="Techcombank",
                expense_group="nguyen_lieu",
                billing_period="2026-11",
                tax_doc_status="tax_eligible",
                status="paid",
                paid_date=(today - timedelta(days=3)).isoformat(),
                payment_method="bank_transfer",
                note="Đơn cà phê hạt đã thanh toán đầu tuần",
            ),
            SupplierInvoice(
                merchant_id="cafe_moc",
                supplier_name="Tiền Thuê Mặt Bằng Q.3",
                invoice_code="MB-10",
                amount=15_000_000.0,
                paid_amount=15_000_000.0,
                due_date=(today - timedelta(days=19)).isoformat(),
                account_number="007100223344",
                account_holder="TRAN HUU TAI",
                bank_name="Vietcombank",
                expense_group="mat_bang",
                billing_period="2026-10",
                tax_doc_status="tax_eligible",
                status="paid",
                paid_date=(today - timedelta(days=19)).isoformat(),
                payment_method="bank_transfer",
                note="Tiền thuê mặt bằng tháng 10/2026 (Đã trả)",
            ),
        ])

    if db.query(SupplierInvoice).filter(SupplierInvoice.merchant_id == "taphoa_giahung").count() == 0:
        db.add_all([
            SupplierInvoice(
                merchant_id="taphoa_giahung",
                supplier_name="Đại Lý Bia & Nước Ngọt Miền Nam",
                invoice_code="MS-901",
                amount=16_500_000.0,
                due_date=(today + timedelta(days=4)).isoformat(),
                account_number="102233445566",
                account_holder="CONG TY NUOC GIAI KHAT MN",
                bank_name="ACB",
                expense_group="moi_si",
                note="Nhập hàng gối đầu tuần 4",
            ),
            SupplierInvoice(
                merchant_id="taphoa_giahung",
                supplier_name="Tổng Kho Gas & Vỏ Két Thủ Đức",
                invoice_code="VK-112",
                amount=4_200_000.0,
                due_date=(today + timedelta(days=6)).isoformat(),
                account_number="0918445566",
                account_holder="KHO GAS THU DUC",
                bank_name="MoMo",
                expense_group="coc_vo_ket",
                note="Tạm ứng cọc vỏ bình gas & két nhựa (thu hồi được)",
            ),
        ])

    if db.query(SupplierInvoice).filter(SupplierInvoice.merchant_id == "spa_anyen").count() == 0:
        db.add_all([
            SupplierInvoice(
                merchant_id="spa_anyen",
                supplier_name="Chi Lương & Hoa Hồng 5 Thợ T11",
                invoice_code="THO-11",
                amount=18_000_000.0,
                due_date=(today + timedelta(days=5)).isoformat(),
                account_number="0905112233",
                account_holder="DOI NGU STYLIST AN YEN",
                bank_name="MoMo",
                expense_group="luong_tho",
                note="Lương cứng + 15% hoa hồng dịch vụ",
            ),
            SupplierInvoice(
                merchant_id="spa_anyen",
                supplier_name="Mỹ Phẩm Dưỡng Tóc Chính Hãng",
                invoice_code="VT-302",
                amount=5_400_000.0,
                due_date=(today + timedelta(days=9)).isoformat(),
                account_number="190377889900",
                account_holder="CTY MY PHAM VIET",
                bank_name="Techcombank",
                expense_group="vat_tu",
                note="Tinh dầu & thuốc nhuộm hữu cơ",
            ),
        ])

    if db.query(SupplierInvoice).filter(SupplierInvoice.merchant_id == "shop_linhcod").count() == 0:
        db.add_all([
            SupplierInvoice(
                merchant_id="shop_linhcod",
                supplier_name="Xưởng May Gia Công Bắc Ninh",
                invoice_code="XM-401",
                amount=14_500_000.0,
                due_date=(today + timedelta(days=4)).isoformat(),
                account_number="190399001122",
                account_holder="XUONG MAY BAC NINH",
                bank_name="Techcombank",
                expense_group="nhap_hang",
                note="Lô áo len & váy thu đông đợt 2",
            ),
            SupplierInvoice(
                merchant_id="shop_linhcod",
                supplier_name="Nạp Ngân sách Ads TikTok & Meta",
                invoice_code="ADS-11",
                amount=4_800_000.0,
                due_date=(today + timedelta(days=2)).isoformat(),
                account_number="0912889900",
                account_holder="QUANG CAO DIGITAL",
                bank_name="MoMo",
                expense_group="phi_ship_quang_cao",
                note="Chạy livestream cuối tuần",
            ),
        ])

    if db.query(CustomerDebt).filter(CustomerDebt.merchant_id == "taphoa_giahung").count() == 0:
        db.add_all([
            CustomerDebt(
                merchant_id="taphoa_giahung",
                customer_name="Cô Hạnh (Khách hàng MoMo)",
                customer_phone="0913445566",
                amount=2_150_000.0,
                due_date=(today + timedelta(days=2)).isoformat(),
                note="Dầu ăn, nước mắm & gia vị giao bếp",
                status="unpaid",
                payment_link_code="MOMO-GH-01",
            ),
            CustomerDebt(
                merchant_id="taphoa_giahung",
                customer_name="Chú Bảy Hẻm 42",
                customer_phone="0909112233",
                amount=850_000.0,
                due_date=(today + timedelta(days=3)).isoformat(),
                note="Ghi sổ gạo ST25 + 2 thùng nước ngọt",
                status="unpaid",
                payment_link_code="MOMO-GH-02",
            ),
            CustomerDebt(
                merchant_id="taphoa_giahung",
                customer_name="Anh Tùng Công Trình",
                customer_phone="0988776655",
                amount=1_450_000.0,
                due_date=(today + timedelta(days=5)).isoformat(),
                note="Nước suối & cà phê lon cho đội thợ",
                status="unpaid",
                payment_link_code="MOMO-GH-03",
            ),
        ])

    if db.query(CustomerDeposit).filter(CustomerDeposit.merchant_id == "spa_anyen").count() == 0:
        db.add_all([
            CustomerDeposit(
                merchant_id="spa_anyen",
                customer_name="Chị Mai (Q.Hải Châu)",
                service_name="Gói trị liệu da chuyên sâu (10 buổi)",
                amount=8_500_000.0,
                appt_date=(today + timedelta(days=4)).isoformat(),
                status="holding",
            ),
            CustomerDeposit(
                merchant_id="spa_anyen",
                customer_name="Chị Phương Anh",
                service_name="Đặt cọc Uốn + Nhuộm phủ bóng VIP",
                amount=3_000_000.0,
                appt_date=(today + timedelta(days=2)).isoformat(),
                status="holding",
            ),
            CustomerDeposit(
                merchant_id="spa_anyen",
                customer_name="Chị Trang Nguyễn",
                service_name="Gói gội dưỡng sinh & massage trả trước",
                amount=5_000_000.0,
                appt_date=(today + timedelta(days=6)).isoformat(),
                status="holding",
            ),
        ])

    if db.query(CodBatch).filter(CodBatch.merchant_id == "shop_linhcod").count() == 0:
        db.add_all([
            CodBatch(
                merchant_id="shop_linhcod",
                platform_name="TikTok Shop",
                order_count=28,
                gross_amount=11_200_000.0,
                fee_amount=1_340_000.0,
                net_amount=9_860_000.0,
                expected_date=(today + timedelta(days=2)).isoformat(),
                status="pending",
            ),
            CodBatch(
                merchant_id="shop_linhcod",
                platform_name="Shopee",
                order_count=19,
                gross_amount=6_800_000.0,
                fee_amount=850_000.0,
                net_amount=5_950_000.0,
                expected_date=(today + timedelta(days=4)).isoformat(),
                status="pending",
            ),
            CodBatch(
                merchant_id="shop_linhcod",
                platform_name="Giao Hàng Tiết Kiệm (COD)",
                order_count=11,
                gross_amount=3_750_000.0,
                fee_amount=350_000.0,
                net_amount=3_400_000.0,
                expected_date=(today + timedelta(days=6)).isoformat(),
                status="pending",
            ),
        ])

    ttt_seeds = {
        "cafe_moc": (today - timedelta(days=7), 20_000_000.0, 14, 34_521.0, "Quét tiền thảnh thơi trước kỳ trả NCC"),
        "taphoa_giahung": (today - timedelta(days=5), 15_000_000.0, 10, 18_493.0, "Giữ lãi Túi Thần Tài đầu tuần"),
        "spa_anyen": (today, 12_000_000.0, 14, 20_712.0, "Tối ưu vốn lưu động tiệm Spa"),
    }
    for mid, (dt, amt, days, yld, note) in ttt_seeds.items():
        if db.query(TttTransfer).filter(TttTransfer.merchant_id == mid).count() == 0:
            db.add(
                TttTransfer(
                    merchant_id=mid,
                    action_date=dt.isoformat(),
                    direction="in_to_ttt",
                    amount=amt,
                    hold_days=days,
                    est_yield=yld,
                    note=note,
                )
            )

    # Per-merchant LedgerEntry baseline seeding
    staff_moc = db.query(User).filter(User.email == "staff@moc.vn").first()
    staff_moc_id = staff_moc.id if staff_moc else None
    staff_spa = db.query(User).filter(User.email == "staff@anyen.vn").first()
    staff_spa_id = staff_spa.id if staff_spa else None

    verified_by_merchant = {
        "cafe_moc": [
            (12, "Cà Phê Đà Lạt Roastery", "190344556677", "CONG TY CA PHE DA LAT", 11_800_000.0, "cogs", "nguyen_lieu"),
            (24, "Cà Phê Đà Lạt Roastery", "190344556677", "CONG TY CA PHE DA LAT", 12_200_000.0, "cogs", "nguyen_lieu"),
            (15, "Bao Bì Xanh Sài Gòn", "0909334455", "BAO BI XANH", 3_600_000.0, "cogs", "bao_bi"),
            (19, "Tiền Thuê Mặt Bằng Q.3", "007100223344", "TRAN HUU TAI", 15_000_000.0, "opex", "mat_bang"),
        ],
        "taphoa_giahung": [
            (10, "Đại Lý Bia & Nước Ngọt Miền Nam", "102233445566", "CONG TY NUOC GIAI KHAT MN", 15_800_000.0, "cogs", "moi_si"),
            (20, "Tổng Kho Gas & Vỏ Két Thủ Đức", "0918445566", "KHO GAS THU DUC", 4_000_000.0, "cogs", "coc_vo_ket"),
        ],
        "spa_anyen": [
            (14, "Mỹ Phẩm Dưỡng Tóc Chính Hãng", "190377889900", "CTY MY PHAM VIET", 5_200_000.0, "cogs", "vat_tu"),
        ],
        "shop_linhcod": [
            (11, "Xưởng May Gia Công Bắc Ninh", "190399001122", "XUONG MAY BAC NINH", 14_000_000.0, "cogs", "nhap_hang"),
        ],
    }
    sales_profiles = {
        "cafe_moc": (2_250_000.0, staff_moc_id, "Khách quán Mộc"),
        "taphoa_giahung": (1_950_000.0, None, "Khách mua lẻ"),
        "spa_anyen": (2_100_000.0, staff_spa_id, "Khách làm tóc"),
        "shop_linhcod": (1_150_000.0, None, "Khách chuyển khoản"),
    }

    for mid in DEMO_MERCHANT_IDS:
        if db.query(LedgerEntry).filter(LedgerEntry.merchant_id == mid).count() > 0:
            continue

        for d_ago, cname, acct, holder, amt, ftype, cat in verified_by_merchant[mid]:
            db.add(
                LedgerEntry(
                    merchant_id=mid,
                    entry_date=(today - timedelta(days=d_ago)).isoformat(),
                    entry_time="10:15",
                    direction="out",
                    amount=amt,
                    channel="bank_transfer",
                    counterparty=cname,
                    account_number=acct,
                    account_holder=holder,
                    note=f"Thanh toán định kỳ cho {cname}",
                    flow_type=ftype,
                    category=cat,
                    is_verified_vendor=True,
                )
            )

        base_amt, uid, label = sales_profiles[mid]
        for d_ago in range(1, 15):
            is_qr = (d_ago % 3 != 0)
            amt = float(round(base_amt * (1.06 if d_ago % 2 == 0 else 0.94), -3))
            db.add(
                LedgerEntry(
                    merchant_id=mid,
                    entry_date=(today - timedelta(days=d_ago)).isoformat(),
                    entry_time="15:30" if is_qr else "19:45",
                    direction="in",
                    amount=amt,
                    channel="momo_qr" if is_qr else "cash",
                    counterparty=label,
                    account_number=f"MOMO-090{d_ago:02d}8899" if is_qr else "",
                    account_holder="KHACH QUEN" if is_qr else "",
                    note="Doanh thu bán hàng tổng hợp ngày",
                    flow_type="sales_rev",
                    category="pos_sale",
                    shift_name="Ca chiều" if is_qr else "Ca tối",
                    created_by_user_id=uid,
                )
            )

        if mid == "cafe_moc":
            order_moc_1 = LedgerEntry(
                merchant_id="cafe_moc",
                entry_date=today_iso,
                entry_time="10:25",
                direction="in",
                amount=185_000.0,
                channel="momo_qr",
                counterparty="Anh Khoa (Bàn 04)",
                account_number="MOMO-0901234567",
                account_holder="TRAN DANG KHOA",
                note="2 Cold Brew + 1 Croissant",
                flow_type="sales_rev",
                category="pos_sale",
                shift_name="Ca ngày",
                device_id="POS_CHINH_01",
                created_by_user_id=staff_moc_id,
            )
            order_moc_2 = LedgerEntry(
                merchant_id="cafe_moc",
                entry_date=today_iso,
                entry_time="20:40",
                direction="in",
                amount=240_000.0,
                channel="momo_qr",
                counterparty="Chị Linh (Bàn 02)",
                account_number="MOMO-0908887766",
                account_holder="NGUYEN THUY LINH",
                note="4 Matcha Latte mang về",
                flow_type="sales_rev",
                category="pos_sale",
                shift_name="Ca tối",
                device_id="POS_CHINH_01",
                created_by_user_id=staff_moc_id,
            )
            order_moc_3 = LedgerEntry(
                merchant_id="cafe_moc",
                entry_date=today_iso,
                entry_time="21:05",
                direction="in",
                amount=120_000.0,
                channel="cash",
                counterparty="Khách vãng lai",
                note="2 Cà phê muối tiền mặt",
                flow_type="sales_rev",
                category="pos_sale",
                shift_name="Ca tối",
                device_id="POS_CHINH_01",
                created_by_user_id=staff_moc_id,
            )
            order_moc_4 = LedgerEntry(
                merchant_id="cafe_moc",
                entry_date=today_iso,
                entry_time="15:10",
                direction="in",
                amount=1_000_000.0,
                channel="momo_qr",
                counterparty="Công ty Minh Phát",
                account_number="MOMO-0903334455",
                account_holder="CONG TY MINH PHAT",
                note="Đơn combo trà bánh họp văn phòng (10 phần)",
                flow_type="sales_rev",
                category="pos_sale",
                shift_name="Ca chiều",
                device_id="POS_CHINH_01",
                created_by_user_id=staff_moc_id,
            )
            db.add_all([order_moc_1, order_moc_2, order_moc_3, order_moc_4])
            db.flush()
            db.add(
                LedgerEntry(
                    merchant_id="cafe_moc",
                    entry_date=(today - timedelta(days=1)).isoformat(),
                    entry_time="21:15",
                    direction="out",
                    amount=65_000.0,
                    channel="momo_qr",
                    counterparty="Khách quen ca tối",
                    account_number="MOMO-0901112233",
                    account_holder="KHACH QUEN CA TOI",
                    note="Hoàn tiền 1 ly hết topping matcha (đúng nguồn khách)",
                    flow_type="refund",
                    category="pos_refund",
                    shift_name="Ca tối",
                    device_id="POS_CHINH_01",
                    is_refund=True,
                    original_entry_id=order_moc_1.id,
                    refund_reason="Hết topping matcha, hoàn đúng nguồn QR khách",
                    created_by_user_id=staff_moc_id,
                )
            )
        elif mid == "spa_anyen":
            db.add(
                LedgerEntry(
                    merchant_id="spa_anyen",
                    entry_date=today_iso,
                    entry_time="14:15",
                    direction="in",
                    amount=480_000.0,
                    channel="momo_qr",
                    counterparty="Chị Vy",
                    account_number="MOMO-0919223344",
                    account_holder="LE THAO VY",
                    note="Gội đầu thảo dược + hấp dầu",
                    flow_type="sales_rev",
                    category="pos_sale",
                    shift_name="Ca chiều",
                    device_id="POS_CHINH_01",
                    created_by_user_id=staff_spa_id,
                )
            )

    db.flush()
    _seed_year_history(db, today, sales_profiles, tuple(reset_set) if reset_targets is not None else DEMO_MERCHANT_IDS)

    if db.query(RedLabelCandidate).filter(RedLabelCandidate.account_number == "999888777666").first() is None:
        db.add(
            RedLabelCandidate(
                account_number="999888777666",
                account_holder="NGUYEN VAN GIAO DICH AO",
                impersonated_supplier="Cục Thuế / Đại Lý Giả Mạo",
                reported_merchant_id="system_seed",
                risk_score=98.0,
                reason="Tài khoản đã được MoMo Ops xác minh giả mạo thu phí quyết toán & đổi STK NCC.",
                status="approved",
                created_at=f"{today_iso}T08:00:00",
                updated_at=f"{today_iso}T08:00:00",
            )
        )

    db.commit()


def reset_demo_data(db: Session, merchant_id: Optional[str] = None) -> Dict[str, object]:
    """Reset demo shops (and Cô Hạnh when full reset) cleanly without touching user-registered shops."""
    if merchant_id:
        if merchant_id not in DEMO_MERCHANT_IDS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Chỉ cho phép đặt lại 4 hộ kinh doanh mẫu; quán người dùng tự đăng ký luôn được bảo toàn.",
            )
        targets: List[str] = [merchant_id]
    else:
        targets = list(DEMO_MERCHANT_IDS)

    for model in (
        TaxDocument,  # chứng từ đính kèm bút sổ: xóa trước LedgerEntry
        MoniActionDraft,
        MoniMessage,
        MoniConversation,
        RiskEvent,
        LedgerEntry,
        SupplierInvoice,
        CustomerDebt,
        CustomerDeposit,
        CodBatch,
        TttTransfer,
        TaxFiling,  # nháp 01/CNKD giám khảo lưu
        TaxOpeningRevenue,  # doanh thu tự khai các tháng trước
        RecurringExpense,  # chi cố định hằng tháng (nếu không xóa sẽ sinh lại hóa đơn CD-…)
    ):
        db.query(model).filter(model.merchant_id.in_(targets)).delete(synchronize_session=False)

    # Clear idempotency keys belonging to target demo shops
    all_idems = db.query(IdempotencyRecord).all()
    for rec in all_idems:
        if any(mid in rec.scope for mid in targets):
            db.delete(rec)

    red_reporters = list(targets)
    if merchant_id is None:
        red_reporters.append("system_seed")
    db.query(RedLabelCandidate).filter(RedLabelCandidate.reported_merchant_id.in_(red_reporters)).delete(
        synchronize_session=False
    )

    db.flush()
    ensure_dev_seed(db, reset_targets=targets)
    msg = (
        f"Đã khôi phục toàn bộ dữ liệu mẫu ban đầu ({len(targets)} quán + Cô Hạnh)!"
        if merchant_id is None
        else f"Đã đặt lại số dư & hóa đơn mẫu cho quán '{merchant_id}'."
    )
    return {"ok": True, "reset_merchants": targets, "message": msg}
