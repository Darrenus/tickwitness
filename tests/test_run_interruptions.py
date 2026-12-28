"""A run that is cut short says truthfully what happened to its attempt.

The stores, the ledger and the commands are real. The real engine is never started here.
"""

import errno
import fcntl
import json
import os
import pty
import signal
import subprocess
import sys
import termios
import time
from contextlib import contextmanager

import pytest
from test_queue_execution import FRONT, queue_case
from test_queue_execution import arguments as queue_arguments
from test_reduction_execution import reduction_case
from test_reduction_execution import run as run_reduction
from test_scenario_execution import run as run_scenario
from test_scenario_execution_cli import command as scenario_command
from test_scenario_execution_cli import write_requests
from test_tagged_queue_execution import tagged_app

from tickwitness.application.experiments import interrupted_attempt, run_experiment
from tickwitness.application.queue_execution import run_queue_model
from tickwitness.application.tagged_queue_execution import run_tagged_queue_model
from tickwitness.cli import main
from tickwitness.domain.evidence.run_records import digest
from tickwitness.domain.research_contracts.tagged_queue_protocol import TAGGED_POLICY_IDS

__all__ = ["queue_case", "reduction_case", "tagged_app"]


def baseline_command(case):
    stores = {"--store": "data", "--registry": "registry", "--runs": "runs"}
    options = [part for name, path in stores.items() for part in (name, str(case.root / path))]
    return ["replay-protocol", case.frozen.protocol_id, *options]


def run_command(case, kind):
    if kind == "baseline":
        return baseline_command(case)
    write_requests(case.root)
    return scenario_command(case.root, case.frozen.protocol_id)


@pytest.mark.parametrize("kind", ["baseline", "scenario"])
def test_a_slot_whose_commit_is_unconfirmed_is_named(experiment_case, capsys, monkeypatch, kind):
    # The error did not say that an attempt could already be consumed, nor which one.
    command = run_command(experiment_case, kind)
    actual_link, actual_sync, slots = os.link, os.fsync, []

    def link(source, destination, **values):
        actual_link(source, destination, **values)
        if destination == "0001.json":
            slots.append(values["dst_dir_fd"])

    def sync(descriptor):
        if slots and descriptor == slots[0]:
            slots.clear()
            raise OSError(errno.EIO, "directory sync failed after the slot link")
        actual_sync(descriptor)

    monkeypatch.setattr(os, "link", link)
    monkeypatch.setattr(os, "fsync", sync)
    assert main([*command, "--engine-python", "/nonexistent/python"]) == 3
    failure = json.loads(capsys.readouterr().err)["error"]
    assert (failure["code"], failure["budget_consumed"]) == ("reservation_unconfirmed", None)
    runs = str(experiment_case.root / "runs")
    assert main(["inspect-attempt", failure["attempt_id"], "--runs", runs]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "reserved_unfinalized"


def test_a_slot_that_was_never_linked_is_an_ordinary_storage_error(
    experiment_case, capsys, monkeypatch
):
    def full(*_names, **_values):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "link", full)
    assert main(baseline_command(experiment_case)) == 3
    failure = json.loads(capsys.readouterr().err)["error"]
    assert failure["code"] == "research_store_integrity_or_io_failure"
    assert not list((experiment_case.root / "runs" / "slots").glob("*/*"))


def interrupt(_timeout):
    raise KeyboardInterrupt


def interrupted_baseline(case):
    run_experiment(
        case.frozen.protocol_id,
        split="development",
        registry_factory=lambda: case.registry,
        datasets_factory=lambda: case.data,
        ledger_factory=case.ledger_factory,
        engine_factory=interrupt,
    )


def interrupted_family(case):
    options = queue_arguments(case, replay_factory=interrupt)
    run_queue_model(case.family.family_id, FRONT, **options)


