"""Closed-Loop B2B Supplier Shield & Context-Grounded Scam Message Router."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem
from backend.schemas.safety import (
    RiskFeedbackRequest,
    ScamMessageCheckRequest,
    VendorCheckRequest,
    VendorRiskActionRequest,
)
from backend.services.cfo_service import get_owner_merchant
from backend.services.safety_service import (
    evaluate_vendor_payment,
    get_safety_overview,
    resolve_vendor_risk_action,
    scan_scam_message,
    submit_risk_feedback,
)

router = APIRouter(prefix="/shield", tags=["4. B2B Digital Pause & Scam Shield (Ready)"])


@router.get("/status", response_model=ModuleStatusItem)
def shield_status(user=Depends(require_roles("owner"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="b2b_shield",
        title="Lá chắn B2B (Private Vendor Memory) & Soi Tin nhắn Đối chiếu Sổ thật",
        state="ready",
        allowed_roles=["owner"],
        next_endpoints=[
            "GET /api/v1/shield/overview",
            "POST /api/v1/shield/vendor-check",
            "POST /api/v1/shield/vendor-action",
            "POST /api/v1/shield/message-check",
        ],
        notes=f"Đã sẵn sàng cho Chủ quán ({user.email}). Liên thông CFO, Vendor Memory & Admin Nhãn Đỏ.",
    )


@router.get("/overview")
def read_shield_overview(user=Depends(require_roles("owner")), db: Session = Depends(get_db)):
    merchant = get_owner_merchant(db, user)
    return get_safety_overview(db, merchant)


@router.post("/vendor-check")
def check_vendor_payment(
    payload: VendorCheckRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return evaluate_vendor_payment(db, merchant, user, payload)


@router.post("/vendor-action")
def act_on_vendor_risk(
    payload: VendorRiskActionRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return resolve_vendor_risk_action(db, merchant, user, payload)


@router.post("/message-check")
def scan_message(
    payload: ScamMessageCheckRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return scan_scam_message(db, merchant, user, payload)


@router.post("/events/{event_id}/feedback")
def update_event_feedback(
    event_id: int,
    payload: RiskFeedbackRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return submit_risk_feedback(db, merchant, user, event_id, payload.feedback)
