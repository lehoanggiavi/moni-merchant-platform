"""SQLAlchemy 2.0 database engine & session dependency (SQLite dev / PostgreSQL prod)."""
from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    """Declarative base shared by all ORM models."""


def _build_engine(db_url: str | None = None):
    url = db_url or get_settings().database_url
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, future=True, pool_pre_ping=True, connect_args=connect_args)


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def reconfigure_database(db_url: str) -> None:
    """Rebind global engine/sessionmaker (useful for isolated pytest runs)."""
    global engine, SessionLocal
    engine = _build_engine(db_url)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_database() -> None:
    """Create all declared tables and apply safe column additions for existing SQLite DBs."""
    from backend.models import entities  # noqa: F401
    from backend.models import sono  # noqa: F401  (bảng sn_* của Sổ Nợ hai phía)
    from backend.models import accounts  # noqa: F401  (mã mời nhân viên, doanh thu tự khai cho Sổ Thuế)

    Base.metadata.create_all(bind=engine)
    if str(engine.url).startswith("sqlite"):
        inspector = inspect(engine)
        migrations = (
            ("merchants", "escrow_deposit_balance", "FLOAT NOT NULL DEFAULT 0.0"),
            ("merchants", "cod_pending_balance", "FLOAT NOT NULL DEFAULT 0.0"),
            ("supplier_invoices", "expense_group", "VARCHAR(48) NOT NULL DEFAULT 'moi_si'"),
            ("supplier_invoices", "paid_amount", "FLOAT NOT NULL DEFAULT 0.0"),
            ("supplier_invoices", "disputed_amount", "FLOAT NOT NULL DEFAULT 0.0"),
            ("supplier_invoices", "billing_period", "VARCHAR(16) NOT NULL DEFAULT ''"),
            ("supplier_invoices", "tax_doc_status", "VARCHAR(32) NOT NULL DEFAULT 'pending_doc'"),
            ("users", "personal_balance", "FLOAT NOT NULL DEFAULT 15000000.0"),
            ("ledger_entries", "original_entry_id", "INTEGER"),
            ("ledger_entries", "invoice_id", "INTEGER"),
            ("ledger_entries", "refund_reason", "VARCHAR(200) NOT NULL DEFAULT ''"),
            ("ledger_entries", "tax_doc_status", "VARCHAR(32) NOT NULL DEFAULT 'ready'"),
            ("sn_debts", "dispute_proposed_amount", "INTEGER"),
        )
        with engine.begin() as conn:
            for tbl, col, ddl in migrations:
                if inspector.has_table(tbl):
                    existing = {c["name"] for c in inspector.get_columns(tbl)}
                    if col not in existing:
                        conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN {col} {ddl}"))


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
