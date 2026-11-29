"""B2B Shield & Scam Scanner skeleton router (Step #3 to implement)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem, StubFeatureResponse

router = APIRouter(prefix="/shield", tags=["4. B2B Digital Pause & Scam Shield (Skeleton)"])


@router.get("/status", response_model=ModuleStatusItem)
def shield_status(user=Depends(require_roles("owner"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="b2b_shield",
        title="Digital Pause B2B (Vendor RAG) & Soi Scam Thuế",
        state="skeleton",
        allowed_roles=["owner"],
        next_endpoints=["POST /api/v1/shield/vendor-check", "POST /api/v1/shield/message-check"],
        notes=f"Đã xác thực Chủ quán ({user.email}). Sẵn sàng đối chiếu Vendor Memory & Nhãn Đỏ.",
    )


@router.post("/vendor-check", response_model=StubFeatureResponse)
def check_vendor_payment(user=Depends(require_roles("owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng Digital Pause B2B đang chờ triển khai.",
    )


@router.post("/message-check", response_model=StubFeatureResponse)
def scan_message(user=Depends(require_roles("owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng quét tin nhắn giả mạo Thuế/Ngân hàng đang chờ triển khai.",
    )
