"""ML Fraud Audit & TreeSHAP skeleton router (Step #4 to implement)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem, StubFeatureResponse

router = APIRouter(prefix="/ml", tags=["5. ML Fraud Audit & TreeSHAP (Skeleton)"])


@router.get("/status", response_model=ModuleStatusItem)
def ml_status(user=Depends(require_roles("owner"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="ml_audit",
        title="Kiểm toán Ca ML (XGBoost + Exact TreeSHAP + IsolationForest)",
        state="skeleton",
        allowed_roles=["owner"],
        next_endpoints=["GET /api/v1/ml/audit", "POST /api/v1/ml/refund-lock"],
        notes=f"Đã xác thực Chủ quán ({user.email}). Sẵn sàng chấm điểm 8 đặc trưng ca làm việc.",
    )


@router.get("/audit", response_model=StubFeatureResponse)
def get_ml_audit(user=Depends(require_roles("owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng Kiểm toán ML + TreeSHAP đang chờ triển khai.",
    )


@router.post("/refund-lock", response_model=StubFeatureResponse)
def toggle_refund_lock(user=Depends(require_roles("owner"))):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chức năng Khóa hoàn tiền ca đêm đang chờ triển khai.",
    )
