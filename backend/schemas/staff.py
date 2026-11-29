"""Pydantic v2 schemas for Staff POS (isolated shift view, sales, and audited refunds)."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class StaffSaleCreateRequest(BaseModel):
    amount: float = Field(..., gt=0)
    channel: str = Field(default="momo_qr", pattern="^(momo_qr|cash)$")
    counterparty: str = Field(default="Khách tại quầy", max_length=140)
    account_number: str = Field(default="", max_length=64)
    note: str = Field(default="Thu đơn quầy POS", max_length=250)
    shift_name: str = Field(default="Ca tối", max_length=48)
    device_id: str = Field(default="POS_CHINH_01", max_length=64)


class StaffRefundCreateRequest(BaseModel):
    original_entry_id: Optional[int] = None
    amount: float = Field(..., gt=0)
    refund_channel: str = Field(default="momo_qr", pattern="^(momo_qr|cash|bank_transfer)$")
    dest_account_number: str = Field(default="", max_length=64)
    dest_account_holder: str = Field(default="", max_length=160)
    refund_reason: str = Field(default="", max_length=200)
    shift_name: str = Field(default="Ca tối", max_length=48)
    device_id: str = Field(default="POS_CHINH_01", max_length=64)
    entry_time: Optional[str] = Field(default=None, max_length=8)
