"""Bootstrap minimal development seed (1 starter merchant + 3 RBAC accounts)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from backend.core.security import hash_password
from backend.models.entities import Merchant, User


def ensure_dev_seed(db: Session) -> None:
    if db.query(User).count() > 0:
        return

    starter_merchant = db.query(Merchant).filter(Merchant.id == "cafe_moc").first()
    if starter_merchant is None:
        starter_merchant = Merchant(
            id="cafe_moc",
            name="Mộc Specialty Café",
            owner_name="Nguyễn Thu Thảo",
            industry="an_uong",
            city="Quận 3, TP.HCM",
            wallet_balance=68_500_000.0,
            ttt_balance=42_000_000.0,
            ttt_apy=0.045,
            base_credit_limit=120_000_000.0,
            transparency_score=89.0,
            refund_lock=False,
            momo_qr_ratio=0.78,
            avg_daily_revenue=3_100_000.0,
            monthly_fixed_cost=26_000_000.0,
        )
        db.add(starter_merchant)
        db.flush()

    users = [
        User(
            email="owner@moc.vn",
            full_name="Nguyễn Thu Thảo (Chủ quán)",
            password_hash=hash_password("Moni@2026"),
            role="owner",
            merchant_id="cafe_moc",
        ),
        User(
            email="staff@moc.vn",
            full_name="Trần Minh Anh (Thu ngân POS)",
            password_hash=hash_password("Moni@2026"),
            role="staff",
            merchant_id="cafe_moc",
        ),
        User(
            email="admin@momo.vn",
            full_name="Quản trị viên Hệ sinh thái MoMo",
            password_hash=hash_password("Admin@2026"),
            role="admin",
            merchant_id=None,
        ),
    ]
    db.add_all(users)
    db.commit()
