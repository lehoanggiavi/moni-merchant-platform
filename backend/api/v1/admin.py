"""MoMo Admin Ecosystem Ops skeleton router (Step #6 to implement)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem, StubFeatureResponse

router = APIRouter(prefix="/admin", tags=["7. MoMo Admin Ops (Skeleton)"])


@router.get("/status", response_model=ModuleStatusItem)
def admin_status(user=Depends(require_roles("admin"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="admin",
        title="Quản trị Hệ sinh thái MoMo (CASA, Nhãn Đỏ, Policy Thuế)",
        state="skeleton",
        allowed_roles=["admin"],
        next_endpoints=["GET /api/v1/admin/overview", "GET /api/v1/admin/red-labels", "PUT /api/v1/admin/tax-config"],
        notes=f"Đã xác thực Admin MoMo ({user.email}). Sẵn sàng quản trị mạng lưới tiểu thương.",
    )


@router.get("/overview", response_model=StubFeatureResponse)
def get_admin_overview(user=Depends(require_roles("admin"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng thống kê CASA & Vay Nhanh toàn mạng đang chờ triển khai.",
    )


@router.get("/red-labels", response_model=StubFeatureResponse)
def list_red_labels(user=Depends(require_roles("admin"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng duyệt Nhãn Đỏ toàn mạng đang chờ triển khai.",
    )


@router.put("/tax-config", response_model=StubFeatureResponse)
def update_tax_policy(user=Depends(require_roles("admin"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng cập nhật chính sách thuế động đang chờ triển khai.",
    )
