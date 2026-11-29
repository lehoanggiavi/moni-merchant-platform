"""CFO Core skeleton router (Step #1 to implement)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem, StubFeatureResponse

router = APIRouter(prefix="/cfo", tags=["2. CFO Core (Skeleton)"])


@router.get("/status", response_model=ModuleStatusItem)
def cfo_status(user=Depends(require_roles("owner"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="cfo",
        title="Dòng tiền CFO, Túi Thần Tài & Vay Nhanh",
        state="skeleton",
        allowed_roles=["owner"],
        next_endpoints=["GET /api/v1/cfo/dashboard", "POST /api/v1/cfo/sweep", "GET /api/v1/cfo/invoices"],
        notes=f"Đã xác thực Chủ quán ({user.email}). Sẵn sàng lắp logic Dự báo 14 ngày & Túi Thần Tài.",
    )


@router.get("/dashboard", response_model=StubFeatureResponse)
def get_cfo_dashboard(user=Depends(require_roles("owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng CFO Dashboard đang chờ triển khai ở bước tiếp theo.",
    )


@router.post("/sweep", response_model=StubFeatureResponse)
def sweep_ttt(user=Depends(require_roles("owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng quét Túi Thần Tài (kèm Idempotency-Key) đang chờ triển khai.",
    )


@router.get("/invoices", response_model=StubFeatureResponse)
def list_invoices(user=Depends(require_roles("owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng quản lý hóa đơn NCC đang chờ triển khai.",
    )
