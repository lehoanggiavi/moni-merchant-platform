"""MoMo Admin Ecosystem Ops Router (CASA, Red Label Approval Loop, Dynamic Tax Policy)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem
from backend.services.admin_service import (
    decide_red_label,
    get_admin_overview,
    get_admin_risk_events,
    update_tax_policy,
)

router = APIRouter(prefix="/admin", tags=["7. MoMo Admin Ops (Ready)"])


class RedLabelDecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(approve|reject)$")


class TaxConfigUpdateRequest(BaseModel):
    threshold: float = Field(..., ge=100_000_000)
    cash_expense_limit: float = Field(..., ge=1_000_000)


@router.get("/status", response_model=ModuleStatusItem)
def admin_status(user=Depends(require_roles("admin"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="admin",
        title="Quản trị Hệ sinh thái MoMo (CASA, Nhãn Đỏ, Policy Thuế)",
        state="ready",
        allowed_roles=["admin"],
        next_endpoints=[
            "GET /api/v1/admin/overview",
            "GET /api/v1/admin/risk-events",
            "GET /api/v1/admin/red-labels",
            "POST /api/v1/admin/red-labels/{candidate_id}/decision",
            "PUT /api/v1/admin/tax-config",
        ],
        notes=f"Đã sẵn sàng cho Admin MoMo ({user.email}). Duyệt Nhãn Đỏ tự động chặn toàn mạng lưới.",
    )


@router.get("/overview")
def read_admin_overview(user=Depends(require_roles("admin")), db: Session = Depends(get_db)):
    return get_admin_overview(db)


@router.get("/risk-events")
def list_admin_risk_events(
    merchant_id: Optional[str] = Query(default=None),
    decision: Optional[str] = Query(default=None),
    scenario: Optional[str] = Query(default=None),
    limit: int = Query(default=60, ge=1, le=200),
    user=Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    return get_admin_risk_events(db, merchant_id=merchant_id, decision=decision, scenario=scenario, limit=limit)


@router.get("/red-labels")
def list_red_labels(user=Depends(require_roles("admin")), db: Session = Depends(get_db)):
    overview = get_admin_overview(db)
    return {"items": overview["red_labels"]}


@router.post("/red-labels/{candidate_id}/decision")
def decide_red_label_endpoint(
    candidate_id: int,
    payload: RedLabelDecisionRequest,
    user=Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    return decide_red_label(db, user, candidate_id, payload.decision)


@router.put("/tax-config")
def update_tax_policy_endpoint(
    payload: TaxConfigUpdateRequest,
    user=Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    return update_tax_policy(db, user, payload.threshold, payload.cash_expense_limit)
