"""Sổ Nợ Hai Phía: API cho chủ quán (role owner) và khách (role customer).

Luật phân quyền: chủ quán chỉ thấy sổ của quán mình; khách chỉ thấy sổ ĐÃ liên kết với ví của mình.
Truy cập sổ của người khác trả 404 (không tiết lộ sự tồn tại).
"""
from __future__ import annotations

import asyncio
import json
import secrets
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.idempotency import lookup_idempotent_response
from backend.core.security import decode_access_token, require_roles, verify_password
from backend.models.entities import IdempotencyRecord, Merchant, User
from backend.models.sono import (
    SnClaimCheck,
    SnConsent,
    SnCustomer,
    SnDebt,
    SnDebtEvent,
    SnMerchantProfile,
    SnPayment,
    SnRelationship,
)
from backend.services.sono import industry as sono_industry
from backend.services.sono import ai, clock, ledger, realtime
from backend.services.sono.seed import CONSENT_WORDING, grant_consent

router = APIRouter(prefix="/sono", tags=["Sổ Nợ Hai Phía"])

owner_only = require_roles("owner")
customer_only = require_roles("consumer")  # vai khách của app chung là "consumer"
owner_or_customer = require_roles("owner", "consumer")
# Nhân viên quầy: được ghi nợ, xem sổ, đưa mã liên kết; KHÔNG được thu/gạch, sửa, xóa, nhắc nợ.
counter_staff = require_roles("owner", "staff")

REMIND_MIN_GAP = timedelta(days=3)
LINK_CODE_TTL = timedelta(minutes=10)
LINK_MAX_FAILS = 5
# Đếm lần nhập sai mã liên kết theo khách (trong tiến trình; cùng giới hạn một worker như WebSocket).
_link_failures: Dict[int, List[datetime]] = {}


# ---------------------------------------------------------------- schemas
class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    qty: int = Field(ge=1, le=999)


class ParseIn(BaseModel):
    text: str = Field(min_length=1, max_length=400)


class DebtCreateIn(BaseModel):
    relationship_id: Optional[int] = None
    new_alias: Optional[str] = Field(default=None, min_length=2, max_length=160)
    amount: int = Field(gt=0, le=200_000_000)
    items: List[ItemIn] = Field(default_factory=list)
    note: str = Field(default="", max_length=300)
    due_date: Optional[date] = None
    source_text: Optional[str] = Field(default=None, max_length=400)


class AmendIn(BaseModel):
    amount: int = Field(gt=0, le=200_000_000)
    items: Optional[List[ItemIn]] = None
    note: Optional[str] = Field(default=None, max_length=300)
    reason: str = Field(default="", max_length=300)


class DisputeIn(BaseModel):
    reason: str = Field(min_length=1, max_length=300)
    proposed_amount: Optional[int] = Field(default=None, gt=0, le=200_000_000)


class SnoozeIn(BaseModel):
    until: date


class CashIn(BaseModel):
    amount: int = Field(gt=0, le=200_000_000)


class ForgiveIn(BaseModel):
    password: str = Field(min_length=1)
    reason: str = Field(default="", max_length=300)


class LinkIn(BaseModel):
    code: str = Field(min_length=6, max_length=6)
    agree: bool
    wording_version: str


class ConsentIn(BaseModel):
    relationship_id: int
    scope: str
    agree: bool
    wording_version: str


class QuoteIn(BaseModel):
    merchant_id: str
    purchase_amount: int = Field(ge=0, le=200_000_000)


class AllocationIn(BaseModel):
    debt_id: int
    amount: int = Field(gt=0)


class SimPaymentIn(BaseModel):
    merchant_id: str
    purchase_amount: int = Field(ge=0, le=200_000_000)
    debt_allocations: List[AllocationIn] = Field(default_factory=list)
    amount: int = Field(gt=0, le=400_000_000)


class ClaimIn(BaseModel):
    claimed_amount: int = Field(gt=0, le=200_000_000)
    claimed_ref: str = Field(default="", max_length=64)
    within_hours: int = Field(default=48, ge=1, le=720)


# ---------------------------------------------------------------- helpers
def _actor(user: User, customer: Optional[SnCustomer] = None) -> str:
    if customer:
        return f"customer:{customer.id}"
    if user.role == "staff":
        return f"staff:{user.id}"  # nhật ký ghi rõ nhân viên nào ghi
    return f"merchant:{user.merchant_id}"


def _customer(db: Session, user: User) -> SnCustomer:
    """Ví Sổ Nợ của khách. Tài khoản consumer của app chính (vd user@momo.vn) chưa có ví thì tạo lần đầu:
    chỉ là định danh ví, chưa liên kết quán nào và chưa đồng ý gì (liên kết cần mã ở quầy + đồng ý riêng)."""
    c = db.query(SnCustomer).filter(SnCustomer.user_id == user.id).first()
    if c is not None:
        return c
    if user.role != "consumer":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tài khoản chưa có ví khách hàng.")
    c = SnCustomer(user_id=user.id, wallet_id=f"CW-U{user.id:06d}", display_name=user.full_name)
    db.add(c)
    try:
        db.commit()
    except IntegrityError:  # hai request đầu tiên đến cùng lúc
        db.rollback()
        c = db.query(SnCustomer).filter(SnCustomer.user_id == user.id).one()
    return c


