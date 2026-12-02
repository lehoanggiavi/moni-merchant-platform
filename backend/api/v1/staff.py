"""Staff POS API router (Isolated shift view, sales, and audited refunds)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem
from backend.schemas.staff import StaffRefundCreateRequest, StaffSaleCreateRequest
from backend.services.staff_service import get_staff_shift, record_staff_sale, submit_staff_refund

router = APIRouter(prefix="/staff", tags=["3. Staff POS (Ready)"])


@router.get("/status", response_model=ModuleStatusItem)
def staff_status(user=Depends(require_roles("staff", "owner"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="staff",
        title="Thu ngân Quầy (Ẩn Ví chủ & Chặn hoàn tiền ca đêm / Mule-Trap)",
        state="ready",
        allowed_roles=["staff", "owner"],
        next_endpoints=["GET /api/v1/staff/shift", "POST /api/v1/staff/sales", "POST /api/v1/staff/refunds"],
        notes=f"Đã sẵn sàng cho {user.role} ({user.email}). Mọi lệnh hoàn đơn đi qua L1 Mule-Trap + XGBoost TreeSHAP.",
    )


@router.get("/shift")
def get_shift_overview(user=Depends(require_roles("staff", "owner")), db: Session = Depends(get_db)):
    return get_staff_shift(db, user)


@router.post("/sales", status_code=status.HTTP_201_CREATED)
def create_pos_sale(
    payload: StaffSaleCreateRequest,
    user=Depends(require_roles("staff", "owner")),
    db: Session = Depends(get_db),
):
    return record_staff_sale(db, user, payload)


@router.post("/refunds")
def create_pos_refund(
    payload: StaffRefundCreateRequest,
    x_idempotency_key: str = Header(default="", alias="X-Idempotency-Key"),
    user=Depends(require_roles("staff", "owner")),
    db: Session = Depends(get_db),
):
    idem_key = x_idempotency_key.strip() if isinstance(x_idempotency_key, str) else ""
    return submit_staff_refund(db, user, payload, idempotency_key=idem_key)
