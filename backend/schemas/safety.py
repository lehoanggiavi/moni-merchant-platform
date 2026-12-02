"""Pydantic v2 schemas for Closed-Loop 10-Scenario Business Risk Guard & Support Scam Check."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class VendorCheckRequest(BaseModel):
    invoice_id: Optional[int] = None
    invoice_code: str = Field(default="", max_length=64)
    billing_period: str = Field(default="", max_length=16)
    supplier_name: str = Field(..., min_length=2, max_length=180)
    account_number: str = Field(..., min_length=4, max_length=64)
    account_holder: str = Field(default="", max_length=160)
    bank_name: str = Field(default="", max_length=80)
    amount: float = Field(..., gt=0)
    payment_channel: str = Field(default="bank_transfer", pattern="^(bank_transfer|momo_wallet|cash)$")
    request_message: str = Field(default="", max_length=1000)


class VendorRiskActionRequest(BaseModel):
    risk_event_id: int
    action: str = Field(
        ...,
        pattern="^(report_red_label|verify_and_pay|reject_duplicate|pay_confirmed_only|confirm_new_obligation|hold_for_verification|release_hold_to_original|resolve_dispute_reject|resolve_dispute_pay)$",
    )
    idempotency_key: str = Field(default="", max_length=128)


class ScamMessageCheckRequest(BaseModel):
    message_text: str = Field(..., min_length=5, max_length=2500)
    sender_info: str = Field(default="", max_length=160)
    channel: str = Field(default="zalo_sms", max_length=48)


class RiskFeedbackRequest(BaseModel):
    feedback: str = Field(..., pattern="^(confirmed_fraud|false_positive|resolved)$")


class RefundLockToggleRequest(BaseModel):
    locked: Optional[bool] = None
