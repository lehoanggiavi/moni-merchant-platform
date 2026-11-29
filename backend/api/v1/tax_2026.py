"""Tax 2026 skeleton router (Step #5 to implement)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem, StubFeatureResponse

router = APIRouter(prefix="/tax", tags=["6. Tax 2026 Compliance (Skeleton)"])


@router.get("/status", response_model=ModuleStatusItem)
def tax_status(user=Depends(require_roles("owner"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="tax_2026",
        title="Sổ Thuế Sạch 2026 (NĐ 68 & NĐ 141/2026, TT 18/2026)",
        state="skeleton",
        allowed_roles=["owner"],
        next_endpoints=["GET /api/v1/tax/summary", "POST /api/v1/tax/filings"],
        notes=f"Đã xác thực Chủ quán ({user.email}). Sẵn sàng đọc ngưỡng 1 tỷ từ config/tax_2026.json.",
    )


@router.get("/summary", response_model=StubFeatureResponse)
def get_tax_summary(user=Depends(require_roles("owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng bóc tách Sổ Thuế 2026 đang chờ triển khai.",
    )


@router.post("/filings", response_model=StubFeatureResponse)
def save_tax_filing(user=Depends(require_roles("owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng lưu nháp tờ khai 01/CNKD đang chờ triển khai.",
    )
