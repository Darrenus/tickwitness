"""A terminated command cleans up like an interrupted one, then ends from the same signal."""

import signal
import subprocess
import sys
import threading

import pytest

from tickwitness.infrastructure.termination import (
    INTERRUPTIONS,
    uninterrupted,
    unwind_on_termination,
)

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


IN_A_FINALIZER = """
import signal, sys, time
from tickwitness.infrastructure.termination import unwind_on_termination
class Resource:
    def __del__(self):
        signal.raise_signal(int(sys.argv[1]))
with unwind_on_termination():
    try:
        Resource()
        time.sleep(20)
    finally:
        print("cleaned", flush=True)
print("continued", flush=True)
"""


def ended(number, *, ignored=False, program=PROGRAM):
    # Set the action explicitly: under nohup, a child would inherit an ignored SIGHUP.
    action = signal.SIG_IGN if ignored else signal.SIG_DFL
    return subprocess.run(
        [sys.executable, "-c", program, str(int(number))],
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


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGHUP])
def test_a_request_that_python_drops_inside_a_finalizer_is_not_lost(number):
    """The command ran on to its natural end and ignored every later request as well."""
    done = ended(number, program=IN_A_FINALIZER)
    assert (done.returncode, done.stdout, done.stderr) == (-number, "cleaned\n", "")


def test_nohup_keeps_running():
    done = ended(signal.SIGHUP, ignored=True, program=PROGRAM.replace("sleep(20)", "sleep(0)"))
    assert (done.returncode, done.stdout, done.stderr) == (0, "cleaned\ncontinued\n", "")


def test_another_error_inside_a_finalizer_is_reported_as_before(monkeypatch):
    class Resource:
        def __del__(self):
            raise OSError("own error")

    reported = []
    monkeypatch.setattr(sys, "unraisablehook", lambda details: reported.append(details.exc_value))
    installed = sys.unraisablehook
    with unwind_on_termination():
        Resource()
    assert [str(error) for error in reported] == ["own error"]
    assert sys.unraisablehook is installed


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


@pytest.fixture
def raising_handlers():
    """Every interruption raises, whatever the shell that started the tests has set."""

    def own(number, _frame):
        raise InterruptedError(number)

    previous = {item: signal.signal(item, own) for item in INTERRUPTIONS}
    yield own
    for item, handler in previous.items():
        signal.signal(item, handler)


@pytest.mark.parametrize("number", sorted(INTERRUPTIONS))
def test_a_protected_step_finishes_before_the_signal_takes_effect(raising_handlers, number):
    steps = []
    with pytest.raises(InterruptedError) as caught, uninterrupted():
        signal.raise_signal(number)
        signal.raise_signal(signal.SIGTERM)
        steps.append("finished")
    assert (steps, caught.value.args) == (["finished"], (number,))
    assert {signal.getsignal(item) for item in INTERRUPTIONS} == {raising_handlers}


def test_a_failed_step_without_a_signal_keeps_its_own_error(raising_handlers):
    with pytest.raises(OSError, match="own error"), uninterrupted():
        raise OSError("own error")
    assert {signal.getsignal(item) for item in INTERRUPTIONS} == {raising_handlers}


def test_a_protected_step_keeps_an_ignored_signal_ignored(raising_handlers):
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    with uninterrupted():
        assert signal.getsignal(signal.SIGHUP) is signal.SIG_IGN
        signal.raise_signal(signal.SIGHUP)
    assert signal.getsignal(signal.SIGHUP) is signal.SIG_IGN


def test_a_started_process_does_not_inherit_the_delay(raising_handlers):
    shown = "import signal; print(signal.pthread_sigmask(signal.SIG_BLOCK, []))"
    with uninterrupted():
        done = subprocess.run([sys.executable, "-c", shown], capture_output=True, timeout=60)
    assert done.stdout == b"set()\n"
