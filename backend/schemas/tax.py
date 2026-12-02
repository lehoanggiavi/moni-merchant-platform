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


class TaxDocumentUpload(BaseModel):
    """Chứng từ gửi dạng base64 (không cần thư viện multipart). Tối đa 3 MB sau giải mã."""
    filename: str = Field(default="chung-tu", max_length=160)
    content_type: str = Field(pattern="^(image/jpeg|image/png|application/pdf)$")
    data_base64: str = Field(min_length=8, max_length=4_300_000)
