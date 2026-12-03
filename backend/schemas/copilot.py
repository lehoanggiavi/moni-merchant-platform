"""Pydantic v2 schemas for Hybrid Qwen Structured CFO Planner & Voice Quick Cash."""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class PlanStepSchema(BaseModel):
    priority: int = Field(default=1, ge=1, le=10)
    action_type: str = Field(
        ...,
        pattern="^(withdraw_ttt|reschedule_invoice|split_invoice|collect_debt|vay_nhanh|cut_optional_expense)$",
    )
    target_id: Optional[int] = None
    amount: Optional[float] = Field(default=None, ge=0)
    defer_days: Optional[int] = Field(default=None, ge=1, le=30)
    deadline: str = Field(default="", max_length=80)
    why: str = Field(default="", max_length=400)


class CopilotAskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=800)
    include_simulation: bool = True


class ApplyPlanRequest(BaseModel):
    option_title: str = Field(default="Phương án Moni AI", max_length=180)
    steps: List[PlanStepSchema] = Field(..., min_length=1, max_length=8)


class QuickCashRequest(BaseModel):
    utterance: str = Field(..., min_length=3, max_length=300)
    channel: Optional[str] = Field(default=None, pattern="^(momo_qr|cash|bank_transfer)$")


class AdviseRequest(BaseModel):
    """Moni cố vấn: duyệt các phương án vừa lập (chỉ góp ý, không áp dụng)."""
    question: str = Field(..., min_length=3, max_length=800)
    options: list = Field(default_factory=list, max_length=3)
    conversation_id: str | None = Field(default=None, max_length=64)
