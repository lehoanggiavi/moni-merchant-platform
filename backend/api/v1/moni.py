"""Moni AI General Merchant-Owner Assistant API Router."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_roles
from backend.schemas.moni import (
    MoniActionDecisionRequest,
    MoniChatRequest,
    MoniChatResponse,
    MoniConversationDetailResponse,
)
from backend.services.cfo_service import get_owner_merchant
from backend.services.moni_service import (
    chat_with_moni,
    decide_action_draft,
    get_conversation_detail,
    list_conversations,
)

router = APIRouter(prefix="/moni", tags=["10. Moni AI Assistant (Gemini Tool Calling)"])


@router.get("/conversations")
def read_moni_conversations(
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return {"conversations": list_conversations(db, merchant, user)}


@router.get("/conversations/{conversation_id}", response_model=MoniConversationDetailResponse)
def read_moni_conversation_detail(
    conversation_id: str,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return get_conversation_detail(db, merchant, user, conversation_id)


@router.post("/chat", response_model=MoniChatResponse)
def post_moni_chat(
    payload: MoniChatRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return chat_with_moni(db, merchant, user, payload)


@router.post("/actions/{action_id}/decision")
def post_moni_action_decision(
    action_id: str,
    payload: MoniActionDecisionRequest,
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return decide_action_draft(
        db,
        merchant,
        user,
        action_id=action_id,
        decision=payload.decision,
        note=payload.note,
        idempotency_key=idempotency_key,
    )
