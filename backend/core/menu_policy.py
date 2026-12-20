"""Policies for choosing the active menu when the schedule is not clear-cut.

Kept in one small file on purpose: each rule is one function, so changing a product
decision later (for example "overlap -> ask the diner") touches only this module.
Pure functions, no I/O.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, TypeVar


class _Ranked(Protocol):
    sort_order: int
    id: str


M = TypeVar("M", bound=_Ranked)


def pick_among_overlapping(candidates: Sequence[M]) -> M:
    """Several rotation menus match right now: the lowest sort_order wins.

    The owner editor warns about overlaps; ties on sort_order fall back to id so the
    choice is always stable.
    """
    return min(candidates, key=lambda m: (m.sort_order, m.id))


def pick_on_gap(default: M | None) -> M | None:
    """No rotation menu matches right now: show the default menu."""
    return default


def pick_when_empty(chosen: M, default: M | None) -> M:
    """The chosen menu has nothing to show (no visible items): fall back to the default."""
    return default if default is not None else chosen
