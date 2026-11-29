"""Per-Merchant ML Refund Audit & Exact TreeSHAP Router."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem
from backend.schemas.safety import RefundLockToggleRequest
from backend.services.cfo_service import get_owner_merchant
from backend.services.safety_service import get_ml_audit_report, toggle_refund_lock

router = APIRouter(prefix="/ml", tags=["5. ML Fraud Audit & TreeSHAP (Ready)"])


@router.get("/status", response_model=ModuleStatusItem)
def ml_status(user=Depends(require_roles("owner"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="ml_audit",
        title="Kiểm toán Hoàn tiền Nội bộ & Mule-Trap (XGBoost + Exact TreeSHAP)",
        state="ready",
        allowed_roles=["owner"],
        next_endpoints=["GET /api/v1/ml/audit", "POST /api/v1/ml/refund-lock"],
        notes=f"Đã sẵn sàng cho Chủ quán ({user.email}). Chấm điểm 8 đặc trưng theo baseline từng quán + Time/Merchant Split.",
    )


@router.get("/audit")
def get_ml_audit(user=Depends(require_roles("owner")), db: Session = Depends(get_db)):
    merchant = get_owner_merchant(db, user)
    return get_ml_audit_report(db, merchant)


@router.post("/refund-lock")
def set_refund_lock(
    payload: RefundLockToggleRequest | None = None,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    locked = payload.locked if payload is not None else None
    return toggle_refund_lock(db, merchant, user, locked=locked)
