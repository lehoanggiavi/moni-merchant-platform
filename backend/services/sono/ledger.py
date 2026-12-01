"""Sổ cái chỉ ghi thêm: chuỗi băm, bộ chuyển trạng thái thuần, bảng chiếu và kiểm tra.

Nguyên tắc: mọi thay đổi về nợ đi qua `append_event`. Hàm này
  1. khóa cuốn sổ (relationship) để chuỗi băm không bị rẽ nhánh,
  2. áp sự kiện vào `reduce` (hàm thuần; chuyển sai trạng thái thì ném lỗi),
  3. ghi sự kiện kèm hash, cập nhật bảng chiếu `sn_debts`,
  4. đẩy sự kiện realtime tới cả hai phía.
`verify_relationship` tính lại chuỗi băm và phát lại toàn bộ sự kiện để so với bảng chiếu.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import event as sa_event
from sqlalchemy.orm import Session

from backend.models.sono import SnDebt, SnDebtEvent, SnRelationship

from . import clock, realtime

GENESIS_HASH = "0" * 64
FIELD_SEP = "\x1f"

OPEN_STATES = {"one_sided", "pending_confirm", "disputed", "confirmed_locked", "partially_paid"}
COLLECTIBLE_STATES = {"confirmed_locked", "partially_paid"}  # chỉ hai trạng thái này được nhắc/gộp vào QR
TERMINAL_STATES = {"settled", "forgiven"}

# Sự kiện cấp sổ (debt_id = None), không đổi trạng thái dòng nợ nào.
RELATIONSHIP_EVENTS = {"relationship.created", "relationship.linked", "relationship.revoked", "consent.granted", "consent.revoked"}

# Bảng chuyển trạng thái: loại sự kiện -> các trạng thái được phép áp dụng.
ALLOWED_FROM: Dict[str, set] = {
    "debt.created": {None},
    "debt.sent_for_confirm": {"one_sided"},
    "debt.marked_one_sided": {"pending_confirm", "disputed"},
    "debt.confirmed": {"pending_confirm"},
    "debt.disputed": {"pending_confirm"},
    "debt.amended": OPEN_STATES,
    "payment.applied": COLLECTIBLE_STATES,
    "cash.received": OPEN_STATES,
    "debt.snoozed": COLLECTIBLE_STATES,
    "reminder.sent": COLLECTIBLE_STATES,
    "debt.forgiven": OPEN_STATES,
}


class TransitionError(ValueError):
    """Chuyển trạng thái không hợp lệ (API trả 409)."""


@dataclass
class DebtState:
    id: int
    status: Optional[str] = None
    amount: int = 0
    paid: int = 0
    items: List[Dict[str, Any]] = field(default_factory=list)
    note: str = ""
    due_date: Optional[str] = None
    snoozed_until: Optional[str] = None
    last_reminded_at: Optional[str] = None
    dispute_reason: str = ""
    dispute_proposed_amount: Optional[int] = None
    created_at: str = ""
    confirmed_at: Optional[str] = None
    settled_at: Optional[str] = None

    @property
    def balance(self) -> int:
        return self.amount - self.paid

    def comparable(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "amount": self.amount,
            "paid": self.paid,
            "items": self.items,
            "note": self.note,
            "due_date": self.due_date,
            "snoozed_until": self.snoozed_until,
            "dispute_reason": self.dispute_reason,
            "dispute_proposed_amount": self.dispute_proposed_amount,
            "confirmed_at": self.confirmed_at,
            "settled_at": self.settled_at,
        }


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def compute_hash(prev_hash: str, relationship_id: int, seq: int, debt_id: Optional[int],
                 type_: str, payload: str, actor: str, created_at: str) -> str:
    parts = [prev_hash, str(relationship_id), str(seq), "" if debt_id is None else str(debt_id),
             type_, payload, actor, created_at]
    return hashlib.sha256(FIELD_SEP.join(parts).encode("utf-8")).hexdigest()


def match_code(hash_hex: str) -> str:
    """Mã khớp sổ hiện trên cả hai màn hình."""
    return hash_hex[:6].upper()


def reduce(state: DebtState, type_: str, payload: Dict[str, Any], created_at: str) -> DebtState:
    """Hàm thuần: áp một sự kiện lên trạng thái dòng nợ. Sai luật thì ném TransitionError."""
    allowed = ALLOWED_FROM.get(type_)
    if allowed is None:
        raise TransitionError(f"Loại sự kiện không hỗ trợ: {type_}")
    if state.status not in allowed:
        raise TransitionError(f"Không thể '{type_}' khi dòng nợ đang ở trạng thái '{state.status}'.")

    s = DebtState(**{**state.__dict__, "items": list(state.items)})
    if type_ == "debt.created":
        amount = int(payload["amount"])
        if amount <= 0:
            raise TransitionError("Số tiền nợ phải lớn hơn 0.")
        s.amount, s.items = amount, list(payload.get("items", []))
        s.note, s.due_date = payload.get("note", ""), payload.get("due_date")
        s.created_at = created_at
        s.status = "pending_confirm" if payload.get("linked") else "one_sided"
    elif type_ == "debt.sent_for_confirm":
        s.status = "pending_confirm"
    elif type_ == "debt.marked_one_sided":
        s.status = "one_sided"
    elif type_ == "debt.confirmed":
        s.status = "partially_paid" if s.paid > 0 else "confirmed_locked"
        s.confirmed_at = created_at
        s.dispute_reason, s.dispute_proposed_amount = "", None
    elif type_ == "debt.disputed":
        s.status = "disputed"
        s.dispute_reason = payload.get("reason", "")
        s.dispute_proposed_amount = payload.get("proposed_amount")
    elif type_ == "debt.amended":
        amount = int(payload["amount"])
        if amount < s.paid or amount <= 0:
            raise TransitionError("Số tiền sửa không được nhỏ hơn số đã trả và phải lớn hơn 0.")
        s.amount = amount
        if "items" in payload:
            s.items = list(payload["items"])
        if "note" in payload:
            s.note = payload["note"]
        # Mọi sửa đổi đều phải được khách xác nhận lại.
        s.status = "pending_confirm" if payload.get("linked") else "one_sided"
        s.confirmed_at = None
    elif type_ in ("payment.applied", "cash.received"):
        amount = int(payload["amount"])
        if amount <= 0 or amount > s.balance:
            raise TransitionError(f"Số tiền trả {amount} không hợp lệ (còn nợ {s.balance}).")
        s.paid += amount
        if s.balance == 0:
            s.status, s.settled_at = "settled", created_at
        elif s.status in COLLECTIBLE_STATES:
            s.status = "partially_paid"
        # cash.received trên dòng chưa xác nhận: giữ nguyên trạng thái, chỉ giảm số dư.
    elif type_ == "debt.snoozed":
        s.snoozed_until = payload["until"]
    elif type_ == "reminder.sent":
        s.last_reminded_at = created_at
    elif type_ == "debt.forgiven":
        s.status, s.settled_at = "forgiven", created_at
    return s


def _apply_projection(row: SnDebt, s: DebtState) -> None:
    row.status, row.amount, row.paid = s.status, s.amount, s.paid
    row.items = canonical_json(s.items)
    row.note, row.due_date = s.note, s.due_date
    row.snoozed_until, row.last_reminded_at = s.snoozed_until, s.last_reminded_at
    row.dispute_reason, row.dispute_proposed_amount = s.dispute_reason, s.dispute_proposed_amount
    row.created_at, row.confirmed_at, row.settled_at = s.created_at, s.confirmed_at, s.settled_at


def state_from_row(row: SnDebt) -> DebtState:
    return DebtState(
        id=row.id, status=row.status, amount=row.amount, paid=row.paid, items=json.loads(row.items),
        note=row.note, due_date=row.due_date, snoozed_until=row.snoozed_until,
        last_reminded_at=row.last_reminded_at, dispute_reason=row.dispute_reason,
        dispute_proposed_amount=row.dispute_proposed_amount,
        created_at=row.created_at, confirmed_at=row.confirmed_at, settled_at=row.settled_at,
    )


def lock_relationship(db: Session, relationship_id: int) -> SnRelationship:
    rel = db.query(SnRelationship).filter(SnRelationship.id == relationship_id).with_for_update().one()
    return rel


def _channels(rel: SnRelationship) -> List[str]:
    chans = [f"merchant:{rel.merchant_id}"]
    if rel.customer_id is not None and rel.status == "linked":
        chans.append(f"customer:{rel.customer_id}")
    return chans


def append_event(db: Session, rel: SnRelationship, type_: str, payload: Dict[str, Any], actor: str,
                 debt: Optional[SnDebt] = None) -> SnDebtEvent:
    """Ghi một sự kiện vào sổ. Không commit; người gọi commit cả giao dịch."""
    created_at = clock.now_iso()
    debt_id: Optional[int] = None
    if type_ not in RELATIONSHIP_EVENTS:
        if debt is None:
            raise ValueError("Sự kiện dòng nợ cần debt")
        if debt.id is None:
            db.flush()
        debt_id = debt.id
        current = state_from_row(debt) if type_ != "debt.created" else DebtState(id=debt.id)
        new_state = reduce(current, type_, payload, created_at)
        _apply_projection(debt, new_state)

    payload_str = canonical_json(payload)
    seq = rel.head_seq + 1
    h = compute_hash(rel.head_hash, rel.id, seq, debt_id, type_, payload_str, actor, created_at)
    ev = SnDebtEvent(relationship_id=rel.id, seq=seq, debt_id=debt_id, type=type_, payload=payload_str,
                     actor=actor, created_at=created_at, prev_hash=rel.head_hash, hash=h)
    db.add(ev)
    rel.head_seq, rel.head_hash = seq, h
    if debt is not None and type_ == "debt.created":
        debt.fingerprint = hashlib.sha256(
            f"{rel.id}|{debt.amount}|{debt.items}|{created_at[:10]}".encode("utf-8")).hexdigest()
    db.flush()

    message = {
        "event": type_, "relationship_id": rel.id, "debt_id": debt_id, "seq": seq,
        "match_code": match_code(h), "status": debt.status if debt is not None else None,
        "balance": (debt.amount - debt.paid) if debt is not None else None,
    }
    # Chỉ đẩy realtime SAU khi commit thành công (xem _flush_outbox).
    outbox = db.info.setdefault("sono_outbox", [])
    for ch in _channels(rel):
        outbox.append((ch, message))
    return ev


@sa_event.listens_for(Session, "after_commit")
def _flush_outbox(session: Session) -> None:
    for ch, msg in session.info.pop("sono_outbox", []):
        realtime.notify(ch, msg)


@sa_event.listens_for(Session, "after_rollback")
def _drop_outbox(session: Session) -> None:
    session.info.pop("sono_outbox", None)


def create_relationship(db: Session, merchant_id: str, alias: str, actor: str) -> SnRelationship:
    rel = SnRelationship(merchant_id=merchant_id, merchant_alias=alias.strip(), status="unlinked",
                         head_hash=GENESIS_HASH, head_seq=0)
    db.add(rel)
    db.flush()
    append_event(db, rel, "relationship.created", {"alias": rel.merchant_alias}, actor)
    return rel


def create_debt(db: Session, rel: SnRelationship, amount: int, items: Iterable[Dict[str, Any]], note: str,
                due_date: Optional[str], actor: str, source: Optional[Dict[str, Any]] = None) -> SnDebt:
    debt = SnDebt(relationship_id=rel.id, amount=amount, status="draft", created_at=clock.now_iso())
    db.add(debt)
    db.flush()
    payload: Dict[str, Any] = {"amount": int(amount), "items": list(items), "note": note,
                               "due_date": due_date, "linked": rel.status == "linked"}
    if source:
        payload["source"] = source
    append_event(db, rel, "debt.created", payload, actor, debt)
    return debt


@dataclass
class VerifyResult:
    ok: bool
    events: int
    head_hash: str
    match_code: str
    problems: List[str]


def verify_relationship(db: Session, relationship_id: int) -> VerifyResult:
    """Tính lại chuỗi băm và phát lại sự kiện, so với bảng chiếu và đầu sổ."""
    rel = db.query(SnRelationship).filter(SnRelationship.id == relationship_id).one()
    events = (db.query(SnDebtEvent).filter(SnDebtEvent.relationship_id == relationship_id)
              .order_by(SnDebtEvent.seq).all())
    problems: List[str] = []
    prev = GENESIS_HASH
    states: Dict[int, DebtState] = {}
    for i, ev in enumerate(events, start=1):
        if ev.seq != i:
            problems.append(f"Thiếu hoặc lặp sự kiện ở vị trí {i} (seq={ev.seq}).")
        if ev.prev_hash != prev:
            problems.append(f"Sự kiện #{ev.seq}: prev_hash không khớp hash của sự kiện trước.")
        expected = compute_hash(prev, ev.relationship_id, ev.seq, ev.debt_id, ev.type, ev.payload,
                                ev.actor, ev.created_at)
        if expected != ev.hash:
            problems.append(f"Sự kiện #{ev.seq} ({ev.type}): nội dung đã bị sửa sau khi ghi.")
        prev = ev.hash
        if ev.debt_id is not None:
            try:
                cur = states.get(ev.debt_id, DebtState(id=ev.debt_id))
                states[ev.debt_id] = reduce(cur, ev.type, json.loads(ev.payload), ev.created_at)
            except (TransitionError, KeyError, ValueError) as exc:
                problems.append(f"Sự kiện #{ev.seq}: phát lại thất bại ({exc}).")
    if rel.head_hash != prev or rel.head_seq != len(events):
        problems.append("Đầu sổ không khớp sự kiện cuối cùng (có sự kiện bị xóa hoặc chèn).")

    rows = {d.id: d for d in db.query(SnDebt).filter(SnDebt.relationship_id == relationship_id).all()}
    for debt_id in set(rows) | set(states):
        row, st = rows.get(debt_id), states.get(debt_id)
        if row is None or st is None:
            problems.append(f"Dòng nợ #{debt_id} có ở một phía nhưng không có ở phía kia.")
            continue
        if state_from_row(row).comparable() != st.comparable():
            problems.append(f"Dòng nợ #{debt_id}: bảng chiếu khác kết quả phát lại sự kiện.")
    return VerifyResult(ok=not problems, events=len(events), head_hash=prev, match_code=match_code(prev),
                        problems=problems)
