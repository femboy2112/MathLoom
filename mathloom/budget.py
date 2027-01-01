"""Cooperative limits for a workbench request, isolated from library callers."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from fractions import Fraction
from threading import Event
from time import monotonic

from .sorts import Trace


class ResourceLimit(RuntimeError):
    """The requested execution exceeded its configured resources."""


class RunCancelled(RuntimeError):
    """The caller stopped the requested execution."""


MAX_BITS = 8192
MAX_ITEMS = 4096


@dataclass
class Budget:
    cancel: Event
    deadline: float
    remaining: int


_active = ContextVar("mathloom_budget", default=None)


def checkpoint_items(size):
    """Reject an oversized growing value before allocating its next component."""
    if _active.get() is not None and size > MAX_ITEMS:
        raise ResourceLimit("An intermediate value has too many components.")


@contextmanager
def request_budget(cancel=None, *, seconds=3.0, work=200_000):
    token = _active.set(Budget(cancel if cancel is not None else Event(), monotonic() + seconds, work))
    try:
        checkpoint()
        yield
    finally:
        _active.reset(token)


def checkpoint(value=None, work=1):
    """Charge work and optionally check exact numeric/structural value size."""
    budget = _active.get()
    if budget is None:
        return
    if budget.cancel.is_set():
        raise RunCancelled("Run stopped.")
    budget.remaining -= work
    if budget.remaining < 0 or monotonic() > budget.deadline:
        raise ResourceLimit("Run reached its work or time limit.")

    pending = [value]
    visited = 0
    while pending:
        item = pending.pop()
        visited += 1
        checkpoint_items(visited)
        if type(item) is int and item.bit_length() > MAX_BITS:
            raise ResourceLimit("An exact integer exceeded the bit limit.")
        if isinstance(item, Fraction):
            pending.extend((item.numerator, item.denominator))
        elif isinstance(item, Trace):
            pending.extend((item.states, item.carries))
        elif isinstance(item, (tuple, list, dict)):
            checkpoint_items(len(item))
            pending.extend(item.values() if isinstance(item, dict) else item)

    budget.remaining -= visited - 1
    if budget.remaining < 0:
        raise ResourceLimit("Run reached its work limit.")
