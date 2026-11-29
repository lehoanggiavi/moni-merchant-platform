"""Staff POS skeleton router (Step #2 to implement)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem, StubFeatureResponse

router = APIRouter(prefix="/staff", tags=["3. Staff POS (Skeleton)"])


@router.get("/status", response_model=ModuleStatusItem)
def staff_status(user=Depends(require_roles("staff", "owner"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="staff",
        title="Thu ngân Quầy (Ẩn Ví chủ & Chặn hoàn tiền ca đêm)",
        state="skeleton",
        allowed_roles=["staff", "owner"],
        next_endpoints=["GET /api/v1/staff/shift", "POST /api/v1/staff/sales", "POST /api/v1/staff/refunds"],
        notes=f"Đã xác thực {user.role} ({user.email}). Dữ liệu Ví/Túi Thần Tài/Thuế được cách ly.",
    )


@router.get("/shift", response_model=StubFeatureResponse)
def get_shift_overview(user=Depends(require_roles("staff", "owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng xem ca thu ngân đang chờ triển khai.",
    )


@router.post("/sales", response_model=StubFeatureResponse)
def create_pos_sale(user=Depends(require_roles("staff", "owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng ghi nhận đơn VietQR/Tiền mặt đang chờ triển khai.",
    )


@router.post("/refunds", response_model=StubFeatureResponse)
def create_pos_refund(user=Depends(require_roles("staff", "owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng hoàn đơn & kiểm tra Khóa ca đêm đang chờ triển khai.",
    )
