"""Pydantic v2 schemas for Tax 2026 Compliance & 01/CNKD draft filings."""
from __future__ import annotations

from typing import Dict, Optional

from pydantic import BaseModel, Field


class TaxFilingCreateRequest(BaseModel):
    period: Optional[str] = Field(default=None, max_length=32)
    form_code: str = Field(default="01/CNKD", max_length=32)
    declared_revenue: Optional[float] = Field(default=None, ge=0)
    note: str = Field(default="", max_length=300)


class OpeningRevenueRequest(BaseModel):
    """Doanh thu tự khai các tháng trước khi dùng Moni (sổ giấy): {tháng: số tiền}, 0 để xóa."""
    year: int = Field(ge=2020, le=2100)
    months: Dict[int, float]
    note: str = Field(default="", max_length=200)
