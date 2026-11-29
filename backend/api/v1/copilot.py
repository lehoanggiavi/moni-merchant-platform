"""Voice Quick Cash & Grounded Copilot skeleton router (Step #7 to implement)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem, StubFeatureResponse

router = APIRouter(prefix="/copilot", tags=["8. Voice & AI Copilot (Skeleton)"])


@router.get("/status", response_model=ModuleStatusItem)
def copilot_status(user=Depends(require_roles("owner"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="copilot",
        title="Ghi sổ Giọng nói & Cố vấn CFO/Thuế RAG",
        state="skeleton",
        allowed_roles=["owner"],
        next_endpoints=["POST /api/v1/copilot/quick-cash", "POST /api/v1/copilot/ask"],
        notes=f"Đã xác thực Chủ quán ({user.email}). Bảo vệ PII Masking đã bật ở tầng security.",
    )


@router.post("/quick-cash", response_model=StubFeatureResponse)
def parse_quick_cash(user=Depends(require_roles("owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng ghi sổ nhanh bằng giọng nói đang chờ triển khai.",
    )


@router.post("/ask", response_model=StubFeatureResponse)
def ask_copilot(user=Depends(require_roles("owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng hỏi đáp Copilot RAG đang chờ triển khai.",
    )
