"""Let a termination request run the same cleanup as Ctrl-C.

SIGTERM (`kill`, `timeout`, a CI or service stop) and SIGHUP (a closed terminal)
end Python at once by default. No `finally` block runs then, and an engine worker
in its own session keeps running without its supervisor.
"""

from __future__ import annotations

import _thread
import signal
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from types import FrameType

TERMINATION_SIGNALS = frozenset({signal.SIGTERM, signal.SIGHUP})
INTERRUPTIONS = TERMINATION_SIGNALS | {signal.SIGINT}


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
    report_dropped = sys.unraisablehook

    def request(number: int, _frame: FrameType | None) -> None:
        for item in owned:
            signal.signal(item, signal.SIG_IGN)
        raise TerminationRequested(number)

    def dropped(details: sys.UnraisableHookArgs) -> None:
        """Python drops what is raised inside a finalizer; ask again when that has ended."""
        if not isinstance(details.exc_value, TerminationRequested):
            report_dropped(details)
            return
        for item in owned:
            signal.signal(item, request)
        # Not a threading.Thread: the interrupted code may hold a lock of that module.
        _thread.start_new_thread(_ask_again, (threading.get_ident(), details.exc_value.number))

    stopped: int | None = None
    try:
        sys.unraisablehook = dropped
        for item in owned:
            signal.signal(item, request)
        yield
    except TerminationRequested as error:
        stopped = error.number
        raise
    finally:
        for item in owned:
            signal.signal(item, signal.SIG_DFL)
        sys.unraisablehook = report_dropped
        if stopped is not None:
            signal.raise_signal(stopped)


def _ask_again(thread: int, number: int) -> None:
    time.sleep(0.01)
    signal.pthread_kill(thread, number)


def end_by_interrupt() -> None:
    """End this process by Ctrl-C itself, as its shell expects, but without a traceback.

    An interruption that something else handles or ignores is left alone.
    """
    if signal.getsignal(signal.SIGINT) is signal.default_int_handler:
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        signal.raise_signal(signal.SIGINT)


@contextmanager
def uninterrupted() -> Iterator[None]:
    """Let a short, bounded step finish before Ctrl-C or a termination request takes effect.

    An exception raised inside `Popen`, for example, loses the only handle of a process
    that already runs. That process does not inherit the delay, unlike a signal mask.
    """
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    waiting: list[int] = []

    def remember(number: int, _frame: FrameType | None) -> None:
        waiting.append(number)

    replaced = {}
    try:
        for item in INTERRUPTIONS:
            handler = signal.getsignal(item)
            if handler is not None and handler is not signal.SIG_IGN:
                replaced[item] = handler
                signal.signal(item, remember)
        yield
    finally:
        # A second request must not end this loop and leave a handler behind.
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, INTERRUPTIONS)
        for item, handler in replaced.items():
            signal.signal(item, handler)
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        if waiting:
            signal.raise_signal(waiting[0])
