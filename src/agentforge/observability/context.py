"""Context-local metadata shared by observability instrumentation."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar


_current_run_id: ContextVar[str | None] = ContextVar("agentforge_run_id", default=None)


def get_current_run_id() -> str | None:
    """Return the run identifier active in this execution context."""
    return _current_run_id.get()


@contextmanager
def trace_run(run_id: str) -> Iterator[None]:
    """Associate all nested instrumentation with one agent run."""
    token = _current_run_id.set(run_id)
    try:
        yield
    finally:
        _current_run_id.reset(token)
