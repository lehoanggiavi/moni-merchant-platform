"""Authentication & self-registration endpoints (fully implemented in scaffold)."""
from __future__ import annotations

import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.models.entities import Merchant, User
from backend.schemas.common import LoginRequest, RegisterRequest, TokenResponse, UserProfile
from backend.services.audit_service import write_audit_log

router = APIRouter(prefix="/auth", tags=["1. Auth & RBAC (Ready)"])


def _slugify_merchant_id(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    base = (cleaned or "shop")[:24]
    return f"{base}_{secrets.token_hex(2)}"


def _build_profile(db: Session, user: User) -> UserProfile:
    merchant_name = None
    if user.merchant_id:
        m = db.query(Merchant).filter(Merchant.id == user.merchant_id).first()
        if m:
            merchant_name = m.name
    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        merchant_id=user.merchant_id,
        merchant_name=merchant_name,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_merchant_owner(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email_norm = payload.email.strip().lower()
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email này đã được đăng ký.")

    merchant_id = _slugify_merchant_id(payload.merchant_name)
    merchant = Merchant(
        id=merchant_id,
        name=payload.merchant_name.strip(),
        owner_name=payload.full_name.strip(),
        industry=payload.industry.strip() or "ban_le",
        city=payload.city.strip() or "TP.HCM",
    )
    db.add(merchant)
    db.flush()

    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="owner",
        merchant_id=merchant_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=merchant_id,
        action="REGISTER_OWNER",
        resource="/api/v1/auth/register",
        status_code=201,
        detail=f"Đăng ký mới hộ kinh doanh {merchant.name}",
    )

    token = create_access_token(subject=user.email, role=user.role, merchant_id=user.merchant_id)
    return TokenResponse(access_token=token, user=_build_profile(db, user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email_norm = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email_norm, User.is_active.is_(True)).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        write_audit_log(
            db,
            actor_email=email_norm,
            actor_role="anonymous",
            action="LOGIN_FAILED",
            resource="/api/v1/auth/login",
            status_code=401,
            detail="Sai email hoặc mật khẩu",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không chính xác.",
        )

    write_audit_log(
        db,
        actor_email=user.email,
        actor_role=user.role,
        merchant_id=user.merchant_id,
        action="LOGIN_SUCCESS",
        resource="/api/v1/auth/login",
        status_code=200,
        detail="Đăng nhập thành công",
    )
    token = create_access_token(subject=user.email, role=user.role, merchant_id=user.merchant_id)
    return TokenResponse(access_token=token, user=_build_profile(db, user))


@router.get("/me", response_model=UserProfile)
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserProfile:
    return _build_profile(db, current_user)
