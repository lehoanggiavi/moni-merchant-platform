"""Industry-Adaptive CFO Core API endpoints (Step #1 — Ready)."""
from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Header, status
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_roles
from backend.models.entities import CustomerDebt, SupplierInvoice
from backend.schemas.cfo import (
    CashflowRagRequest,
    CodBatchCreateRequest,
    CustomerDebtCollectRequest,
    CustomerDebtCreateRequest,
    DepositCreateRequest,
    PayInvoiceRequest,
    PayableCreateRequest,
    ReserveAdjustRequest,
    SweepRequest,
)
from backend.schemas.common import ModuleStatusItem
from backend.services.cashflow_rag_service import ask_cashflow_rag, get_cashflow_rag_status
from backend.services.cfo_service import (
    adjust_reserve,
    collect_customer_debt,
    create_cod_batch,
    create_customer_debt,
    create_customer_deposit,
    create_payable,
    execute_ttt_sweep,
    get_cfo_dashboard,
    get_owner_merchant,
    pay_payable,
    settle_cod_batch,
    settle_customer_deposit,
)

router = APIRouter(prefix="/cfo", tags=["2. CFO Core (Ready)"])


@router.get("/status", response_model=ModuleStatusItem)
def cfo_status(user=Depends(require_roles("owner"))) -> ModuleStatusItem:
    return ModuleStatusItem(
        module="cfo",
        title="Dòng tiền CFO thích ứng theo Ngành, Túi Thần Tài & Công nợ 2 chiều",
        state="ready",
        allowed_roles=["owner"],
        next_endpoints=[
            "GET /api/v1/cfo/dashboard",
            "GET /api/v1/cfo/rag/status",
            "POST /api/v1/cfo/rag/ask",
            "POST /api/v1/cfo/sweep",
            "POST /api/v1/cfo/invoices",
            "POST /api/v1/cfo/customer-debts",
            "POST /api/v1/cfo/deposits",
            "POST /api/v1/cfo/cod-batches",
        ],
        notes=f"Đã hoàn thiện cho Chủ quán ({user.email}). Hỗ trợ F&B, Tạp hóa, Dịch vụ & Online COD.",
    )


@router.get("/dashboard")
def read_cfo_dashboard(user=Depends(require_roles("owner")), db: Session = Depends(get_db)):
    merchant = get_owner_merchant(db, user)
    from backend.services.recurring_service import materialize

    materialize(db, merchant)  # chi cố định hằng tháng -> khoản phải trả của kỳ sắp tới (idempotent)
    return get_cfo_dashboard(db, merchant)


@router.get("/rag/status")
def read_cfo_rag_status(user=Depends(require_roles("owner")), db: Session = Depends(get_db)):
    merchant = get_owner_merchant(db, user)
    return get_cashflow_rag_status(db, merchant, user)


@router.post("/rag/ask")
def ask_cfo_rag_endpoint(
    payload: CashflowRagRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return ask_cashflow_rag(db, merchant, user, payload)


@router.post("/sweep")
def sweep_ttt(
    payload: SweepRequest,
    x_idempotency_key: str = Header(default="", alias="X-Idempotency-Key"),
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return execute_ttt_sweep(db, merchant, user, payload, idempotency_key=x_idempotency_key)


@router.get("/invoices")
def list_invoices(user=Depends(require_roles("owner")), db: Session = Depends(get_db)):
    merchant = get_owner_merchant(db, user)
    rows = (
        db.query(SupplierInvoice)
        .filter(SupplierInvoice.merchant_id == merchant.id)
        .order_by(SupplierInvoice.status.asc(), SupplierInvoice.due_date.asc())
        .all()
    )
    return {"items": rows}


@router.post("/invoices", status_code=status.HTTP_201_CREATED)
def add_invoice(
    payload: PayableCreateRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return create_payable(db, merchant, user, payload)


@router.post("/invoices/{invoice_id}/pay")
def pay_invoice(
    invoice_id: int,
    payload: PayInvoiceRequest | None = Body(default=None),
    x_idempotency_key: str = Header(default="", alias="X-Idempotency-Key"),
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return pay_payable(
        db,
        merchant,
        user,
        invoice_id,
        idempotency_key=x_idempotency_key,
        pay_amount=payload.pay_amount if payload is not None else None,
        payment_channel=payload.payment_channel if payload is not None else "bank_transfer",
    )


@router.get("/customer-debts")
def list_customer_debts(user=Depends(require_roles("owner")), db: Session = Depends(get_db)):
    merchant = get_owner_merchant(db, user)
    rows = (
        db.query(CustomerDebt)
        .filter(CustomerDebt.merchant_id == merchant.id)
        .order_by(CustomerDebt.status.asc(), CustomerDebt.due_date.asc())
        .all()
    )
    return {"items": rows}


@router.post("/customer-debts", status_code=status.HTTP_201_CREATED)
def add_customer_debt(
    payload: CustomerDebtCreateRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return create_customer_debt(db, merchant, user, payload)


@router.post("/customer-debts/{debt_id}/collect")
def collect_debt(
    debt_id: int,
    payload: CustomerDebtCollectRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return collect_customer_debt(db, merchant, user, debt_id, payload.payment_method)


@router.post("/deposits", status_code=status.HTTP_201_CREATED)
def add_deposit(
    payload: DepositCreateRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return create_customer_deposit(db, merchant, user, payload)


@router.post("/deposits/{deposit_id}/complete")
def complete_deposit(
    deposit_id: int,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return settle_customer_deposit(db, merchant, user, deposit_id, "complete")


@router.post("/deposits/{deposit_id}/refund")
def refund_deposit(
    deposit_id: int,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return settle_customer_deposit(db, merchant, user, deposit_id, "refund")


@router.post("/cod-batches", status_code=status.HTTP_201_CREATED)
def add_cod_batch(
    payload: CodBatchCreateRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return create_cod_batch(db, merchant, user, payload)


@router.post("/cod-batches/{batch_id}/settle")
def settle_batch(
    batch_id: int,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return settle_cod_batch(db, merchant, user, batch_id, "settle")


@router.post("/cod-batches/{batch_id}/return")
def return_batch(
    batch_id: int,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return settle_cod_batch(db, merchant, user, batch_id, "return")


@router.post("/reserve")
def adjust_merchant_reserve(
    payload: ReserveAdjustRequest,
    user=Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    merchant = get_owner_merchant(db, user)
    return adjust_reserve(db, merchant, user, payload)
