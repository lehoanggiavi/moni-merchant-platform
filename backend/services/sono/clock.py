"""Đồng hồ dùng chung, test có thể ghi đè bằng `set_now`."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Optional

_override: Optional[Callable[[], datetime]] = None


def now() -> datetime:
    return _override() if _override else datetime.now(timezone.utc)


def now_iso() -> str:
    return now().isoformat(timespec="microseconds")


def today_iso() -> str:
    return now().date().isoformat()


def set_now(fn: Optional[Callable[[], datetime]]) -> None:
    global _override
    _override = fn
