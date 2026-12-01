"""Bảng phụ cho đăng ký theo vai và Sổ Thuế (tách khỏi entities.py của partner)."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base


class StaffInvite(Base):
    """Mã mời nhân viên: chủ quán tạo, gắn một quán, dùng một lần, có hạn."""

    __tablename__ = "staff_invites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    code: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    expires_at: Mapped[str] = mapped_column(String(32), nullable=False)
    used_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    used_at: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)


class TaxOpeningRevenue(Base):
    """Doanh thu chủ quán tự khai cho các tháng TRƯỚC khi dùng Moni (sổ giấy).
    Không ghi vào ledger_entries để không làm đổi dòng tiền và dự báo CFO."""

    __tablename__ = "tax_opening_revenue"
    __table_args__ = (UniqueConstraint("merchant_id", "year", "month", name="uq_tax_opening_month"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False)
