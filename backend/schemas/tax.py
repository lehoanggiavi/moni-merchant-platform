"""Pydantic v2 schemas for Tax 2026 Compliance & 01/CNKD draft filings."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class TaxFilingCreateRequest(BaseModel):
    period: Optional[str] = Field(default=None, max_length=32)
    form_code: str = Field(default="01/CNKD", max_length=32)
    declared_revenue: Optional[float] = Field(default=None, ge=0)
    note: str = Field(default="", max_length=300)
