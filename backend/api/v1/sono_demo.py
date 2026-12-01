"""Phiên demo riêng cho giám khảo + thu câu nói cho bộ đo.

- POST /sono/demo/sessions: tạo quán + nhân viên + 3 khách mới, seed theo ngày hiện tại, trả token từng vai.
  Mỗi phiên tách biệt hoàn toàn nên giám khảo không phá dữ liệu của nhau. Tắt bằng SONO_DEMO_SESSIONS=0.
- POST /sono/samples, GET /sono/samples/export: thu câu nói ở thực địa (chỉ câu chữ, không âm thanh).
  Bảo vệ bằng mã thu SONO_COLLECT_KEY (đặt trong .env, đưa cho người đi thực địa).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.database import get_db
from backend.core.security import create_access_token
from backend.models.entities import User
from backend.models.sono import SnDemoSession, SnUtteranceSample
from backend.services.sono import clock
from backend.services.sono.seed import seed_shop

router = APIRouter(prefix="/sono", tags=["Demo & thu câu nói"])

SESSIONS_PER_HOUR = int(os.environ.get("SONO_DEMO_SESSIONS_PER_HOUR", "10"))  # nâng lên khi chấm chung kết (chung Wi-Fi)
SAMPLE_CONSENT = {
    "version": "sample-v1",
    "text": ("Tôi đồng ý cho nhóm lưu câu chữ (không lưu giọng nói) mà tôi vừa nói, kèm vùng giọng, "
             "để đo độ chính xác của sản phẩm trong cuộc thi MoMo Tech Contest 2026. Không ghi tên thật."),
}


def _client_key(request: Request) -> str:
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or
          (request.client.host if request.client else ""))
    return hashlib.sha256(f"{get_settings().jwt_secret_key}|{ip}".encode()).hexdigest()


@router.post("/demo/sessions")
def create_demo_session(request: Request, db: Session = Depends(get_db)):
    if os.environ.get("SONO_DEMO_SESSIONS", "1") == "0":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Phiên demo đang tắt.")
    key = _client_key(request)
    since = (clock.now() - timedelta(hours=1)).isoformat()
    recent = db.query(SnDemoSession).filter(SnDemoSession.client_key == key, SnDemoSession.created_at >= since).count()
    if recent >= SESSIONS_PER_HOUR:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Tạo quá nhiều phiên demo, thử lại sau ít phút.")
    sid = secrets.token_hex(4)
    emails = {role: f"{role}.{sid}@demo.moni" for role in ("owner", "staff", "hoa", "tuan", "lan")}
    password = secrets.token_urlsafe(9)
    merchant_id = f"demo_{sid}"
    ids = seed_shop(db, merchant_id, suffix=sid.upper(), emails=emails, password=password)
    db.add(SnDemoSession(id=sid, merchant_id=merchant_id, accounts=json.dumps(emails),
                         customer_user_ids=json.dumps([ids["hoa"], ids["tuan"], ids["lan"]]),
                         client_key=key, created_at=clock.now_iso()))
    db.commit()
    users = {u.email: u for u in db.query(User).filter(User.email.in_(list(emails.values()))).all()}
    names = {"owner": "Chủ quán", "staff": "Nhân viên quầy", "hoa": "Nguyễn Thị Hoa", "tuan": "Trần Văn Tuấn",
             "lan": "Phạm Thị Lan"}
    accounts = {}
    for role, email in emails.items():
        u = users[email]
        accounts[role] = {"email": email, "label": names[role], "role": u.role,
                          "token": create_access_token(u.email, u.role, u.merchant_id)}
    return {"session_id": sid, "merchant_id": merchant_id, "password": password, "accounts": accounts,
            "created_at": clock.now_iso()}


def demo_session_for_user(db: Session, user_id: int) -> Optional[SnDemoSession]:
    for s in db.query(SnDemoSession).all():
        if user_id in json.loads(s.customer_user_ids):
            return s
    return None


def demo_merchant_ids(db: Session) -> set:
    return {s.merchant_id for s in db.query(SnDemoSession).all()}


# ---------------------------------------------------------------- thu câu nói
class SampleIn(BaseModel):
    batch: str = Field(default="", max_length=40)
    collector: str = Field(default="", max_length=40)
    speaker_code: str = Field(min_length=1, max_length=20)
    region: str = Field(pattern="^(bac|trung|nam)$")
    noisy: bool = False
    kind: str = Field(default="debt", pattern="^(debt|invoice)$")
    heard_text: str = Field(default="", max_length=500)
    true_text: str = Field(min_length=2, max_length=500)
    expected_action: str = Field(default="", pattern="^(|ghi_no|tru_no|xoa_no|hoi)$")
    expected_debtor: str = Field(default="", max_length=120)
    expected_amount: Optional[int] = Field(default=None, ge=0, le=5_000_000_000)
    stt_ms: Optional[int] = Field(default=None, ge=0, le=600_000)
    user_agent: str = Field(default="", max_length=200)
    consent: bool
    consent_version: str
    client_id: str = Field(default="", max_length=40)  # chống gửi trùng khi đồng bộ lại


def _check_key(key: Optional[str]) -> None:
    expected = os.environ.get("SONO_COLLECT_KEY", "")
    if not expected or not key or not hmac.compare_digest(key, expected):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Sai mã thu.")


@router.get("/samples/consent")
def sample_consent():
    return SAMPLE_CONSENT


@router.post("/samples")
def add_sample(body: SampleIn, db: Session = Depends(get_db), x_collect_key: Optional[str] = Header(default=None)):
    _check_key(x_collect_key)
    if not body.consent or body.consent_version != SAMPLE_CONSENT["version"]:
        raise HTTPException(422, "Cần người nói đồng ý theo nội dung hiện hành.")
    batch = body.batch + (f"#{body.client_id}" if body.client_id else "")
    if body.client_id and db.query(SnUtteranceSample).filter(SnUtteranceSample.batch == batch).first():
        return {"ok": True, "duplicate": True}
    s = SnUtteranceSample(batch=batch, collector=body.collector, speaker_code=body.speaker_code, region=body.region,
                          noisy=body.noisy, kind=body.kind, heard_text=body.heard_text, true_text=body.true_text,
                          expected_action=body.expected_action, expected_debtor=body.expected_debtor,
                          expected_amount=body.expected_amount, stt_ms=body.stt_ms, user_agent=body.user_agent,
                          consent_version=body.consent_version, created_at=clock.now_iso())
    db.add(s)
    db.commit()
    return {"ok": True, "id": s.id}


@router.get("/samples/export")
def export_samples(db: Session = Depends(get_db), x_collect_key: Optional[str] = Header(default=None)):
    """Xuất đúng định dạng fixture của scripts/eval_parser.py (text = câu Web Speech nghe được)."""
    _check_key(x_collect_key)
    rows = db.query(SnUtteranceSample).order_by(SnUtteranceSample.id).all()
    return {"_note": "Câu thu ở thực địa. text = Web Speech nghe được; true_text = câu đúng.",
            "cases": [{"text": r.heard_text or r.true_text, "true_text": r.true_text, "kind": r.kind,
                       "path": "stt" if r.heard_text else "typed",  # chỉ 'stt' mới là đường thật của §10
                       "action": r.expected_action or None, "debtor": r.expected_debtor or None,
                       "amount": r.expected_amount, "region": r.region, "noisy": r.noisy,
                       "speaker": r.speaker_code, "stt_ms": r.stt_ms, "created_at": r.created_at} for r in rows]}
