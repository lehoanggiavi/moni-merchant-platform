"""Dữ liệu mô phỏng cho demo Sổ Nợ Hai Phía (idempotent, chạy riêng với seed cũ)."""
from __future__ import annotations

import json
from typing import Any, Dict

from sqlalchemy.orm import Session

from backend.core.security import hash_password
from backend.models.entities import Merchant, User
from backend.models.sono import SnConsent, SnCustomer, SnMerchantProfile

from . import clock, ledger

DEMO_MERCHANT_ID = "taphoa_coba"
DEMO_PASSWORD = "Moni@2026"

PRICE_BOOK = [
    {"name": "mì gói", "aliases": ["gói mì", "mì tôm", "mì"], "price": 6_000},
    {"name": "dầu ăn", "aliases": ["chai dầu", "dầu"], "price": 73_000},
    {"name": "bia", "aliases": ["lon bia"], "price": 18_000},
    {"name": "gạo", "aliases": ["ký gạo"], "price": 22_000},
    {"name": "trứng gà", "aliases": ["quả trứng", "trứng"], "price": 3_500},
    {"name": "sữa hộp", "aliases": ["hộp sữa", "sữa"], "price": 8_000},
    {"name": "bột giặt", "aliases": ["bịch bột giặt"], "price": 45_000},
    {"name": "nước ngọt", "aliases": ["lon nước ngọt"], "price": 12_000},
    {"name": "đường", "aliases": ["ký đường"], "price": 25_000},
    {"name": "nước mắm", "aliases": ["chai nước mắm", "mắm"], "price": 42_000},
]

CONSENT_WORDING = {
    "link_ledger": {
        "version": "link-v1",
        "text": ("Tôi đồng ý liên kết ví với sổ nợ của quán này. Quán chỉ thấy các dòng nợ giữa tôi và quán; "
                 "tôi có thể hủy liên kết bất cứ lúc nào."),
    },
    "reminders": {
        "version": "remind-v1",
        "text": ("Tôi đồng ý nhận nhắc nợ trong ứng dụng từ quán này (tối đa 1 lần mỗi 3 ngày, không qua người thứ ba). "
                 "Tôi có thể tắt bất cứ lúc nào."),
    },
}


def _user(db: Session, email: str, name: str, role: str, merchant_id=None, password: str = DEMO_PASSWORD) -> User:
    u = db.query(User).filter(User.email == email).first()
    if u is None:
        u = User(email=email, full_name=name, password_hash=hash_password(password), role=role,
                 merchant_id=merchant_id)
        db.add(u)
        db.flush()
    return u


def grant_consent(db: Session, customer_id: int, relationship_id: int, scope: str) -> SnConsent:
    w = CONSENT_WORDING[scope]
    c = SnConsent(customer_id=customer_id, relationship_id=relationship_id, scope=scope,
                  wording_version=w["version"], wording_text=w["text"], granted_at=clock.now_iso())
    db.add(c)
    db.flush()
    return c


def ensure_sono_seed(db: Session) -> None:
    """Quán dùng chung cho nhóm (tài khoản cố định). Giám khảo dùng phiên demo riêng (seed_shop)."""
    if db.query(SnMerchantProfile).filter(SnMerchantProfile.merchant_id == DEMO_MERCHANT_ID).first():
        return
    seed_shop(db, DEMO_MERCHANT_ID, suffix="", emails={
        "owner": "coba@sono.vn", "staff": "nv.coba@sono.vn",
        "hoa": "hoa@sono.vn", "tuan": "tuan@sono.vn", "lan": "lan@sono.vn"})
    db.commit()


def seed_shop(db: Session, merchant_id: str, suffix: str, emails: Dict[str, str], password: str = DEMO_PASSWORD,
              shop_name: str = "Tạp hóa Cô Ba") -> Dict[str, Any]:
    """Dựng một quán demo đầy đủ, mọi ngày tháng tính theo thời điểm gọi. Không commit.

    `suffix` làm wallet_id/STK duy nhất giữa các phiên. Trả về map vai -> user_id.
    """
    if db.query(Merchant).filter(Merchant.id == merchant_id).first() is None:
        db.add(Merchant(id=merchant_id, name=shop_name, owner_name="Lê Thị Ba", industry="ban_le",
                        city="Quận 8, TP.HCM"))
        db.flush()
    db.add(SnMerchantProfile(merchant_id=merchant_id, wallet_id=f"MW-COBA-{suffix or '0001'}", shop_name=shop_name,
                             verified=True, price_book=json.dumps(PRICE_BOOK, ensure_ascii=False)))
    owner = _user(db, emails["owner"], "Lê Thị Ba (Chủ tạp hóa)", "owner", merchant_id, password)
    staff = _user(db, emails["staff"], "Ngô Văn Bình (Nhân viên quầy)", "staff", merchant_id, password)
    hoa_u = _user(db, emails["hoa"], "Nguyễn Thị Hoa", "consumer", None, password)
    tuan_u = _user(db, emails["tuan"], "Trần Văn Tuấn", "consumer", None, password)
    lan_u = _user(db, emails["lan"], "Phạm Thị Lan", "consumer", None, password)
    tag = suffix or "100"
    hoa = SnCustomer(user_id=hoa_u.id, wallet_id=f"CW-HOA-{tag}1", display_name="Nguyễn Thị Hoa")
    tuan = SnCustomer(user_id=tuan_u.id, wallet_id=f"CW-TUAN-{tag}2", display_name="Trần Văn Tuấn")
    lan = SnCustomer(user_id=lan_u.id, wallet_id=f"CW-LAN-{tag}3", display_name="Phạm Thị Lan")
    db.add_all([hoa, tuan, lan])
    db.flush()

    actor = f"merchant:{merchant_id}"
    rel_hoa = ledger.create_relationship(db, merchant_id, "chị Hoa đầu hẻm", actor)
    consent = grant_consent(db, hoa.id, rel_hoa.id, "link_ledger")
    rel_hoa.customer_id, rel_hoa.status, rel_hoa.confirmed_at = hoa.id, "linked", clock.now_iso()
    ledger.append_event(db, rel_hoa, "relationship.linked", {"customer_id": hoa.id, "consent_id": consent.id},
                        f"customer:{hoa.id}")
    d1 = ledger.create_debt(db, rel_hoa, 85_000, [{"name": "mì gói", "qty": 2}, {"name": "dầu ăn", "qty": 1}],
                            "", None, actor)
    ledger.append_event(db, rel_hoa, "debt.confirmed", {}, f"customer:{hoa.id}", d1)
    rel_tuan = ledger.create_relationship(db, merchant_id, "anh Tuấn xe ôm", actor)
    ledger.create_debt(db, rel_tuan, 54_000, [{"name": "bia", "qty": 3}], "", None, actor)
    ledger.create_relationship(db, merchant_id, "cô Lan bán rau", actor)
    return {"owner": owner.id, "staff": staff.id, "hoa": hoa_u.id, "tuan": tuan_u.id, "lan": lan_u.id}
