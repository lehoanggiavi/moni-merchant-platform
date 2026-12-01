"""Pydantic v2 schemas for Industry-Adaptive CFO Core."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class SweepRequest(BaseModel):
    direction: str = Field(..., pattern="^(in_to_ttt|out_to_wallet)$")
    amount: float = Field(..., gt=0)
    hold_days: int = Field(default=14, ge=1, le=365)
    note: str = Field(default="", max_length=250)


class PayableCreateRequest(BaseModel):
    supplier_name: str = Field(..., min_length=2, max_length=180)
    amount: float = Field(..., gt=0)
    expense_group: str = Field(default="moi_si", max_length=48)
    due_date: Optional[str] = None
    invoice_code: Optional[str] = None
    billing_period: str = Field(default="", max_length=16)
    account_number: str = Field(default="", max_length=64)
    account_holder: str = Field(default="", max_length=160)
    bank_name: str = Field(default="MoMo / VietQR", max_length=80)
    note: str = Field(default="", max_length=300)


class PayInvoiceRequest(BaseModel):
    pay_amount: Optional[float] = Field(default=None, gt=0)
    payment_channel: str = Field(default="bank_transfer", pattern="^(bank_transfer|momo_wallet|cash)$")


class CustomerDebtCreateRequest(BaseModel):
    customer_name: str = Field(..., min_length=2, max_length=140)
    customer_phone: str = Field(default="", max_length=32)
    amount: float = Field(..., gt=0)
    due_date: Optional[str] = None
    note: str = Field(default="", max_length=250)


class CustomerDebtCollectRequest(BaseModel):
    payment_method: str = Field(default="momo_qr", pattern="^(momo_qr|cash)$")


class DepositCreateRequest(BaseModel):
    customer_name: str = Field(..., min_length=2, max_length=140)
    service_name: str = Field(..., min_length=2, max_length=180)
    amount: float = Field(..., gt=0)
    appt_date: Optional[str] = None


class CodBatchCreateRequest(BaseModel):
    platform_name: str = Field(..., min_length=2, max_length=80)
    order_count: int = Field(default=5, ge=1, le=10000)
    gross_amount: float = Field(..., gt=0)
    fee_amount: float = Field(default=0.0, ge=0)
    expected_date: Optional[str] = None


class ReserveAdjustRequest(BaseModel):
    action: str = Field(..., pattern="^(deposit_in|deposit_release|cod_add|cod_settle)$")
    amount: float = Field(..., gt=0)
    note: str = Field(default="", max_length=250)


class CashflowRagRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=800)
    top_k: int = Field(default=6, ge=2, le=12)
    include_plan_simulation: bool = True
