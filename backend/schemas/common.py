"""Shared Pydantic v2 schemas for auth, health, module readiness, and skeleton stubs."""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str
    today: str


class ModuleStatusItem(BaseModel):
    module: str
    title: str
    state: str  # ready | skeleton
    allowed_roles: List[str]
    next_endpoints: List[str]
    notes: str


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    merchant_name: str = Field(..., min_length=2, max_length=160)
    industry: str = Field(default="ban_le")
    city: str = Field(default="TP.HCM")


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=1, max_length=128)


class UserProfile(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    merchant_id: Optional[str] = None
    merchant_name: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfile


class StubFeatureResponse(BaseModel):
    module: str
    status: str = "planned"
    message: str
    requested_by_role: str
    merchant_id: Optional[str] = None
