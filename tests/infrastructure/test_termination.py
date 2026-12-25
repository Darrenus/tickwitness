"""A terminated command cleans up like an interrupted one, then ends from the same signal."""

import signal
import subprocess
import sys
import threading

import pytest

from tickwitness.infrastructure.termination import unwind_on_termination

PROGRAM = """
import os, signal, subprocess, sys, time
from tickwitness.infrastructure.termination import unwind_on_termination
number = int(sys.argv[1])
with unwind_on_termination():
    try:
        os.kill(os.getpid(), number)
        time.sleep(20)
    finally:
        os.kill(os.getpid(), number)
        print("cleaned", flush=True)
print("continued", flush=True)
"""


def ended(number, *, ignored=False):
    # Set the action explicitly: under nohup, a child would inherit an ignored SIGHUP.
    action = signal.SIG_IGN if ignored else signal.SIG_DFL
    return subprocess.run(
        [sys.executable, "-c", PROGRAM, str(int(number))],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        preexec_fn=lambda: signal.signal(number, action),
    )


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGHUP])
def test_cleanup_runs_once_and_the_signal_stays_the_visible_cause(number):
    done = ended(number)
    assert (done.returncode, done.stdout, done.stderr) == (-number, "cleaned\n", "")


def test_nohup_keeps_running(monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "PROGRAM", PROGRAM.replace("sleep(20)", "sleep(0)"))
    done = ended(signal.SIGHUP, ignored=True)
    assert (done.returncode, done.stdout, done.stderr) == (0, "cleaned\ncontinued\n", "")


def test_handlers_are_restored_and_other_threads_are_left_alone():
    before = [signal.getsignal(item) for item in (signal.SIGTERM, signal.SIGHUP)]
    with unwind_on_termination():
        pass
    seen = []

    def other():
        with unwind_on_termination():
            seen.append(signal.getsignal(signal.SIGTERM))

    thread = threading.Thread(target=other)
    thread.start()
    thread.join(10)
    assert seen == before[:1]
    assert [signal.getsignal(item) for item in (signal.SIGTERM, signal.SIGHUP)] == before


def test_an_application_handler_is_not_replaced():
    def own(_number, _frame):
        raise AssertionError("not called")

    previous = signal.signal(signal.SIGTERM, own)
    try:
        with unwind_on_termination():
            assert signal.getsignal(signal.SIGTERM) is own
        assert signal.getsignal(signal.SIGTERM) is own
    finally:
        signal.signal(signal.SIGTERM, previous)
