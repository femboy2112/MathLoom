"""Run-local instrumentation shared by the evaluator and its primitives."""

from contextlib import contextmanager
from contextvars import ContextVar

from .budget import checkpoint as enforce_budget


TRACE_CALLS = frozenset({"collatz_trace", "collatz_replay"})
_instrumentation = ContextVar("mathloom_instrumentation", default=(None, None))


def term_source(source, path):
    """Qualify a node with its zero-based argument path."""
    return "/".join((source, *map(str, path)))


@contextmanager
def instrument(*, on_trace_event=None, checkpoint=None):
    token = _instrumentation.set((on_trace_event, checkpoint))
    try:
        yield
    finally:
        _instrumentation.reset(token)


def emit_trace(kind, value, index):
    on_trace_event, _ = _instrumentation.get()
    if on_trace_event is not None:
        on_trace_event(kind, value, index)


def checkpoint(value=None):
    _, check = _instrumentation.get()
    enforce_budget(value)
    if check is not None and check is not enforce_budget:
        check(value)
