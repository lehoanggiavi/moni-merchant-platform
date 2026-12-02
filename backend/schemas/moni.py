"""Pydantic schemas for Moni AI general merchant-owner assistant."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class MoniContextRef(BaseModel):
    current_tab: Optional[str] = Field(default=None, max_length=32)
    invoice_id: Optional[int] = None
    risk_event_id: Optional[int] = None
    debt_id: Optional[int] = None
    action_type: Optional[str] = Field(default=None, max_length=64)


class MoniChatRequest(BaseModel):
    conversation_id: Optional[str] = Field(default=None, max_length=64)
    message: str = Field(..., min_length=1, max_length=4000)
    context: Optional[MoniContextRef] = None


class MoniSourceRef(BaseModel):
    source_id: str
    title: str
    module: str
    target_tab: str = "overview"
    highlight_id: Optional[str] = None
    snippet: str = ""
    facts: Dict[str, Any] = Field(default_factory=dict)


class MoniActionDraftOut(BaseModel):
    action_id: str
    conversation_id: str
    action_type: str
    title: str
    summary: str
    status: str  # pending_confirm | executed | cancelled | expired | failed
    payload: Dict[str, Any] = Field(default_factory=dict)
    snapshot_hash: str
    expires_at: Optional[str] = None
    executed_at: Optional[str] = None
    result: Optional[Dict[str, Any]] = None


class MoniMessageOut(BaseModel):
    id: int
    role: str
    content: str
    tool_trace: List[Dict[str, Any]] = Field(default_factory=list)
    sources: List[MoniSourceRef] = Field(default_factory=list)
    suggested_prompts: List[str] = Field(default_factory=list)
    mode: str = "deterministic_fallback"
    model: str = ""
    latency_ms: int = 0
    created_at: str


class MoniConversationSummary(BaseModel):
    conversation_id: str
    title: str
    focus_summary: str = ""
    message_count: int = 0
    updated_at: str
    created_at: str


class MoniChatResponse(BaseModel):
    conversation_id: str
    title: str
    mode: str  # gemini_tools | deterministic_fallback
    model: str
    model_status: str
    answer: str
    tool_trace: List[Dict[str, Any]] = Field(default_factory=list)
    sources: List[MoniSourceRef] = Field(default_factory=list)
    action_drafts: List[MoniActionDraftOut] = Field(default_factory=list)
    suggested_prompts: List[str] = Field(default_factory=list)
    focus: Dict[str, Any] = Field(default_factory=dict)
    latency_ms: int = 0


class MoniConversationDetailResponse(BaseModel):
    conversation: MoniConversationSummary
    focus: Dict[str, Any] = Field(default_factory=dict)
    messages: List[MoniMessageOut] = Field(default_factory=list)
    action_drafts: List[MoniActionDraftOut] = Field(default_factory=list)


class MoniActionDecisionRequest(BaseModel):
    decision: Literal["confirm", "cancel"]
    note: str = Field(default="", max_length=280)
