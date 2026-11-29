"""Pydantic v2 schemas for MoMo Consumer (End-User) interactions."""
from __future__ import annotations

from pydantic import BaseModel, Field


class QrPayRequest(BaseModel):
    merchant_id: str = Field(..., min_length=2, max_length=64)
    amount: float = Field(..., gt=0)
    note: str = Field(default="Thanh toán VietQR MoMo", max_length=240)


class ServiceDepositRequest(BaseModel):
    merchant_id: str = Field(..., min_length=2, max_length=64)
    amount: float = Field(..., gt=0)
    service_note: str = Field(default="Đặt cọc gói dịch vụ", max_length=240)
