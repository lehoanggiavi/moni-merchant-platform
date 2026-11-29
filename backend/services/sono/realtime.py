"""Pub/sub trong tiến trình cho WebSocket.

Chỉ đúng khi chạy một worker (uvicorn mặc định). Nhiều worker thì cần Redis/Postgres NOTIFY.
"""
from __future__ import annotations

import asyncio
import threading
from typing import Any, Dict, List, Set, Tuple

_lock = threading.Lock()
_subscribers: Dict[str, Set[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}
# Bộ đệm cho test và debug: các sự kiện gần nhất.
recent: List[Dict[str, Any]] = []


def subscribe(channel: str, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue) -> None:
    with _lock:
        _subscribers.setdefault(channel, set()).add((loop, queue))


def unsubscribe(channel: str, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue) -> None:
    with _lock:
        _subscribers.get(channel, set()).discard((loop, queue))


def notify(channel: str, message: Dict[str, Any]) -> None:
    """Gọi được từ code đồng bộ (threadpool) lẫn async."""
    envelope = {"channel": channel, **message}
    with _lock:
        recent.append(envelope)
        del recent[:-200]
        targets = list(_subscribers.get(channel, ()))
    for loop, queue in targets:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, envelope)
        except RuntimeError:  # loop đã đóng
            pass
