"""Bảng phụ của Sổ Thuế (tách khỏi entities.py)."""
from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base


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


class TaxDocument(Base):
    """Chứng từ (ảnh hóa đơn / biên nhận / PDF) chủ quán đính vào một khoản chi. File lưu trên đĩa của máy chủ,
    chỉ chủ quán của chính quán đó tải được."""

    __tablename__ = "tax_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    ledger_entry_id: Mapped[int] = mapped_column(ForeignKey("ledger_entries.id"), index=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(160), nullable=False)
    content_type: Mapped[str] = mapped_column(String(40), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    uploaded_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    uploaded_at: Mapped[str] = mapped_column(String(32), nullable=False)
