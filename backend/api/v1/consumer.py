"""MoMo Consumer (End-User) API routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_roles
from backend.schemas.consumer import QrPayRequest, ServiceDepositRequest
from backend.services.consumer_service import (
    consumer_pay_debt,
    consumer_qr_pay,
    consumer_send_deposit,
    get_consumer_home,
)

router = APIRouter(prefix="/consumer", tags=["2b. MoMo Consumer User (Ready)"])


@router.get("/home")
def read_consumer_home(user=Depends(require_roles("consumer")), db: Session = Depends(get_db)):
    return get_consumer_home(db, user)


@router.post("/qr-pay")
def qr_pay(
    payload: QrPayRequest,
    user=Depends(require_roles("consumer")),
    db: Session = Depends(get_db),
):
    return consumer_qr_pay(db, user, payload)


@router.post("/pay-debt/{debt_id}")
def pay_retail_debt(
    debt_id: int,
    user=Depends(require_roles("consumer")),
    db: Session = Depends(get_db),
):
    return consumer_pay_debt(db, user, debt_id)


@router.post("/deposit")
def pay_service_deposit(
    payload: ServiceDepositRequest,
    user=Depends(require_roles("consumer")),
    db: Session = Depends(get_db),
):
    return consumer_send_deposit(db, user, payload)
