"""Bootstrap development seed across all 4 Vietnamese business groups + Consumer + Admin."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.security import hash_password
from backend.models.entities import (
    CodBatch,
    CustomerDebt,
    CustomerDeposit,
    Merchant,
    SupplierInvoice,
    TttTransfer,
    User,
)


def _upsert_merchant(db: Session, m_data: dict) -> Merchant:
    existing = db.query(Merchant).filter(Merchant.id == m_data["id"]).first()
    if existing is not None:
        return existing
    m = Merchant(**m_data)
    db.add(m)
    db.flush()
    return m


def _ensure_user(db: Session, email: str, full_name: str, password: str, role: str, merchant_id: str | None) -> None:
    if db.query(User).filter(User.email == email).first() is not None:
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


def ensure_dev_seed(db: Session) -> None:
    today = get_settings().today
    today_iso = today.isoformat()

    # 1. F&B Shop (an_uong)
    _upsert_merchant(
        db,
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
    )

    # 2. Retail / Grocery Shop (ban_le)
    _upsert_merchant(
        db,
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
    )

    # 3. Service Shop (dich_vu)
    _upsert_merchant(
        db,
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
    )

    # 4. Online / COD Shop (online_cod)
    _upsert_merchant(
        db,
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
    )
    db.flush()

    _ensure_user(db, "owner@moc.vn", "Nguyễn Thu Thảo (F&B)", "Moni@2026", "owner", "cafe_moc")
    _ensure_user(db, "staff@moc.vn", "Trần Minh Anh (Thu ngân Mộc)", "Moni@2026", "staff", "cafe_moc")
    _ensure_user(db, "taphoa@giahung.vn", "Lê Thị Kim Chi (Tạp hóa)", "Moni@2026", "owner", "taphoa_giahung")
    _ensure_user(db, "spa@anyen.vn", "Phạm Ngọc Hân (Dịch vụ)", "Moni@2026", "owner", "spa_anyen")
    _ensure_user(db, "staff@anyen.vn", "Lê Thảo My (Lễ tân An Yên)", "Moni@2026", "staff", "spa_anyen")
    _ensure_user(db, "online@linhcod.vn", "Đỗ Khánh Linh (Online COD)", "Moni@2026", "owner", "shop_linhcod")
    _ensure_user(db, "user@momo.vn", "Cô Hạnh (Khách hàng MoMo)", "Moni@2026", "consumer", None)
    _ensure_user(db, "admin@momo.vn", "Quản trị viên Hệ sinh thái MoMo", "Admin@2026", "admin", None)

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
                note="Tiền thuê mặt bằng & điện nước T11",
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

    if db.query(CustomerDebt).count() == 0:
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

    if db.query(CustomerDeposit).count() == 0:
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

    if db.query(CodBatch).count() == 0:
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

    if db.query(TttTransfer).count() == 0:
        db.add_all([
            TttTransfer(
                merchant_id="cafe_moc",
                action_date=(today - timedelta(days=7)).isoformat(),
                direction="in_to_ttt",
                amount=20_000_000.0,
                hold_days=14,
                est_yield=34_521.0,
                note="Quét tiền thảnh thơi trước kỳ trả NCC",
            ),
            TttTransfer(
                merchant_id="taphoa_giahung",
                action_date=(today - timedelta(days=5)).isoformat(),
                direction="in_to_ttt",
                amount=15_000_000.0,
                hold_days=10,
                est_yield=18_493.0,
                note="Giữ lãi Túi Thần Tài đầu tuần",
            ),
            TttTransfer(
                merchant_id="spa_anyen",
                action_date=today_iso,
                direction="in_to_ttt",
                amount=12_000_000.0,
                hold_days=14,
                est_yield=20_712.0,
                note="Tối ưu vốn lưu động tiệm Spa",
            ),
        ])

    db.commit()
