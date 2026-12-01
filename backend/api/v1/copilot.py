"""Hybrid Qwen Structured CFO Planner & Voice Quick Cash API router."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.database import get_db
from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem
from backend.schemas.copilot import ApplyPlanRequest, CopilotAskRequest, QuickCashRequest
from backend.services.cfo_service import get_owner_merchant
from backend.services.copilot_service import apply_copilot_plan, ask_cfo_planner, parse_and_record_quick_cash

router = APIRouter(prefix="/copilot", tags=["8. Voice & Hybrid Qwen CFO Planner (Ready)"])


@router.get("/status", response_model=ModuleStatusItem)
def copilot_status(user=Depends(require_roles("owner"))) -> ModuleStatusItem:
    cfg = get_settings()
    if cfg.llm_api_key:
        mode_txt = f"Qwen ({cfg.llm_model})"
    elif cfg.gemini_api_key:
        mode_txt = f"Google Gemini ({cfg.gemini_model})"
    else:
        mode_txt = "Chế độ lập kế hoạch đối chiếu nội bộ (chưa gắn Gemini/Qwen API Key)"
    return ModuleStatusItem(
        module="copilot",
        title="Moni AI Cố vấn & Lập kế hoạch Tài chính (Hybrid LLM + CFO Re-Simulator)",
        state="ready",
        allowed_roles=["owner"],
        next_endpoints=[
            "POST /api/v1/copilot/ask",
            "POST /api/v1/copilot/apply-plan",
            "POST /api/v1/copilot/quick-cash",
        ],
        notes=f"Đã xác thực Chủ quán ({user.email}). Engine hiện tại: {mode_txt}.",
    )


@router.post("/ask")
def ask_copilot(
    payload: CopilotAskRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return ask_cfo_planner(db, merchant, user, payload)


@router.post("/apply-plan")
def apply_plan_endpoint(
    payload: ApplyPlanRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return apply_copilot_plan(db, merchant, user, payload)


@router.post("/quick-cash", status_code=status.HTTP_201_CREATED)
def parse_quick_cash(
    payload: QuickCashRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return parse_and_record_quick_cash(db, merchant, user, payload)
