"""Aggregate API v1 router and live system module readiness catalog."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter

from backend.schemas.common import ModuleStatusItem

from . import admin, auth, b2b_shield, cfo, copilot, ml_audit, staff, tax_2026

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(auth.router)
api_v1_router.include_router(cfo.router)
api_v1_router.include_router(staff.router)
api_v1_router.include_router(b2b_shield.router)
api_v1_router.include_router(ml_audit.router)
api_v1_router.include_router(tax_2026.router)
api_v1_router.include_router(admin.router)
api_v1_router.include_router(copilot.router)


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
            title="Dòng tiền CFO, Túi Thần Tài & Vay Nhanh",
            state="skeleton",
            allowed_roles=["owner"],
            next_endpoints=["GET /api/v1/cfo/dashboard", "POST /api/v1/cfo/sweep", "GET /api/v1/cfo/invoices"],
            notes="Khung router + RBAC đã sẵn sàng — Bước lắp #1.",
        ),
        ModuleStatusItem(
            module="staff",
            title="Thu ngân Quầy (Staff POS)",
            state="skeleton",
            allowed_roles=["staff", "owner"],
            next_endpoints=["GET /api/v1/staff/shift", "POST /api/v1/staff/sales", "POST /api/v1/staff/refunds"],
            notes="Khung router + cách ly quyền đã sẵn sàng — Bước lắp #2.",
        ),
        ModuleStatusItem(
            module="b2b_shield",
            title="Digital Pause B2B & Quét Scam Thuế",
            state="skeleton",
            allowed_roles=["owner"],
            next_endpoints=["POST /api/v1/shield/vendor-check", "POST /api/v1/shield/message-check"],
            notes="Khung router + bảng RedLabelCandidate đã sẵn sàng — Bước lắp #3.",
        ),
        ModuleStatusItem(
            module="ml_audit",
            title="Kiểm toán Ca ML (XGBoost + TreeSHAP)",
            state="skeleton",
            allowed_roles=["owner"],
            next_endpoints=["GET /api/v1/ml/audit", "POST /api/v1/ml/refund-lock"],
            notes="Khung router + RBAC đã sẵn sàng — Bước lắp #4.",
        ),
        ModuleStatusItem(
            module="tax_2026",
            title="Sổ Thuế Sạch 2026 (NĐ 68 & NĐ 141)",
            state="skeleton",
            allowed_roles=["owner"],
            next_endpoints=["GET /api/v1/tax/summary", "POST /api/v1/tax/filings"],
            notes="Khung router + bảng TaxFiling/LearnedSender & config/tax_2026.json sẵn sàng — Bước lắp #5.",
        ),
        ModuleStatusItem(
            module="admin",
            title="Quản trị Hệ sinh thái MoMo (Admin Ops)",
            state="skeleton",
            allowed_roles=["admin"],
            next_endpoints=["GET /api/v1/admin/overview", "GET /api/v1/admin/red-labels", "PUT /api/v1/admin/tax-config"],
            notes="Khung router chỉ cho phép role 'admin' — Bước lắp #6.",
        ),
        ModuleStatusItem(
            module="copilot",
            title="Ghi sổ Giọng nói & Copilot RAG",
            state="skeleton",
            allowed_roles=["owner"],
            next_endpoints=["POST /api/v1/copilot/quick-cash", "POST /api/v1/copilot/ask"],
            notes="Khung router + PII Masking sẵn sàng — Bước lắp #7.",
        ),
    ]
