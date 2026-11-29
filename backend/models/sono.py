"""Sổ Nợ Hai Phía: bảng dữ liệu (tiền tệ luôn là số nguyên VND).

Không sửa bảng cũ (`merchants`, `users`) vì `create_all` không ALTER; mọi thứ mới
nằm trong các bảng tiền tố `sn_`.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import DDL, ForeignKey, Integer, String, Text, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base


class SnMerchantProfile(Base):
    """Thông tin sổ nợ của một quán (gắn với bảng `merchants` cũ)."""

    __tablename__ = "sn_merchant_profiles"

    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), primary_key=True)
    wallet_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    shop_name: Mapped[str] = mapped_column(String(160), nullable=False)
    verified: Mapped[bool] = mapped_column(default=True, nullable=False)
    # JSON: [{"name": "gói mì", "aliases": ["mì", "mì gói"], "price": 5000}, ...]
    price_book: Mapped[str] = mapped_column(Text, default="[]", nullable=False)


class SnCustomer(Base):
    __tablename__ = "sn_customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, nullable=False)
    wallet_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)


class SnRelationship(Base):
    """Một cuốn sổ giữa một quán và một khách. Chuỗi băm chạy theo từng sổ."""

    __tablename__ = "sn_relationships"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    customer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sn_customers.id"), nullable=True)
    merchant_alias: Mapped[str] = mapped_column(String(160), nullable=False)
    # unlinked | linked | revoked
    status: Mapped[str] = mapped_column(String(16), default="unlinked", nullable=False)
    link_code: Mapped[Optional[str]] = mapped_column(String(8), unique=True, nullable=True)
    link_code_expires_at: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    confirmed_at: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    head_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    head_seq: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class SnDebtEvent(Base):
    """Nhật ký chỉ ghi thêm. UPDATE/DELETE bị chặn bằng trigger ở tầng DB."""

    __tablename__ = "sn_debt_events"
    __table_args__ = (UniqueConstraint("relationship_id", "seq", name="uq_sn_event_seq"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    relationship_id: Mapped[int] = mapped_column(ForeignKey("sn_relationships.id"), index=True, nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    debt_id: Mapped[Optional[int]] = mapped_column(Integer, index=True, nullable=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[str] = mapped_column(Text, nullable=False)  # JSON chuẩn hóa, băm đúng chuỗi này
    actor: Mapped[str] = mapped_column(String(64), nullable=False)  # merchant:<id> | customer:<id> | system
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)  # ISO-8601 UTC
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    hash: Mapped[str] = mapped_column(String(64), nullable=False)


class SnDebt(Base):
    """Bảng chiếu, dựng lại được hoàn toàn từ `sn_debt_events`."""

    __tablename__ = "sn_debts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    relationship_id: Mapped[int] = mapped_column(ForeignKey("sn_relationships.id"), index=True, nullable=False)
    items: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    paid: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    due_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    snoozed_until: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    last_reminded_at: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    dispute_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    dispute_proposed_amount: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
    confirmed_at: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    settled_at: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    fingerprint: Mapped[str] = mapped_column(String(64), default="", nullable=False)


class SnPayment(Base):
    __tablename__ = "sn_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wallet_txn_ref: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    payer_wallet_id: Mapped[Optional[str]] = mapped_column(String(32), index=True, nullable=True)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    purchase_amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    debt_amount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)  # wallet_qr | cash
    # JSON: [{"debt_id": 1, "amount": 50000}]
    allocations: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)


class SnConsent(Base):
    __tablename__ = "sn_consents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("sn_customers.id"), index=True, nullable=False)
    relationship_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sn_relationships.id"), nullable=True)
    scope: Mapped[str] = mapped_column(String(32), nullable=False)  # link_ledger | reminders
    wording_version: Mapped[str] = mapped_column(String(32), nullable=False)
    wording_text: Mapped[str] = mapped_column(Text, nullable=False)
    granted_at: Mapped[str] = mapped_column(String(32), nullable=False)
    revoked_at: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)


class SnClaimCheck(Base):
    """Lần kiểm tra ảnh/tin nhắn "đã chuyển". Chỉ để tra cứu, không đổi trạng thái nợ."""

    __tablename__ = "sn_claim_checks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    claimed_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    claimed_ref: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    verdict: Mapped[str] = mapped_column(String(24), nullable=False)  # money_received | no_money
    matched_payment_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)


# ---- Chặn UPDATE/DELETE trên nhật ký sự kiện ở tầng cơ sở dữ liệu ----
_APPEND_ONLY_MSG = "sn_debt_events la nhat ky chi ghi them"

for _op in ("UPDATE", "DELETE"):
    event.listen(
        SnDebtEvent.__table__,
        "after_create",
        DDL(
            f"CREATE TRIGGER sn_debt_events_no_{_op.lower()} BEFORE {_op} ON sn_debt_events "
            f"BEGIN SELECT RAISE(ABORT, '{_APPEND_ONLY_MSG}'); END;"
        ).execute_if(dialect="sqlite"),
    )

event.listen(
    SnDebtEvent.__table__,
    "after_create",
    DDL(
        "CREATE OR REPLACE FUNCTION sn_debt_events_block() RETURNS trigger AS $$ "
        f"BEGIN RAISE EXCEPTION '{_APPEND_ONLY_MSG}'; END; $$ LANGUAGE plpgsql; "
        "CREATE TRIGGER sn_debt_events_no_mutation BEFORE UPDATE OR DELETE ON sn_debt_events "
        "FOR EACH ROW EXECUTE FUNCTION sn_debt_events_block();"
    ).execute_if(dialect="postgresql"),
)


class SnDemoSession(Base):
    """Phiên demo riêng cho mỗi giám khảo: một quán + nhân viên + 3 khách, seed theo thời điểm tạo."""

    __tablename__ = "sn_demo_sessions"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), unique=True, nullable=False)
    accounts: Mapped[str] = mapped_column(Text, nullable=False)  # JSON: vai -> email
    customer_user_ids: Mapped[str] = mapped_column(Text, nullable=False)  # JSON list
    client_key: Mapped[str] = mapped_column(String(64), default="", nullable=False)  # băm IP, để giới hạn tần suất
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)


class SnUtteranceSample(Base):
    """Câu nói thu ở thực địa cho bộ đo (chỉ câu chữ, không lưu âm thanh)."""

    __tablename__ = "sn_utterance_samples"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batch: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    collector: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    speaker_code: Mapped[str] = mapped_column(String(20), nullable=False)  # mã người nói, không tên thật
    region: Mapped[str] = mapped_column(String(8), nullable=False)  # bac | trung | nam
    noisy: Mapped[bool] = mapped_column(default=False, nullable=False)
    kind: Mapped[str] = mapped_column(String(12), default="debt", nullable=False)  # debt | invoice
    heard_text: Mapped[str] = mapped_column(Text, default="", nullable=False)  # Web Speech nghe được
    true_text: Mapped[str] = mapped_column(Text, nullable=False)  # câu đúng người thu nhập lại
    expected_action: Mapped[str] = mapped_column(String(12), default="", nullable=False)
    expected_debtor: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    expected_amount: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    stt_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    user_agent: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    consent_version: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
