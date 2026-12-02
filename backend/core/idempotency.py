"""Idempotency-Key helper to prevent duplicate financial state transitions."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from backend.models.entities import IdempotencyRecord


def lookup_idempotent_response(db: Session, key: str, scope: str) -> Optional[Dict[str, Any]]:
    if not key:
        return None
    rec = (
        db.query(IdempotencyRecord)
        .filter(IdempotencyRecord.idempotency_key == key, IdempotencyRecord.scope == scope)
        .first()
    )
    if rec is None:
        return None
    return {
        "status_code": rec.status_code,
        "body": json.loads(rec.response_json),
    }


def reserve_idempotent_key(
    db: Session,
    key: str,
    scope: str,
    status_code: int = 200,
) -> Optional[IdempotencyRecord]:
    """Reserve an idempotency key inside the caller's open transaction via flush()."""
    if not key:
        return None
    rec = IdempotencyRecord(
        idempotency_key=key,
        scope=scope,
        status_code=status_code,
        response_json="{}",
        created_at=datetime.now(timezone.utc),
    )
    db.add(rec)
    db.flush()
    return rec


def save_idempotent_response(
    db: Session,
    key: str,
    scope: str,
    status_code: int,
    body: Dict[str, Any],
    commit: bool = True,
) -> None:
    if not key:
        return
    rec = (
        db.query(IdempotencyRecord)
        .filter(IdempotencyRecord.idempotency_key == key, IdempotencyRecord.scope == scope)
        .first()
    )
    payload_json = json.dumps(body, ensure_ascii=False)
    if rec is not None:
        rec.status_code = status_code
        rec.response_json = payload_json
    else:
        rec = IdempotencyRecord(
            idempotency_key=key,
            scope=scope,
            status_code=status_code,
            response_json=payload_json,
            created_at=datetime.now(timezone.utc),
        )
        db.add(rec)
    if commit:
        db.commit()
    else:
        db.flush()
