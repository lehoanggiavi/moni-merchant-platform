"""Chi cố định hằng tháng (lương, điện nước, thuê mặt bằng): khai một lần, tự thành khoản phải trả mỗi kỳ."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import require_roles
from backend.services import recurring_service
from backend.services.cfo_service import get_owner_merchant

router = APIRouter(prefix="/cfo/recurring", tags=["2b. Chi cố định hằng tháng"])
owner_only = require_roles("owner")


class RecurringIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    expense_group: str = Field(min_length=2, max_length=48)
    amount: float = Field(gt=0, le=5_000_000_000)
    day_of_month: int = Field(ge=1, le=31)


@router.get("")
def list_recurring(user=Depends(owner_only), db: Session = Depends(get_db)):
    merchant = get_owner_merchant(db, user)
    recurring_service.materialize(db, merchant)
    return recurring_service.list_recurring(db, merchant)


@router.post("", status_code=201)
def create_recurring(body: RecurringIn, user=Depends(owner_only), db: Session = Depends(get_db)):
    return recurring_service.create_recurring(db, get_owner_merchant(db, user), body.name, body.expense_group,
                                              body.amount, body.day_of_month)


@router.delete("/{rec_id}")
def delete_recurring(rec_id: int, user=Depends(owner_only), db: Session = Depends(get_db)):
    return recurring_service.delete_recurring(db, get_owner_merchant(db, user), rec_id)
