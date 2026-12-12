"""In-process cache of the diner menu, validated by a version stamp from the DB.

The full diner menu takes two heavy PostgREST calls (a deep embed plus modifiers).
DB triggers (migration 20260612130000_menu_version_triggers) move
``restaurants.updated_at`` / ``menus.updated_at`` whenever anything shown on the menu
changes, so one light query for those stamps tells us whether a cached copy is current.

Until that migration has run, ``menu_version_triggers_installed()`` does not exist and
the cache stays off: every request reads the menu from the DB, exactly as before.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Callable

from models.schemas import MenuPayload

MenuVersion = tuple[str, ...]

_MAX_ENTRIES = 256
_RECHECK_TRIGGERS_SECONDS = 300.0


class MenuCache:
    def __init__(
        self,
        max_entries: int = _MAX_ENTRIES,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._entries: OrderedDict[str, tuple[MenuVersion, MenuPayload]] = OrderedDict()
        self._max = max_entries
        self._clock = clock
        self._lock = threading.Lock()
        self._enabled: bool | None = None
        self._enabled_checked_at = 0.0
        self.hits = 0
        self.misses = 0

    # -- enablement -----------------------------------------------------------
    def needs_enablement_check(self) -> bool:
        if self._enabled:
            return False
        if self._enabled is None:
            return True
        return self._clock() - self._enabled_checked_at >= _RECHECK_TRIGGERS_SECONDS

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self._enabled_checked_at = self._clock()
        if not enabled:
            self.clear()

    @property
    def enabled(self) -> bool:
        return bool(self._enabled)

    # -- entries ----------------------------------------------------------------
    def get(self, slug: str, version: MenuVersion) -> MenuPayload | None:
        key = slug.lower()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry[0] != version:
                self.misses += 1
                return None
            self._entries.move_to_end(key)
            self.hits += 1
            return entry[1]

    def put(self, slug: str, version: MenuVersion, payload: MenuPayload) -> None:
        key = slug.lower()
        with self._lock:
            self._entries[key] = (version, payload)
            self._entries.move_to_end(key)
            while len(self._entries) > self._max:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)


menu_cache = MenuCache()