def interrupted_tagged(case):
    options = {"split": "development", "replay_factory": interrupt, **case.factories}
    run_tagged_queue_model(case.protocol.protocol_id, TAGGED_POLICY_IDS[0], **options)


@pytest.mark.parametrize(
    ("fixture", "run"),
    [
        ("experiment_case", interrupted_baseline),
        ("experiment_case", lambda case: run_scenario(case, engine_factory=interrupt)),
        ("reduction_case", lambda case: run_reduction(case, engine_factory=interrupt)),
        ("queue_case", interrupted_family),
        ("tagged_app", interrupted_tagged),
    ],
    ids=["baseline", "scenario", "reduction", "family", "tagged"],
)
def test_every_run_leaves_its_attempt_with_an_interruption(request, tmp_path, fixture, run):
    case = request.getfixturevalue(fixture)
    with pytest.raises(KeyboardInterrupt) as caught:
        run(case)
    last_slot = max(tmp_path.glob("*/slots/*/*.json"))
    assert interrupted_attempt(caught.value) == digest(last_slot.read_bytes())


@contextmanager
def running_command(case, **streams):
    """A baseline whose engine has started and does nothing until the command is stopped."""
    root = case.root
    engine = root / "engine"
    engine.write_text(f"#!/bin/sh\n: > '{root}/started'\nexec sleep 60\n")
    engine.chmod(0o700)
    # A test run in the background ignores SIGINT, under nohup also SIGHUP: a child inherits that.
    entry = (
        "import signal; signal.signal(signal.SIGINT, signal.default_int_handler); "
        "signal.signal(signal.SIGHUP, signal.SIG_DFL); "
        "from tickwitness.cli import main; raise SystemExit(main())"
    )
    command = [*baseline_command(case), "--engine-python", str(engine)]
    process = subprocess.Popen([sys.executable, "-c", entry, *command], **streams)
    try:
        deadline = time.monotonic() + 60
        while not (root / "started").exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        yield process
    finally:
        process.kill()
        process.wait(30)


@pytest.mark.parametrize("request_to_stop", [signal.SIGINT, signal.SIGTERM])
def test_a_stopped_command_names_its_attempt_instead_of_a_traceback(
    experiment_case, capsys, request_to_stop
):
    # Ctrl-C printed forty lines of Python, and SIGTERM nothing at all.
    streams = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
    with running_command(experiment_case, **streams) as process:
        process.send_signal(request_to_stop)
        output, errors = process.communicate(timeout=30)
    assert (output, process.returncode) == (b"", -request_to_stop)
    failure = json.loads(errors)["error"]
    assert (failure["code"], failure["budget_consumed"]) == ("interrupted", True)
    runs = str(experiment_case.root / "runs")
    assert main(["inspect-attempt", failure["attempt_id"], "--runs", runs]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "reserved_unfinalized"


@pytest.mark.parametrize("request_to_stop", [signal.SIGINT, signal.SIGTERM])
def test_a_reader_that_ended_first_does_not_hide_the_signal(experiment_case, request_to_stop):
    # Ctrl-C on `tickwitness ... 2>&1 | tee log` also ends tee: the exit status became 1.
    reader, writer = os.pipe()
    with running_command(experiment_case, stdout=writer, stderr=writer) as process:
        os.close(writer)
        os.close(reader)
        process.send_signal(request_to_stop)
        assert process.wait(30) == -request_to_stop


def test_a_closed_terminal_ends_the_command_from_its_signal(experiment_case):
    # Nobody can read the last line then, and the exit status became 1 as well.
    terminal, side = pty.openpty()
    streams = {name: side for name in ("stdin", "stdout", "stderr")}
    streams |= {"start_new_session": True}
    streams |= {"preexec_fn": lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0)}
    with running_command(experiment_case, **streams) as process:
        os.close(side)
        os.close(terminal)  # the kernel sends SIGHUP, as when a window is closed
        assert process.wait(30) == -signal.SIGHUP
