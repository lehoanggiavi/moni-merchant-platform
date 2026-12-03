"""Khoản chi cố định hằng tháng (lương, điện nước, thuê mặt bằng...)."""
from __future__ import annotations

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base


class RecurringExpense(Base):
    """Chủ quán khai MỘT lần; mỗi tháng hệ thống tự tạo khoản phải trả (supplier_invoices) khi gần đến ngày,
    nên dự báo dòng tiền 14 ngày và nút Thanh toán dùng được ngay mà không sửa logic dự báo."""

    __tablename__ = "recurring_expenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    expense_group: Mapped[str] = mapped_column(String(48), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    day_of_month: Mapped[int] = mapped_column(Integer, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
