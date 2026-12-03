"""Aggregate API v1 router and live system module readiness catalog."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.database import get_db
from fastapi.security import HTTPAuthorizationCredentials
from backend.core.security import bearer_scheme, get_current_user
from backend.schemas.common import ModuleStatusItem
from backend.services.audit_service import write_audit_log
from backend.services.bootstrap_service import DEMO_MERCHANT_IDS, reset_demo_data

from . import admin, auth, b2b_shield, cfo, recurring, consumer, copilot, ml_audit, moni, staff, tax_2026

api_v1_router = APIRouter(prefix="/api/v1")


class ResetDemoRequest(BaseModel):
    merchant_id: Optional[str] = None
api_v1_router.include_router(auth.router)
api_v1_router.include_router(cfo.router)
api_v1_router.include_router(recurring.router)  # chi cố định hằng tháng
api_v1_router.include_router(consumer.router)
api_v1_router.include_router(staff.router)
api_v1_router.include_router(b2b_shield.router)
api_v1_router.include_router(ml_audit.router)
api_v1_router.include_router(tax_2026.router)
api_v1_router.include_router(admin.router)
api_v1_router.include_router(copilot.router)
api_v1_router.include_router(moni.router)


@api_v1_router.get("/system/modules", response_model=List[ModuleStatusItem], tags=["System"])
def list_system_modules() -> List[ModuleStatusItem]:
    """Return build status across all 8 platform modules so team tracks incremental progress."""
    return [
        ModuleStatusItem(
            module="auth",
            title="Xác thực JWT, Đăng ký Hộ KD & Phân quyền RBAC",
            state="ready",
            allowed_roles=["owner", "staff", "admin"],
            next_endpoints=["POST /api/v1/auth/register", "POST /api/v1/auth/login", "GET /api/v1/auth/me"],
            notes="Đã hoàn thiện hoàn chỉnh kèm PBKDF2 hash, JWT Bearer & AuditLog.",
        ),
        ModuleStatusItem(
            module="cfo",
            title="Dòng tiền CFO thích ứng Ngành, Túi Thần Tài & Vay Nhanh",
            state="ready",
            allowed_roles=["owner"],
            next_endpoints=[
                "GET /api/v1/cfo/dashboard",
                "GET /api/v1/cfo/rag/status",
                "POST /api/v1/cfo/rag/ask",
                "POST /api/v1/cfo/sweep",
                "POST /api/v1/cfo/invoices",
                "POST /api/v1/cfo/customer-debts",
                "POST /api/v1/cfo/reserve",
            ],
            notes="Đã hoàn thiện (Bước #1): công thức Tiền thảnh thơi chung + hiển thị riêng cho F&B, Tạp hóa, Dịch vụ & Online COD.",
        ),
        ModuleStatusItem(
            module="staff",
            title="Thu ngân Quầy (Staff POS)",
            state="ready",
            allowed_roles=["staff", "owner"],
            next_endpoints=["GET /api/v1/staff/shift", "POST /api/v1/staff/sales", "POST /api/v1/staff/refunds"],
            notes="Đã hoàn thiện: thu VietQR/tiền mặt liên thông Ví chủ & hoàn đơn qua L1 Mule-Trap + XGBoost.",
        ),
        ModuleStatusItem(
            module="b2b_shield",
            title="Digital Pause B2B & Quét Scam Thuế",
            state="ready",
            allowed_roles=["owner"],
            next_endpoints=[
                "GET /api/v1/shield/overview",
                "POST /api/v1/shield/vendor-check",
                "POST /api/v1/shield/vendor-action",
                "POST /api/v1/shield/message-check",
            ],
            notes="Đã hoàn thiện: Private Vendor Memory + Đối chiếu Sổ Thuế/CFO thật + Đẩy Nhãn Đỏ Admin.",
        ),
        ModuleStatusItem(
            module="ml_audit",
            title="Kiểm toán Ca ML (XGBoost + Exact TreeSHAP)",
            state="ready",
            allowed_roles=["owner"],
            next_endpoints=["GET /api/v1/ml/audit", "POST /api/v1/ml/refund-lock"],
            notes="Đã hoàn thiện: Chấm điểm 8 đặc trưng nội bộ, Time/Merchant Split & Khóa hoàn tiền POS.",
        ),
        ModuleStatusItem(
            module="tax_2026",
            title="Sổ Thuế Sạch 2026 (NĐ 68 & NĐ 141)",
            state="ready",
            allowed_roles=["owner"],
            next_endpoints=["GET /api/v1/tax/summary", "POST /api/v1/tax/filings"],
            notes="Đã hoàn thiện: Bóc tách doanh thu vs tiền cọc/COD, cảnh báo tiền mặt >= 5tr & lưu nháp tờ khai 01/CNKD.",
        ),
        ModuleStatusItem(
            module="admin",
            title="Quản trị Hệ sinh thái MoMo (Admin Ops)",
            state="ready",
            allowed_roles=["admin"],
            next_endpoints=[
                "GET /api/v1/admin/overview",
                "GET /api/v1/admin/red-labels",
                "POST /api/v1/admin/red-labels/{candidate_id}/decision",
                "PUT /api/v1/admin/tax-config",
            ],
            notes="Đã hoàn thiện: Tổng hợp CASA, duyệt Nhãn Đỏ chặn toàn mạng & cấu hình thuế động.",
        ),
        ModuleStatusItem(
            module="copilot",
            title="Moni AI Cố vấn Tài chính (Qwen Structured + CFO Re-Simulator) & Ghi sổ",
            state="ready",
            allowed_roles=["owner"],
            next_endpoints=["POST /api/v1/copilot/ask", "POST /api/v1/copilot/apply-plan", "POST /api/v1/copilot/quick-cash"],
            notes="Đã hoàn thiện: đối chiếu số liệu thật, so sánh phương án xử lý thiếu hụt & mô phỏng lại trước khi duyệt.",
        ),
        ModuleStatusItem(
            module="moni",
            title="Trợ lý Chủ quán Moni AI (Hội thoại đa lượt + Tool Calling + Đề xuất xác nhận)",
            state="ready",
            allowed_roles=["owner"],
            next_endpoints=[
                "GET /api/v1/moni/conversations",
                "GET /api/v1/moni/conversations/{id}",
                "POST /api/v1/moni/chat",
                "POST /api/v1/moni/actions/{id}/decision",
            ],
            notes="Hội thoại tổng hợp Dòng tiền, An toàn B2B, Hoàn tiền và Thuế 2026 qua Gemini Function Calling có xác nhận 2 bước.",
        ),
        ModuleStatusItem(
            module="consumer",
            title="Khách hàng MoMo (Quét QR · Trả nợ Tạp hóa · Đặt cọc Dịch vụ)",
            state="ready",
            allowed_roles=["consumer"],
            next_endpoints=["GET /api/v1/consumer/home", "POST /api/v1/consumer/qr-pay", "POST /api/v1/consumer/pay-debt/{id}", "POST /api/v1/consumer/deposit"],
            notes="Đã hoàn thiện kết nối 2 chiều trực tiếp từ Ví MoMo cá nhân sang CFO Hộ kinh doanh.",
        ),
    ]


@api_v1_router.get("/system/env", tags=["System"])
def read_system_env():
    cfg = get_settings()
    return {
        "app_env": cfg.app_env,
        "demo_reset_enabled": cfg.app_env == "development" or cfg.demo_reset_owner_only,
        "demo_merchant_ids": list(DEMO_MERCHANT_IDS),
    }


@api_v1_router.post("/system/reset-demo", tags=["System"])
def reset_demo_endpoint(
    payload: Optional[ResetDemoRequest] = Body(default=None),
    db: Session = Depends(get_db),
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
):
    cfg = get_settings()
    mid = payload.merchant_id if payload is not None else None
    if cfg.app_env != "development":
        if not cfg.demo_reset_owner_only:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Chỉ cho phép Reset dữ liệu mẫu ở chế độ development.",
            )
        # Bản chạy cho giám khảo: phải đăng nhập chủ quán, chỉ đặt lại đúng quán mẫu của mình.
        user = get_current_user(creds=creds, db=db)
        if user.role != "owner" or not user.merchant_id or mid != user.merchant_id or mid not in DEMO_MERCHANT_IDS:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Chỉ chủ quán mẫu được đặt lại dữ liệu của chính quán mình.",
            )
    res = reset_demo_data(db, merchant_id=mid)
    write_audit_log(db, "dev-demo", "system", "RESET_DEMO_DATA", "/api/v1/system/reset-demo", 200, mid, str(res["message"]))
    return res
