"""Keyed asyncio locks, to make "count, then record" one step.

A quota is checked and then written in separate database calls, so parallel requests could all
pass the check before any of them is written. Holding the lock across both closes that within one
server process, which is how the backend is deployed."""

from __future__ import annotations

import asyncio
import weakref

_locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()


def keyed_lock(key: str) -> asyncio.Lock:
    lock = _locks.get(key)
    if lock is None:
        lock = _locks[key] = asyncio.Lock()
    return lock
