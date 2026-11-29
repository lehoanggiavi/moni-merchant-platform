"""Immutable audit trail writer for sensitive actions & authentication events."""
from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from backend.models.entities import AuditLog


def write_audit_log(
    db: Session,
    actor_email: str,
    actor_role: str,
    action: str,
    resource: str,
    status_code: int,
    merchant_id: Optional[str] = None,
    detail: str = "",
) -> None:
    rec = AuditLog(
        actor_email=actor_email,
        actor_role=actor_role,
        merchant_id=merchant_id,
        action=action,
        resource=resource,
        status_code=status_code,
        detail=detail,
    )
    db.add(rec)
    db.commit()