def _industry(db: Session, merchant_id: str) -> str:
    m = db.query(Merchant).filter(Merchant.id == merchant_id).first()
    return m.industry if m is not None else sono_industry.DEFAULT_INDUSTRY


def _profile(db: Session, merchant_id: str) -> SnMerchantProfile:
    p = db.query(SnMerchantProfile).filter(SnMerchantProfile.merchant_id == merchant_id).first()
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Quán chưa bật Sổ Nợ.")
    return p


def _parse_iso_utc(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _customer_can_access_merchant(db: Session, user: User, merchant_id: str) -> bool:
    from .sono_demo import demo_merchant_ids, demo_session_for_user

    sess = demo_session_for_user(db, user.id)
    if sess is not None:
        return merchant_id == sess.merchant_id
    return merchant_id not in demo_merchant_ids(db)


def _customer_shop_profile(db: Session, user: User, merchant_id: str) -> SnMerchantProfile:
    prof = _profile(db, merchant_id)
    if not _customer_can_access_merchant(db, user, merchant_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Quán chưa bật Sổ Nợ.")
    return prof


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy dòng nợ.")


def _merchant_debt(db: Session, user: User, debt_id: int, lock: bool = True):
    debt = db.query(SnDebt).filter(SnDebt.id == debt_id).first()
    if debt is None:
        raise _not_found()
    rel = db.query(SnRelationship).filter(SnRelationship.id == debt.relationship_id).first()
    if rel is None or rel.merchant_id != user.merchant_id:
        raise _not_found()
    if lock:
        rel = ledger.lock_relationship(db, rel.id)
    return rel, debt


def _customer_debt(db: Session, customer: SnCustomer, debt_id: int, lock: bool = True):
    debt = db.query(SnDebt).filter(SnDebt.id == debt_id).first()
    if debt is None:
        raise _not_found()
    rel = db.query(SnRelationship).filter(SnRelationship.id == debt.relationship_id).first()
    if rel is None or rel.customer_id != customer.id or rel.status != "linked":
        raise _not_found()
    if lock:
        rel = ledger.lock_relationship(db, rel.id)
    return rel, debt


def _transition(db: Session, rel, type_: str, payload: Dict[str, Any], actor: str, debt: SnDebt):
    try:
        ev = ledger.append_event(db, rel, type_, payload, actor, debt)
    except ledger.TransitionError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return ev


def _debt_out(debt: SnDebt, rel: SnRelationship) -> Dict[str, Any]:
    return {
        "id": debt.id, "relationship_id": rel.id, "status": debt.status, "amount": debt.amount,
        "paid": debt.paid, "balance": debt.amount - debt.paid, "items": json.loads(debt.items),
        "note": debt.note, "due_date": debt.due_date, "snoozed_until": debt.snoozed_until,
        "dispute_reason": debt.dispute_reason,
        "dispute_proposed_amount": debt.dispute_proposed_amount, "created_at": debt.created_at,
        "confirmed_at": debt.confirmed_at, "settled_at": debt.settled_at,
        "counts_for_capital": debt.confirmed_at is not None,
    }


def _book_code(rel: SnRelationship) -> str:
    return ledger.match_code(rel.head_hash)


def _active_consent(db: Session, customer_id: int, rel_id: int, scope: str) -> Optional[SnConsent]:
    return (db.query(SnConsent)
            .filter(SnConsent.customer_id == customer_id, SnConsent.relationship_id == rel_id,
                    SnConsent.scope == scope, SnConsent.revoked_at.is_(None))
            .order_by(SnConsent.id.desc()).first())


def _idem_replay(db: Session, key: Optional[str], scope: str):
    if not key:
        return None
    hit = lookup_idempotent_response(db, key, scope)
    return hit["body"] if hit else None


def _idem_store(db: Session, key: Optional[str], scope: str, body: Dict[str, Any]) -> None:
    """Ghi bản ghi idempotency trong CÙNG giao dịch với thao tác tiền."""
    if key:
        db.add(IdempotencyRecord(idempotency_key=key, scope=scope, status_code=200,
                                 response_json=json.dumps(body, ensure_ascii=False)))


def _ok(rel: SnRelationship, debt: Optional[SnDebt] = None, **extra) -> Dict[str, Any]:
    out: Dict[str, Any] = {"match_code": _book_code(rel), **extra}
    if debt is not None:
        out["debt"] = _debt_out(debt, rel)
    return out


# ---------------------------------------------------------------- chủ quán
@router.get("/merchant/book")
def merchant_book(user=Depends(counter_staff), db: Session = Depends(get_db)):
    prof = _profile(db, user.merchant_id)
    rels = db.query(SnRelationship).filter(SnRelationship.merchant_id == user.merchant_id).order_by(SnRelationship.id).all()
    out = []
    for rel in rels:
        debts = db.query(SnDebt).filter(SnDebt.relationship_id == rel.id).order_by(SnDebt.id).all()
        out.append({
            "relationship_id": rel.id, "alias": rel.merchant_alias, "link_status": rel.status,
            "match_code": _book_code(rel),
            "balance_confirmed": sum(d.amount - d.paid for d in debts if d.status in ledger.COLLECTIBLE_STATES),
            "balance_unconfirmed": sum(d.amount - d.paid for d in debts
                                       if d.status in {"one_sided", "pending_confirm", "disputed"}),
            "debts": [_debt_out(d, rel) for d in debts],
        })
    return {"shop_name": prof.shop_name, "wallet_id": prof.wallet_id, "relationships": out,
            "industry": sono_industry.public(_industry(db, user.merchant_id))}


@router.get("/merchant/industry")
def merchant_industry(user=Depends(counter_staff), db: Session = Depends(get_db)):
    """Câu chữ và câu mẫu của Sổ Nợ theo ngành của quán (dùng cả khi quán chưa bật)."""
    return sono_industry.public(_industry(db, user.merchant_id))


@router.post("/merchant/enable")
def enable_sono(user=Depends(owner_only), db: Session = Depends(get_db)):
    """Bật Sổ Nợ cho quán của chủ quán đang đăng nhập (idempotent).
    Bảng giá khởi tạo lấy theo ngành của quán (chủ quán sửa sau), để bước so giá có dữ liệu ngay."""
    prof = db.query(SnMerchantProfile).filter(SnMerchantProfile.merchant_id == user.merchant_id).first()
    if prof is None:
        m = db.query(Merchant).filter(Merchant.id == user.merchant_id).first()
        if m is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy cửa hàng.")
        ind = sono_industry.profile(m.industry)
        if not ind.get("enabled", True):
            raise HTTPException(status.HTTP_409_CONFLICT, "Nhóm ngành này chưa dùng Sổ Nợ hai phía.")
        prof = SnMerchantProfile(merchant_id=m.id, wallet_id=f"MW-{secrets.token_hex(4).upper()}",
                                 shop_name=m.name, verified=True,
                                 price_book=json.dumps(ind.get("price_book", []), ensure_ascii=False))
        db.add(prof)
        db.commit()
    return {"merchant_id": prof.merchant_id, "shop_name": prof.shop_name, "wallet_id": prof.wallet_id,
            "industry": sono_industry.public(_industry(db, prof.merchant_id))}


@router.get("/shops")
def list_shops(user=Depends(customer_only), db: Session = Depends(get_db)):
    """Giả lập 'quét QR của quán': danh sách quán đã bật Sổ Nợ (chỉ tên công khai).

    Khách của một phiên demo chỉ thấy quán của phiên đó; khách thường không thấy các quán demo."""
    from .sono_demo import demo_merchant_ids, demo_session_for_user

    sess = demo_session_for_user(db, user.id)
    q = db.query(SnMerchantProfile)
    if sess is not None:
        q = q.filter(SnMerchantProfile.merchant_id == sess.merchant_id)
    else:
        hidden = demo_merchant_ids(db)
        if hidden:
            q = q.filter(SnMerchantProfile.merchant_id.notin_(hidden))
    return [{"merchant_id": p.merchant_id, "shop_name": p.shop_name, "verified": p.verified}
            for p in q.order_by(SnMerchantProfile.shop_name).all()]


@router.post("/debts/parse")
def parse_debt(body: ParseIn, user=Depends(counter_staff), db: Session = Depends(get_db)):
    """Đề xuất từ câu nói. KHÔNG ghi gì vào sổ; chủ quán phải bấm xác nhận (POST /debts)."""
    prof = _profile(db, user.merchant_id)
    aliases = [{"id": r.id, "alias": r.merchant_alias}
               for r in db.query(SnRelationship).filter(SnRelationship.merchant_id == user.merchant_id).all()]
    return ai.parse_text(body.text, json.loads(prof.price_book), aliases,
                         price_mode=sono_industry.profile(_industry(db, user.merchant_id))["price_mode"])


@router.post("/debts")
def create_debt(body: DebtCreateIn, user=Depends(counter_staff), db: Session = Depends(get_db),
                idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key")):
    scope = f"sono_debt:{user.merchant_id}"
    replay = _idem_replay(db, idempotency_key, scope)
    if replay is not None:
        return replay
    _profile(db, user.merchant_id)
    actor = _actor(user)
    if (body.relationship_id is None) == (body.new_alias is None):
        raise HTTPException(422, "Chọn đúng một: relationship_id hoặc new_alias.")
    if body.relationship_id is not None:
        rel = db.query(SnRelationship).filter(SnRelationship.id == body.relationship_id).first()
        if rel is None or rel.merchant_id != user.merchant_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy sổ.")
        rel = ledger.lock_relationship(db, rel.id)
    else:
        rel = ledger.create_relationship(db, user.merchant_id, body.new_alias, actor)
    due = body.due_date or sono_industry.default_due_date(_industry(db, user.merchant_id), clock.now().date())
    debt = ledger.create_debt(db, rel, body.amount, [i.model_dump() for i in body.items], body.note,
                              due.isoformat() if due else None, actor,
                              source={"text": body.source_text} if body.source_text else None)
    dup = (db.query(SnDebt).filter(SnDebt.fingerprint == debt.fingerprint, SnDebt.id != debt.id,
                                   SnDebt.status.in_(ledger.OPEN_STATES)).first())
    result = _ok(rel, debt, possible_duplicate_of=dup.id if dup else None)
    _idem_store(db, idempotency_key, scope, result)
    db.commit()
    return result


@router.post("/debts/{debt_id}/amend")
def amend_debt(debt_id: int, body: AmendIn, user=Depends(owner_only), db: Session = Depends(get_db)):
    rel, debt = _merchant_debt(db, user, debt_id)
    payload: Dict[str, Any] = {"amount": body.amount, "linked": rel.status == "linked", "reason": body.reason,
                               "previous_amount": debt.amount}
    if body.items is not None:
        payload["items"] = [i.model_dump() for i in body.items]
    if body.note is not None:
        payload["note"] = body.note
    _transition(db, rel, "debt.amended", payload, _actor(user), debt)
    db.commit()
    return _ok(rel, debt)


@router.post("/debts/{debt_id}/cash-received")
def cash_received(debt_id: int, body: CashIn, user=Depends(owner_only), db: Session = Depends(get_db)):
    """Ngoại lệ duy nhất ngoài tiền ví: chủ quán tự xác nhận thu tiền mặt. Khách thấy sự kiện này."""
    rel, debt = _merchant_debt(db, user, debt_id)
    _transition(db, rel, "cash.received", {"amount": body.amount, "channel": "cash"}, _actor(user), debt)
    db.add(SnPayment(wallet_txn_ref=f"CASH-{secrets.token_hex(6).upper()}", merchant_id=user.merchant_id,
                     payer_wallet_id=None, amount=body.amount, debt_amount=body.amount, channel="cash",
                     allocations=json.dumps([{"debt_id": debt.id, "amount": body.amount}]),
                     created_at=clock.now_iso()))
    db.commit()
    return _ok(rel, debt)


@router.post("/debts/{debt_id}/forgive")
def forgive_debt(debt_id: int, body: ForgiveIn, user=Depends(owner_only), db: Session = Depends(get_db)):
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Xác thực lại thất bại.")
    rel, debt = _merchant_debt(db, user, debt_id)
    _transition(db, rel, "debt.forgiven", {"reason": body.reason, "forgiven_amount": debt.amount - debt.paid},
                _actor(user), debt)
    db.commit()
    return _ok(rel, debt)


@router.post("/debts/{debt_id}/remind")
def remind_debt(debt_id: int, user=Depends(owner_only), db: Session = Depends(get_db)):
    rel, debt = _merchant_debt(db, user, debt_id)
    if debt.status not in ledger.COLLECTIBLE_STATES or rel.status != "linked":
        raise HTTPException(status.HTTP_409_CONFLICT, "Chỉ nhắc được dòng nợ đã được khách xác nhận.")
    if _active_consent(db, rel.customer_id, rel.id, "reminders") is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Khách chưa đồng ý nhận nhắc nợ.")
    today = clock.today_iso()
    if debt.snoozed_until and debt.snoozed_until >= today:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Khách đã hẹn trả ngày {debt.snoozed_until}.")
    if debt.due_date and debt.due_date > today:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Chưa tới hạn ({debt.due_date}).")
    if debt.last_reminded_at and clock.now() - _parse_iso_utc(debt.last_reminded_at) < REMIND_MIN_GAP:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Mỗi dòng nợ chỉ nhắc tối đa 1 lần mỗi 3 ngày.")
    prof = _profile(db, rel.merchant_id)
    message = (f"{prof.shop_name} nhắc nhẹ: khoản {debt.amount - debt.paid:,}đ ghi ngày {debt.created_at[:10]}. "
               "Bạn có thể trả khi quét QR lần tới, hoặc hẹn ngày trả.").replace(",", ".")
    _transition(db, rel, "reminder.sent", {"message": message, "channel": "in_app"}, _actor(user), debt)
    db.commit()
    return _ok(rel, debt, message=message)


@router.post("/relationships/{rel_id}/link-code")
def create_link_code(rel_id: int, user=Depends(counter_staff), db: Session = Depends(get_db)):
    """Mã 6 số hiện ở quầy; khách nhập/quét ở lần thanh toán đầu tiên. Không dùng danh bạ."""
    rel = db.query(SnRelationship).filter(SnRelationship.id == rel_id).first()
    if rel is None or rel.merchant_id != user.merchant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy sổ.")
    if rel.status == "linked":
        raise HTTPException(status.HTTP_409_CONFLICT, "Sổ này đã liên kết ví.")
    for _ in range(10):
        code = f"{secrets.randbelow(10**6):06d}"
        if db.query(SnRelationship).filter(SnRelationship.link_code == code).first() is None:
            break
    rel.link_code = code
    rel.link_code_expires_at = (clock.now() + LINK_CODE_TTL).isoformat()
    db.commit()
    return {"relationship_id": rel.id, "code": code, "expires_at": rel.link_code_expires_at}


@router.post("/claims/screenshot")
def check_screenshot_claim(body: ClaimIn, user=Depends(owner_only), db: Session = Depends(get_db)):
    """Đối chiếu "đã chuyển" với tiền thật về ví. Chỉ trả lời có/không; KHÔNG đổi trạng thái dòng nợ nào."""
    since = (clock.now() - timedelta(hours=body.within_hours)).isoformat()
    q = db.query(SnPayment).filter(SnPayment.merchant_id == user.merchant_id, SnPayment.channel == "wallet_qr",
                                   SnPayment.amount == body.claimed_amount, SnPayment.created_at >= since)
    if body.claimed_ref:
        q = q.filter(SnPayment.wallet_txn_ref == body.claimed_ref.strip().upper())
    pay = q.order_by(SnPayment.id.desc()).first()
    verdict = "money_received" if pay else "no_money"
    db.add(SnClaimCheck(merchant_id=user.merchant_id, claimed_amount=body.claimed_amount,
                        claimed_ref=body.claimed_ref, verdict=verdict,
                        matched_payment_id=pay.id if pay else None, created_at=clock.now_iso()))
    db.commit()
    return {
        "verdict": verdict,
        "matched_payment": {"wallet_txn_ref": pay.wallet_txn_ref, "amount": pay.amount,
                            "created_at": pay.created_at} if pay else None,
        "message": ("Tiền đã về ví." if pay else
                    "Chưa có giao dịch nào khớp về ví. Ảnh chụp hay tin nhắn không gạch được nợ."),
        "debt_state_changed": False,
    }


@router.get("/merchant/capital-offer")
def capital_offer(user=Depends(owner_only), db: Session = Depends(get_db)):
    """MÀN HÌNH MÔ PHỎNG. Không phải đề nghị cho vay."""
    prof = _profile(db, user.merchant_id)
    rel_ids = [r.id for r in db.query(SnRelationship).filter(SnRelationship.merchant_id == user.merchant_id).all()]
    debts = db.query(SnDebt).filter(SnDebt.relationship_id.in_(rel_ids)).all() if rel_ids else []
    confirmed = [d for d in debts if d.confirmed_at is not None]  # dòng một phía không được tính
    merchant_wallets = {w for (w,) in db.query(SnMerchantProfile.wallet_id).all()}
    pays = db.query(SnPayment).filter(SnPayment.merchant_id == user.merchant_id, SnPayment.channel == "wallet_qr",
                                      SnPayment.debt_amount > 0).all()
    excluded = [p for p in pays if p.payer_wallet_id in merchant_wallets or p.payer_wallet_id == prof.wallet_id]
    valid = [p for p in pays if p not in excluded]
    by_wallet: Dict[str, int] = {}
    for p in valid:
        by_wallet[p.payer_wallet_id] = by_wallet.get(p.payer_wallet_id, 0) + p.debt_amount
    repaid = sum(by_wallet.values())
    concentration = max(by_wallet.values()) / repaid if repaid else 0.0
    settled = [d for d in confirmed if d.status == "settled"]
    on_time = [d for d in settled if (d.due_date and d.settled_at[:10] <= d.due_date)
               or (not d.due_date and _parse_iso_utc(d.settled_at) - _parse_iso_utc(d.created_at)
                   <= timedelta(days=30))]
    reasons = []
    if len(by_wallet) < 5:
        reasons.append(f"Cần ít nhất 5 ví khách độc lập trả nợ qua ví (hiện có {len(by_wallet)}).")
    if concentration > 0.5:
        reasons.append("Hơn 50% tiền trả nợ đến từ một ví: cần đa dạng hơn.")
    credit_sales = sum(d.amount for d in confirmed)
    return {
        "simulation_only": True,
        "disclaimer": ("Màn hình mô phỏng. Sổ nợ không tính lãi/phí. Ứng vốn thật là sản phẩm riêng, "
                       "đi qua đối tác được cấp phép."),
        "confirmed_credit_sales": credit_sales,
        "repaid_via_wallet_independent": repaid,
        "independent_payer_wallets": len(by_wallet),
        "excluded_payments": len(excluded),
        "top_wallet_share": round(concentration, 2),
        "on_time_rate": round(len(on_time) / len(settled), 2) if settled else None,
        "eligible": not reasons,
        "reasons": reasons,
        "indicative_amount": int(min(repaid * 0.3, 20_000_000) // 100_000 * 100_000) if not reasons else 0,
    }


# ---------------------------------------------------------------- khách
@router.get("/consents/wording")
def consent_wording():
    return CONSENT_WORDING


@router.get("/me/debts")
def my_debts(user=Depends(customer_only), db: Session = Depends(get_db)):
    cust = _customer(db, user)
    rels = db.query(SnRelationship).filter(SnRelationship.customer_id == cust.id,
                                           SnRelationship.status == "linked").all()
    out = []
    for rel in rels:
        prof = _profile(db, rel.merchant_id)
        debts = db.query(SnDebt).filter(SnDebt.relationship_id == rel.id).order_by(SnDebt.id).all()
        out.append({
            "relationship_id": rel.id, "merchant_id": rel.merchant_id, "shop_name": prof.shop_name,
            "shop_verified": prof.verified, "match_code": _book_code(rel),
            "book_title": sono_industry.profile(_industry(db, rel.merchant_id))["title"],
            "reminders_consent_id": getattr(_active_consent(db, cust.id, rel.id, "reminders"), "id", None),
            "link_consent_id": getattr(_active_consent(db, cust.id, rel.id, "link_ledger"), "id", None),
            "debts": [_debt_out(d, rel) for d in debts],
        })
    return {"wallet_id": cust.wallet_id, "books": out}


@router.post("/me/links")
def link_wallet(body: LinkIn, user=Depends(customer_only), db: Session = Depends(get_db)):
    cust = _customer(db, user)
    wording = CONSENT_WORDING["link_ledger"]
    if not body.agree or body.wording_version != wording["version"]:
        raise HTTPException(422, "Cần đồng ý rõ ràng với nội dung liên kết hiện hành.")
    now = clock.now()
    recent = [t for t in _link_failures.get(cust.id, []) if now - t < LINK_CODE_TTL]
    _link_failures[cust.id] = recent
    if len(recent) >= LINK_MAX_FAILS:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Nhập sai quá nhiều lần, thử lại sau 10 phút.")
    rel = db.query(SnRelationship).filter(SnRelationship.link_code == body.code).first()
    if rel is None or rel.status == "linked" or not rel.link_code_expires_at \
            or rel.link_code_expires_at < now.isoformat() \
            or not _customer_can_access_merchant(db, user, rel.merchant_id):
        recent.append(now)
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mã liên kết không đúng hoặc đã hết hạn.")
    if rel.customer_id is not None and rel.customer_id != cust.id:
        # Sổ từng liên kết với ví khác (đã hủy): không được chuyển lịch sử nợ sang người khác.
        raise HTTPException(status.HTTP_409_CONFLICT, "Sổ này thuộc về một ví khác. Quán cần tạo sổ mới.")
    existing = db.query(SnRelationship).filter(SnRelationship.merchant_id == rel.merchant_id,
                                               SnRelationship.customer_id == cust.id,
                                               SnRelationship.status == "linked").first()
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Bạn đã có sổ liên kết với quán này.")
    rel = ledger.lock_relationship(db, rel.id)
    consent = grant_consent(db, cust.id, rel.id, "link_ledger")
    rel.customer_id, rel.status, rel.confirmed_at = cust.id, "linked", clock.now_iso()
    rel.link_code = rel.link_code_expires_at = None
    actor = f"customer:{cust.id}"
    ledger.append_event(db, rel, "relationship.linked", {"customer_id": cust.id, "consent_id": consent.id}, actor)
    for debt in db.query(SnDebt).filter(SnDebt.relationship_id == rel.id, SnDebt.status == "one_sided").all():
        ledger.append_event(db, rel, "debt.sent_for_confirm", {}, "system", debt)
    db.commit()
    prof = _profile(db, rel.merchant_id)
    return {"relationship_id": rel.id, "shop_name": prof.shop_name, "match_code": _book_code(rel)}


@router.post("/debts/{debt_id}/confirm")
def confirm_debt(debt_id: int, user=Depends(customer_only), db: Session = Depends(get_db)):
    cust = _customer(db, user)
    rel, debt = _customer_debt(db, cust, debt_id)
    _transition(db, rel, "debt.confirmed", {"seen_amount": debt.amount}, f"customer:{cust.id}", debt)
    db.commit()
    return _ok(rel, debt)


@router.post("/debts/{debt_id}/dispute")
def dispute_debt(debt_id: int, body: DisputeIn, user=Depends(customer_only), db: Session = Depends(get_db)):
    cust = _customer(db, user)
    rel, debt = _customer_debt(db, cust, debt_id)
    payload = {"reason": body.reason}
    if body.proposed_amount:
        payload["proposed_amount"] = body.proposed_amount
    _transition(db, rel, "debt.disputed", payload, f"customer:{cust.id}", debt)
    db.commit()
    return _ok(rel, debt)


@router.post("/debts/{debt_id}/snooze")
def snooze_debt(debt_id: int, body: SnoozeIn, user=Depends(customer_only), db: Session = Depends(get_db)):
    cust = _customer(db, user)
    if body.until.isoformat() < clock.today_iso() or body.until > clock.now().date() + timedelta(days=60):
        raise HTTPException(422, "Ngày hẹn phải trong 60 ngày tới.")
    rel, debt = _customer_debt(db, cust, debt_id)
    _transition(db, rel, "debt.snoozed", {"until": body.until.isoformat()}, f"customer:{cust.id}", debt)
    db.commit()
    return _ok(rel, debt)


@router.post("/consents")
def grant(body: ConsentIn, user=Depends(customer_only), db: Session = Depends(get_db)):
    cust = _customer(db, user)
    wording = CONSENT_WORDING.get(body.scope)
    if wording is None or body.scope == "link_ledger":
        raise HTTPException(422, "Phạm vi đồng ý không hợp lệ.")
    if not body.agree or body.wording_version != wording["version"]:
        raise HTTPException(422, "Cần đồng ý rõ ràng với nội dung hiện hành.")
    rel = db.query(SnRelationship).filter(SnRelationship.id == body.relationship_id).first()
    if rel is None or rel.customer_id != cust.id or rel.status != "linked":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy sổ.")
    if _active_consent(db, cust.id, rel.id, body.scope):
        raise HTTPException(status.HTTP_409_CONFLICT, "Đã đồng ý trước đó.")
    rel = ledger.lock_relationship(db, rel.id)
    c = grant_consent(db, cust.id, rel.id, body.scope)
    ledger.append_event(db, rel, "consent.granted", {"scope": body.scope, "consent_id": c.id,
                                                     "wording_version": c.wording_version}, f"customer:{cust.id}")
    db.commit()
    return {"consent_id": c.id, "scope": c.scope, "granted_at": c.granted_at}


@router.delete("/consents/{consent_id}")
def revoke(consent_id: int, user=Depends(customer_only), db: Session = Depends(get_db)):
    cust = _customer(db, user)
    c = db.query(SnConsent).filter(SnConsent.id == consent_id, SnConsent.customer_id == cust.id).first()
    if c is None or c.revoked_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy sự đồng ý đang hiệu lực.")
    rel = ledger.lock_relationship(db, c.relationship_id)
    c.revoked_at = clock.now_iso()
    actor = f"customer:{cust.id}"
    ledger.append_event(db, rel, "consent.revoked", {"scope": c.scope, "consent_id": c.id}, actor)
    if c.scope == "link_ledger":
        # Hủy liên kết: dòng chưa xác nhận trở về một phía; dòng đã xác nhận giữ nguyên lịch sử.
        for debt in db.query(SnDebt).filter(SnDebt.relationship_id == rel.id,
                                            SnDebt.status.in_({"pending_confirm", "disputed"})).all():
            ledger.append_event(db, rel, "debt.marked_one_sided", {"reason": "link_revoked"}, "system", debt)
        for other in db.query(SnConsent).filter(SnConsent.relationship_id == rel.id, SnConsent.revoked_at.is_(None)).all():
            other.revoked_at = c.revoked_at
        ledger.append_event(db, rel, "relationship.revoked", {"customer_id": cust.id}, actor)
        rel.status = "revoked"
    db.commit()
    return {"consent_id": c.id, "revoked_at": c.revoked_at}


@router.post("/checkout/quote")
def checkout_quote(body: QuoteIn, user=Depends(customer_only), db: Session = Depends(get_db)):
    """Màn thanh toán: gợi ý 'trả luôn nợ cũ'. Khách tự chọn; không bao giờ tự gộp."""
    cust = _customer(db, user)
    prof = _customer_shop_profile(db, user, body.merchant_id)
    rel = db.query(SnRelationship).filter(SnRelationship.merchant_id == body.merchant_id,
                                          SnRelationship.customer_id == cust.id,
                                          SnRelationship.status == "linked").first()
    open_debts = []
    if rel is not None:
        open_debts = (db.query(SnDebt).filter(SnDebt.relationship_id == rel.id,
                                              SnDebt.status.in_(ledger.COLLECTIBLE_STATES))
                      .order_by(SnDebt.id).all())
    debt_total = sum(d.amount - d.paid for d in open_debts)
    return {
        "shop_name": prof.shop_name, "shop_verified": prof.verified, "purchase_amount": body.purchase_amount,
        "linked": rel is not None, "match_code": _book_code(rel) if rel else None,
        "open_debts": [{"debt_id": d.id, "balance": d.amount - d.paid, "created_at": d.created_at[:10],
                        "items": json.loads(d.items)} for d in open_debts],
        "suggestion": ({"label": f"Trả luôn nợ cũ {debt_total:,}đ".replace(",", "."),
                        "debt_allocations": [{"debt_id": d.id, "amount": d.amount - d.paid} for d in open_debts],
                        "amount": body.purchase_amount + debt_total} if debt_total else None),
        "amount_without_debt": body.purchase_amount,
    }


@router.post("/sim/payments")
def sim_payment(body: SimPaymentIn, user=Depends(customer_only), db: Session = Depends(get_db),
                idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key")):
    """Ví giả lập: khách quét QR của quán. Tiền thật về ví là con đường duy nhất gạch nợ tự động."""
    cust = _customer(db, user)
    scope = f"sono_pay:{cust.id}"
    replay = _idem_replay(db, idempotency_key, scope)
    if replay is not None:
        return replay
    _customer_shop_profile(db, user, body.merchant_id)
    alloc_total = sum(a.amount for a in body.debt_allocations)
    if body.amount != body.purchase_amount + alloc_total:
        raise HTTPException(422, "Số tiền phải bằng tiền hàng cộng phần trả nợ đã chọn.")
    if len({a.debt_id for a in body.debt_allocations}) != len(body.debt_allocations):
        raise HTTPException(422, "Mỗi dòng nợ chỉ xuất hiện một lần.")
    rel = None
    alloc_debts = []
    if body.debt_allocations:
        rel = db.query(SnRelationship).filter(SnRelationship.merchant_id == body.merchant_id,
                                              SnRelationship.customer_id == cust.id,
                                              SnRelationship.status == "linked").first()
        if rel is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy dòng nợ.")
        rel = ledger.lock_relationship(db, rel.id)
        for a in body.debt_allocations:
            debt = db.query(SnDebt).filter(SnDebt.id == a.debt_id, SnDebt.relationship_id == rel.id).first()
            if debt is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy dòng nợ.")
            if debt.status not in ledger.COLLECTIBLE_STATES:
                raise HTTPException(status.HTTP_409_CONFLICT,
                                    "Dòng nợ chưa được xác nhận hoặc đã chốt, không thể gạch qua QR.")
            balance = debt.amount - debt.paid
            if a.amount > balance:
                raise HTTPException(status.HTTP_409_CONFLICT,
                                    f"Số tiền trả ({a.amount:,}đ) vượt quá số nợ còn lại ({balance:,}đ).".replace(",", "."))
            alloc_debts.append((a, debt))
    txn_ref = f"SIM-{secrets.token_hex(6).upper()}"
    # Tiền đi theo đúng mô hình ví của app chung: trừ ví cá nhân khách, cộng ví quán, ghi sổ quỹ.
    # Tiền hàng là doanh thu bán hàng; phần trả nợ ghi riêng 'debt_collection' để Sổ Thuế không tính trùng.
    _move_money(db, user, body.merchant_id, body.purchase_amount, alloc_total, txn_ref, cust.display_name)
    pay = SnPayment(wallet_txn_ref=txn_ref, merchant_id=body.merchant_id,
                    payer_wallet_id=cust.wallet_id, amount=body.amount, purchase_amount=body.purchase_amount,
                    debt_amount=alloc_total, channel="wallet_qr",
                    allocations=json.dumps([a.model_dump() for a in body.debt_allocations]), created_at=clock.now_iso())
    db.add(pay)
    db.flush()
    settled = []
    for a, debt in alloc_debts:
        _transition(db, rel, "payment.applied", {"amount": a.amount, "payment_id": pay.id,
                                                  "wallet_txn_ref": pay.wallet_txn_ref, "channel": "wallet_qr"},
                    f"customer:{cust.id}", debt)
        if debt.status == "settled":
            settled.append(debt.id)
    result = {"wallet_txn_ref": pay.wallet_txn_ref, "amount": pay.amount, "purchase_amount": pay.purchase_amount,
              "debt_amount": alloc_total, "settled_debt_ids": settled,
              "match_code": _book_code(rel) if rel else None}
    _idem_store(db, idempotency_key, scope, result)
    db.info.setdefault("sono_outbox", []).append((f"merchant:{body.merchant_id}", {"event": "payment.received", **result}))
    db.commit()
    return result


# ---------------------------------------------------------------- cả hai phía
def _move_money(db: Session, user: User, merchant_id: str, purchase: int, debt_part: int, ref: str, payer: str) -> None:
    from backend.models.entities import LedgerEntry, Merchant

    total = purchase + debt_part
    if float(user.personal_balance) < total:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Ví cá nhân chỉ còn {float(user.personal_balance):,.0f}đ.".replace(",", "."))
    merchant = db.query(Merchant).filter(Merchant.id == merchant_id).one()
    user.personal_balance = float(user.personal_balance) - total
    merchant.wallet_balance = float(merchant.wallet_balance) + total
    now = clock.now()
    for amount, category, note in ((purchase, "general", "Bán hàng qua QR"),
                                   (debt_part, "debt_collection", "Thu nợ bán chịu qua QR (Sổ Nợ hai phía)")):
        if amount:
            db.add(LedgerEntry(merchant_id=merchant_id, entry_date=now.date().isoformat(),
                               entry_time=now.strftime("%H:%M"), direction="in", amount=float(amount),
                               channel="momo_qr", counterparty=payer, note=f"{note} · {ref}", flow_type="sales_rev",
                               category=category, created_by_user_id=user.id))


def _rel_for_party(db: Session, user: User, rel_id: int) -> SnRelationship:
    rel = db.query(SnRelationship).filter(SnRelationship.id == rel_id).first()
    if rel is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy sổ.")
    if user.role == "owner" and rel.merchant_id == user.merchant_id:
        return rel
    if user.role == "consumer":
        cust = _customer(db, user)
        if rel.customer_id == cust.id and rel.status == "linked":
            return rel
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy sổ.")


@router.get("/debts/{debt_id}/verify")
def verify_debt(debt_id: int, user=Depends(owner_or_customer), db: Session = Depends(get_db)):
    debt = db.query(SnDebt).filter(SnDebt.id == debt_id).first()
    if debt is None:
        raise _not_found()
    rel = _rel_for_party(db, user, debt.relationship_id)
    r = ledger.verify_relationship(db, rel.id)
    return {"relationship_id": rel.id, "ok": r.ok, "events": r.events, "match_code": r.match_code,
            "head_hash": r.head_hash, "problems": r.problems}


@router.get("/relationships/{rel_id}/events")
def relationship_events(rel_id: int, user=Depends(owner_or_customer), db: Session = Depends(get_db)):
    rel = _rel_for_party(db, user, rel_id)
    evs = db.query(SnDebtEvent).filter(SnDebtEvent.relationship_id == rel.id).order_by(SnDebtEvent.seq).all()
    hide_source = user.role == "consumer"
    out = []
    for e in evs:
        payload = json.loads(e.payload)
        if hide_source:
            payload.pop("source", None)  # câu nói gốc của chủ quán chỉ chủ quán xem
        out.append({"seq": e.seq, "type": e.type, "debt_id": e.debt_id, "actor": e.actor, "payload": payload,
                    "created_at": e.created_at, "hash": e.hash, "prev_hash": e.prev_hash})
    return {"relationship_id": rel.id, "match_code": _book_code(rel), "events": out}


@router.websocket("/ws")
async def sono_ws(websocket: WebSocket, token: str = Query(...)):
    """Kênh realtime: merchant:{id} hoặc customer:{id}. Token JWT qua query vì trình duyệt không gửi header WS."""
    from backend.core.database import SessionLocal

    try:
        payload = decode_access_token(token)
    except HTTPException:
        await websocket.close(code=4401)
        return
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == payload.get("sub"), User.is_active.is_(True)).first()
        channel = None
        if user is not None and user.role in ("owner", "staff") and user.merchant_id:
            channel = f"merchant:{user.merchant_id}"
        elif user is not None and user.role == "consumer":
            cust = db.query(SnCustomer).filter(SnCustomer.user_id == user.id).first()
            channel = f"customer:{cust.id}" if cust else None
    finally:
        db.close()
    if channel is None:
        await websocket.close(code=4403)
        return
    await websocket.accept()
    loop, queue = asyncio.get_running_loop(), asyncio.Queue()
    realtime.subscribe(channel, loop, queue)
    try:
        await websocket.send_json({"event": "subscribed", "channel": channel})
        while True:
            msg = await queue.get()
            await websocket.send_json(msg)
    except WebSocketDisconnect:
        pass
    finally:
        realtime.unsubscribe(channel, loop, queue)
