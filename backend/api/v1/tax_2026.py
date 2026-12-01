"""Sổ Thuế 2026: bóc tách doanh thu tính thuế từ sổ quỹ, so với ngưỡng 1 tỷ, lập nháp số liệu kỳ kê khai."""
from __future__ import annotations

from typing import Dict, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem
from backend.services import tax_service
from backend.services.cfo_service import get_owner_merchant

router = APIRouter(prefix="/tax", tags=["6. Sổ Thuế 2026"])
owner_only = require_roles("owner")


class FilingIn(BaseModel):
    period: str = Field(min_length=4, max_length=8, description="2026 (cả năm) hoặc 2026-Q4")
    note: str = Field(default="", max_length=500)


@router.get("/status", response_model=ModuleStatusItem)
def tax_status(user=Depends(owner_only)) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="tax_2026",
        title="Sổ Thuế Sạch 2026 (NĐ 141/2026, TT 18/2026 sửa đổi bởi TT 50/2026)",
        state="ready",
        allowed_roles=["owner"],
        next_endpoints=["GET /api/v1/tax/summary", "GET /api/v1/tax/filings", "POST /api/v1/tax/filings"],
        notes="Doanh thu bóc tách từ sổ quỹ; ngưỡng và tỷ lệ đọc từ config/tax_2026.json.",
    )


@router.get("/summary")
def get_tax_summary(year: Optional[int] = Query(default=None, ge=2020, le=2100), user=Depends(owner_only),
                    db: Session = Depends(get_db)):
    """Doanh thu tính thuế từ đầu năm (kèm từng bút gốc), dự báo cả năm, thuế ước tính, cảnh báo chi tiền mặt."""
    return tax_service.summary(db, get_owner_merchant(db, user), year)


class OpeningIn(BaseModel):
    year: int = Field(ge=2020, le=2100)
    months: Dict[int, float] = Field(description="{tháng: doanh thu}; 0 để xóa")
    note: str = Field(default="", max_length=200)


@router.put("/opening-revenue")
def put_opening_revenue(body: OpeningIn, user=Depends(owner_only), db: Session = Depends(get_db)):
    """Tự khai doanh thu các tháng trước khi dùng Moni (sổ giấy), để dự báo cả năm và ngưỡng 1 tỷ đúng hơn."""
    return tax_service.set_opening_revenue(db, get_owner_merchant(db, user), body.year, body.months, body.note)


@router.get("/filings")
def list_tax_filings(user=Depends(owner_only), db: Session = Depends(get_db)):
    return tax_service.list_filings(db, get_owner_merchant(db, user).id)


@router.post("/filings", status_code=201)
def save_tax_filing(body: FilingIn, user=Depends(owner_only), db: Session = Depends(get_db)):
    """Lưu NHÁP số liệu kỳ kê khai (mẫu 01/CNKD). Không nộp thay chủ quán."""
    return tax_service.save_filing_draft(db, get_owner_merchant(db, user), body.period, body.note)
