"""Production 10-table SQLAlchemy 2.0 schema for Moni Merchant Platform."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Merchant(Base):
    __tablename__ = "merchants"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    owner_name: Mapped[str] = mapped_column(String(120), nullable=False)
    industry: Mapped[str] = mapped_column(String(32), default="ban_le", nullable=False)
    city: Mapped[str] = mapped_column(String(120), default="TP.HCM", nullable=False)
    wallet_balance: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    ttt_balance: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    ttt_apy: Mapped[float] = mapped_column(Float, default=0.045, nullable=False)
    base_credit_limit: Mapped[float] = mapped_column(Float, default=50_000_000.0, nullable=False)
    transparency_score: Mapped[float] = mapped_column(Float, default=80.0, nullable=False)
    refund_lock: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    momo_qr_ratio: Mapped[float] = mapped_column(Float, default=0.65, nullable=False)
    avg_daily_revenue: Mapped[float] = mapped_column(Float, default=2_500_000.0, nullable=False)
    monthly_fixed_cost: Mapped[float] = mapped_column(Float, default=18_000_000.0, nullable=False)
    escrow_deposit_balance: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cod_pending_balance: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(180), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False)  # owner | staff | consumer | admin
    merchant_id: Mapped[Optional[str]] = mapped_column(ForeignKey("merchants.id"), nullable=True)
    personal_balance: Mapped[float] = mapped_column(Float, default=15_000_000.0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    entry_date: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    entry_time: Mapped[str] = mapped_column(String(8), default="10:00", nullable=False)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)  # in | out
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    counterparty: Mapped[str] = mapped_column(String(180), nullable=False)
    account_number: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    account_holder: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    flow_type: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(48), default="general", nullable=False)
    shift_name: Mapped[str] = mapped_column(String(48), default="Ca ngày", nullable=False)
    device_id: Mapped[str] = mapped_column(String(64), default="POS_CHINH_01", nullable=False)
    is_refund: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    original_entry_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    invoice_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    refund_reason: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    tax_doc_status: Mapped[str] = mapped_column(String(32), default="ready", nullable=False)
    needs_confirm: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_verified_vendor: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class SupplierInvoice(Base):
    __tablename__ = "supplier_invoices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    supplier_name: Mapped[str] = mapped_column(String(180), nullable=False)
    invoice_code: Mapped[str] = mapped_column(String(64), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    due_date: Mapped[str] = mapped_column(String(16), nullable=False)
    account_number: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    account_holder: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    bank_name: Mapped[str] = mapped_column(String(80), default="MoMo / VietQR", nullable=False)
    expense_group: Mapped[str] = mapped_column(String(48), default="moi_si", nullable=False)
    billing_period: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    paid_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    disputed_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tax_doc_status: Mapped[str] = mapped_column(String(32), default="pending_doc", nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    paid_date: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    payment_method: Mapped[str] = mapped_column(String(32), default="wallet", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class TttTransfer(Base):
    __tablename__ = "ttt_transfers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    action_date: Mapped[str] = mapped_column(String(16), nullable=False)
    direction: Mapped[str] = mapped_column(String(24), nullable=False)  # in_to_ttt | out_to_wallet
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    hold_days: Mapped[int] = mapped_column(Integer, default=14, nullable=False)
    est_yield: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class LearnedSender(Base):
    __tablename__ = "learned_senders"
    __table_args__ = (UniqueConstraint("merchant_id", "sender_name", name="uq_merchant_sender"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), nullable=False)
    sender_name: Mapped[str] = mapped_column(String(180), nullable=False)
    flow_type: Mapped[str] = mapped_column(String(32), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False)


class TaxFiling(Base):
    __tablename__ = "tax_filings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    period: Mapped[str] = mapped_column(String(32), nullable=False)
    form_code: Mapped[str] = mapped_column(String(32), nullable=False)
    declared_revenue: Mapped[float] = mapped_column(Float, nullable=False)
    vat_amount: Mapped[float] = mapped_column(Float, nullable=False)
    pit_amount: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    saved_at: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)


class RedLabelCandidate(Base):
    __tablename__ = "red_label_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    account_holder: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    impersonated_supplier: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    reported_merchant_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_email: Mapped[str] = mapped_column(String(180), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(24), nullable=False)
    merchant_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource: Mapped[str] = mapped_column(String(120), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (UniqueConstraint("idempotency_key", "scope", name="uq_idem_key_scope"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    scope: Mapped[str] = mapped_column(String(64), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CustomerDebt(Base):
    """Customer credit-tab ledger (mainly for Retail / Grocery shops selling on tab)."""

    __tablename__ = "customer_debts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    customer_name: Mapped[str] = mapped_column(String(140), nullable=False)
    customer_phone: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    due_date: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="unpaid", nullable=False)  # unpaid | paid
    payment_link_code: Mapped[str] = mapped_column(String(48), default="", nullable=False)
    paid_date: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CustomerDeposit(Base):
    """Itemized customer deposits / prepaid service packages locked in escrow (Service industry)."""

    __tablename__ = "customer_deposits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    customer_name: Mapped[str] = mapped_column(String(140), nullable=False)
    service_name: Mapped[str] = mapped_column(String(180), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    appt_date: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="holding", nullable=False)  # holding | completed | refunded
    settled_date: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CodBatch(Base):
    """Pending COD settlements from e-commerce platforms / couriers (Online COD industry)."""

    __tablename__ = "cod_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    platform_name: Mapped[str] = mapped_column(String(80), nullable=False)
    order_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    gross_amount: Mapped[float] = mapped_column(Float, nullable=False)
    fee_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    net_amount: Mapped[float] = mapped_column(Float, nullable=False)
    expected_date: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)  # pending | settled | returned
    settled_date: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class RiskEvent(Base):
    """Closed-loop Risk & Scam audit log with TreeSHAP / Rule / Text reasons & owner feedback."""

    __tablename__ = "risk_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    scenario: Mapped[str] = mapped_column(String(32), index=True, nullable=False)  # b2b_impersonation | refund_audit | scam_message
    decision: Mapped[str] = mapped_column(String(16), nullable=False)  # ALLOW | CAUTION | HOLD
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    layer_triggered: Mapped[str] = mapped_column(String(24), default="hybrid", nullable=False)  # rule_l1 | ml_l2 | text_l3 | hybrid
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reasons_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    context_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    owner_feedback: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)  # pending | confirmed_fraud | false_positive | resolved
    created_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class MoniConversation(Base):
    """Persistent multi-turn conversation thread for the Moni AI owner assistant."""

    __tablename__ = "moni_conversations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: uuid.uuid4().hex)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), default="Trợ lý Moni", nullable=False)
    focus_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class MoniMessage(Base):
    """Individual user/assistant message inside a MoniConversation."""

    __tablename__ = "moni_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("moni_conversations.id"), index=True, nullable=False)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tool_trace_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    sources_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    suggested_prompts_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    mode: Mapped[str] = mapped_column(String(32), default="deterministic_fallback", nullable=False)
    model: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class MoniActionDraft(Base):
    """Pending or completed action draft created by Moni AI requiring explicit owner confirmation."""

    __tablename__ = "moni_action_drafts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: uuid.uuid4().hex)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("moni_conversations.id"), index=True, nullable=False)
    merchant_id: Mapped[str] = mapped_column(ForeignKey("merchants.id"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)  # ttt_sweep | apply_cfo_plan | resolve_risk_event | quick_cash
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending_confirm", index=True, nullable=False)
    result_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
