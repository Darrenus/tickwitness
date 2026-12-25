"""Let a termination request run the same cleanup as Ctrl-C.

SIGTERM (`kill`, `timeout`, a CI or service stop) and SIGHUP (a closed terminal)
end Python at once by default. No `finally` block runs then, and an engine worker
in its own session keeps running without its supervisor.
"""

from __future__ import annotations

import signal
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from types import FrameType

TERMINATION_SIGNALS = frozenset({signal.SIGTERM, signal.SIGHUP})


class TerminationRequested(BaseException):
    """Unwind every `finally` block; not an ordinary, catchable failure."""

    def __init__(self, number: int) -> None:
        self.number = number
        super().__init__(f"Terminated by signal {number}")


@contextmanager
def unwind_on_termination() -> Iterator[None]:
    """Clean up first, then end from the same signal, as the caller expects.

    Only default handlers are replaced: `nohup` and an embedding application keep
    their own choice. A repeated request cannot interrupt a cleanup in progress.
    """
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    owned = [item for item in TERMINATION_SIGNALS if signal.getsignal(item) is signal.SIG_DFL]

    def request(number: int, _frame: FrameType | None) -> None:
        for item in owned:
            signal.signal(item, signal.SIG_IGN)
        raise TerminationRequested(number)

    stopped: int | None = None
    try:
        for item in owned:
            signal.signal(item, request)
        yield
    except TerminationRequested as error:
        stopped = error.number
        raise
    finally:
        for item in owned:
            signal.signal(item, signal.SIG_DFL)
        if stopped is not None:
            signal.raise_signal(stopped)
