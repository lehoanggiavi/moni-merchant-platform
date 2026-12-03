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


# ---- Đồng bộ doanh thu từ máy POS (file CSV xuất từ KiotViet/Sapo...) ----
from pydantic import BaseModel as _BM, Field as _F  # noqa: E402

from backend.services import pos_import_service  # noqa: E402


class PosImportRequest(_BM):
    content: str = _F(min_length=10, max_length=1_100_000)
    source: str = _F(default="POS", max_length=30)


@router.post("/pos-import")
def import_pos_file(payload: PosImportRequest, user=Depends(require_roles("staff", "owner")), db: Session = Depends(get_db)):
    """Nhập file xuất từ máy POS: mỗi đơn thành doanh thu đúng kênh thanh toán, đơn trùng mã bỏ qua."""
    if not user.merchant_id:
        from fastapi import HTTPException

        raise HTTPException(status_code=400, detail="Tài khoản chưa gắn cửa hàng.")
    res = pos_import_service.import_pos_csv(db, user, user.merchant_id, payload.content, payload.source)
    if user.role == "staff":
        res["shift"] = get_staff_shift(db, user)
    return res


@router.get("/pos-import/sample")
def pos_import_sample(user=Depends(require_roles("staff", "owner"))):
    """File mẫu kiểu KiotViet để thử đồng bộ."""
    return {"filename": "kiotviet-mau.csv", "content": pos_import_service.sample_csv()}
