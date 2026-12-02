"""Tax 2026 Compliance Router (ND 68 & ND 141/2026, TT 18/2026 & 01/CNKD)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.database import get_db
from backend.core.security import require_roles
from backend.schemas.common import ModuleStatusItem
from backend.schemas.tax import OpeningRevenueRequest, TaxDocumentUpload, TaxFilingCreateRequest
from backend.services.cfo_service import get_owner_merchant
from backend.services.tax_service import (
    cashflow_csv,
    attach_document,
    cashflow_table,
    document_file,
    create_tax_filing_draft,
    get_tax_summary,
    set_opening_revenue,
)

router = APIRouter(prefix="/tax", tags=["6. Tax 2026 Compliance (Ready)"])


@router.get("/status", response_model=ModuleStatusItem)
def tax_status(user=Depends(require_roles("owner"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="tax_2026",
        title="Sổ Thuế Sạch 2026 (NĐ 68 & NĐ 141/2026, TT 18/2026)",
        state="ready",
        allowed_roles=["owner"],
        next_endpoints=["GET /api/v1/tax/summary", "POST /api/v1/tax/filings", "PUT /api/v1/tax/opening-revenue"],
        notes=f"Đã sẵn sàng cho Chủ quán ({user.email}). Tự động bóc tách ngưỡng 1 tỷ, chứng từ >=5tr và nháp 01/CNKD.",
    )


@router.get("/summary")
def read_tax_summary(user=Depends(require_roles("owner")), db: Session = Depends(get_db)):
    merchant = get_owner_merchant(db, user)
    return get_tax_summary(db, merchant)


@router.post("/filings")
def save_tax_filing(
    payload: Optional[TaxFilingCreateRequest] = None,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return create_tax_filing_draft(db, merchant, user, payload)


@router.put("/opening-revenue")
def put_opening_revenue(
    payload: OpeningRevenueRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    """Tự khai doanh thu các tháng trước khi dùng Moni, để dự báo cả năm và ngưỡng 1 tỷ sát hơn."""
    merchant = get_owner_merchant(db, user)
    return set_opening_revenue(db, merchant, payload.year, payload.months, payload.note)


@router.get("/cashflow")
def read_cashflow_table(user=Depends(require_roles("owner")), db: Session = Depends(get_db)):
    """Bảng dòng tiền trong năm đã phân loại: nhóm, kênh, có tính doanh thu thuế không, lý do, chứng từ."""
    return cashflow_table(db, get_owner_merchant(db, user))


@router.get("/cashflow.csv")
def export_cashflow_csv(user=Depends(require_roles("owner")), db: Session = Depends(get_db)):
    merchant = get_owner_merchant(db, user)
    body = cashflow_csv(db, merchant)
    year = get_settings().today.year
    return Response(content=body.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="dong-tien-{year}-{merchant.id}.csv"'})


@router.post("/expenses/{entry_id}/documents", status_code=201)
def upload_expense_document(entry_id: int, payload: TaxDocumentUpload, user=Depends(require_roles("owner")),
                            db: Session = Depends(get_db)):
    """Đính chứng từ (JPG/PNG/PDF ≤ 3 MB) vào một khoản chi của quán."""
    merchant = get_owner_merchant(db, user)
    return attach_document(db, merchant, user, entry_id, payload.filename, payload.content_type, payload.data_base64)


@router.get("/documents/{doc_id}")
def download_document(doc_id: int, user=Depends(require_roles("owner")), db: Session = Depends(get_db)):
    d, path = document_file(db, get_owner_merchant(db, user), doc_id)
    return FileResponse(str(path), media_type=d.content_type, filename=d.filename,
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})
