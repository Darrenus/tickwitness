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
from contextlib import contextmanager, suppress
from types import SimpleNamespace

import pytest
from test_campaign_budget_cli import common
from test_queue_execution import FRONT, queue_case
from test_queue_execution import arguments as queue_arguments
from test_reduction_execution import reduction_case
from test_reduction_execution import run as run_reduction
from test_reduction_search import freeze as freeze_reduction_search
from test_reduction_search import search_case
from test_scenario_execution import run as run_scenario
from test_scenario_execution_cli import command as scenario_command
from test_scenario_execution_cli import write_requests
from test_search_execution import prepare as freeze_search
from test_tagged_queue_execution import tagged_app

from tickwitness.application.experiments import interrupted_attempt, run_experiment
from tickwitness.application.queue_execution import run_queue_model
from tickwitness.application.tagged_queue_execution import run_tagged_queue_model
from tickwitness.cli import main
from tickwitness.domain.evidence.run_records import digest
from tickwitness.domain.research_contracts.tagged_queue_protocol import TAGGED_POLICY_IDS
from tickwitness.infrastructure.reduction_campaign_store import LocalReductionCampaignStore
from tickwitness.infrastructure.search_campaign_store import LocalSearchCampaignStore
from tickwitness.infrastructure.subprocess_replay import SubprocessReplayAdapter

__all__ = ["queue_case", "reduction_case", "search_case", "tagged_app"]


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


def test_a_refused_slot_is_not_damaged_once_another_run_has_taken_it(
    experiment_case, capsys, monkeypatch
):
    """The advised `inspect-attempt` then called the ledger damaged instead of saying no."""
    command = [*baseline_command(experiment_case), "--engine-python", "/nonexistent/python"]
    actual_link, refused = os.link, []

    def link(source, destination, **values):
        if destination == "0001.json" and not refused:
            refused.append(source)
            raise OSError(errno.ENOSPC, "No space left on device")
        actual_link(source, destination, **values)

    monkeypatch.setattr(os, "link", link)
    assert main(command) == 3
    assert json.loads(capsys.readouterr().err)["error"]["attempt_id"] == refused[0]
    inspect = ["inspect-attempt", refused[0], "--runs", str(experiment_case.root / "runs")]
    for _ in ("the slot is still free", "another run holds it"):
        assert main(inspect) == 4
        answer = json.loads(capsys.readouterr().err)["error"]
        assert answer["code"] == "research_evidence_not_found"
        assert main(command) in {6, 8}  # its engine is not installed, or no slot is left
        assert json.loads(capsys.readouterr().err)["error"].get("attempt_id") != refused[0]


def interrupt(*_values):
    raise KeyboardInterrupt


class InterruptedReport(Exception):
    """The interruption arrives while a run prepares the record of its failed engine."""

    def __str__(self) -> str:
        raise KeyboardInterrupt


def fail_and_interrupt(_timeout):
    raise InterruptedReport


def interrupted_baseline(case, engine):
    run_experiment(
        case.frozen.protocol_id,
        split="development",
        registry_factory=lambda: case.registry,
        datasets_factory=lambda: case.data,
        ledger_factory=case.ledger_factory,
        engine_factory=engine,
    )


def interrupted_family(case, engine):
    options = queue_arguments(case, replay_factory=engine)
    run_queue_model(case.family.family_id, FRONT, **options)


def interrupted_tagged(case, engine):
    options = {"split": "development", "replay_factory": engine, **case.factories}
    run_tagged_queue_model(case.protocol.protocol_id, TAGGED_POLICY_IDS[0], **options)


@pytest.mark.parametrize("engine", [interrupt, fail_and_interrupt], ids=["engine", "its failure"])
@pytest.mark.parametrize(
    ("fixture", "run"),
    [
        ("experiment_case", interrupted_baseline),
        ("experiment_case", lambda case, engine: run_scenario(case, engine_factory=engine)),
        ("reduction_case", lambda case, engine: run_reduction(case, engine_factory=engine)),
        ("queue_case", interrupted_family),
        ("tagged_app", interrupted_tagged),
    ],
    ids=["baseline", "scenario", "reduction", "family", "tagged"],
)
def test_every_run_leaves_its_attempt_with_an_interruption(request, tmp_path, fixture, run, engine):
    case = request.getfixturevalue(fixture)
    with pytest.raises(KeyboardInterrupt) as caught:
        run(case, engine)
    last_slot = max(tmp_path.glob("*/slots/*/*.json"))
    assert interrupted_attempt(caught.value) == (digest(last_slot.read_bytes()), True)


@pytest.mark.parametrize("step", ["slot sync", "failure record"])
def test_an_attempt_is_named_when_a_write_around_its_engine_is_interrupted(
    experiment_case, capsys, monkeypatch, step
):
    """The error line looked as if no attempt had been used."""
    actual_link, actual_sync, taken = os.link, os.fsync, []

    def link(source, destination, **values):
        actual_link(source, destination, **values)
        if destination == "0001.json":
            taken.append(destination)

    def sync(descriptor):
        actual_sync(descriptor)
        if taken:  # first the directory of the slot, then the record that the engine is missing
            taken.append(descriptor)
            if len(taken) == (2 if step == "slot sync" else 3):
                raise KeyboardInterrupt

    monkeypatch.setattr(os, "link", link)
    monkeypatch.setattr(os, "fsync", sync)
    with pytest.raises(KeyboardInterrupt):
        main([*baseline_command(experiment_case), "--engine-python", "/nonexistent/python"])
    failure = json.loads(capsys.readouterr().err)["error"]
    (slot,) = (experiment_case.root / "runs").glob("slots/*/0001.json")
    assert (failure["code"], failure["attempt_id"]) == ("interrupted", digest(slot.read_bytes()))
    # Nobody knows whether a slot whose directory was not yet synced would survive a crash.
    assert failure["budget_consumed"] is (None if step == "slot sync" else True)


def search_command(request):
    case = request.getfixturevalue("experiment_case")
    plan_id = freeze_search(case, values=[0])
    return ["run-search-plan", plan_id, *common(case.root)], case.root, LocalSearchCampaignStore


def reduction_search_command(request):
    value = request.getfixturevalue("search_case")
    plan_id, root = freeze_reduction_search(value, steps=1)["plan_id"], value.case.root
    command = ["run-reduction-search", plan_id, "--source-evidence", "portable-source"]
    command += ["--input-root", str(root), "--runs", str(root / "runs")]
    return command, root, LocalReductionCampaignStore


@pytest.mark.parametrize("kind", [search_command, reduction_search_command])
def test_an_attempt_is_named_while_it_is_linked_to_its_candidate(
    request, capsys, monkeypatch, kind
):
    """A search names its slot in its journal first; that step was outside of the run."""
    command, root, store = kind(request)
    earlier, actual_link = set(root.glob("runs/slots/*/*.json")), store.write_link

    def interrupted_link(*values):
        actual_link(*values)
        raise KeyboardInterrupt

    monkeypatch.setattr(store, "write_link", interrupted_link)
    with pytest.raises(KeyboardInterrupt):
        main([*command, "--engine-python", "/nonexistent/python"])
    failure = json.loads(capsys.readouterr().err)["error"]
    (slot,) = set(root.glob("runs/slots/*/*.json")) - earlier
    assert (failure["code"], failure["attempt_id"]) == ("interrupted", digest(slot.read_bytes()))
    assert failure["budget_consumed"] is True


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


def test_an_interruption_reaches_a_stream_that_can_only_write(experiment_case, monkeypatch):
    """An application may put such an object in the place of stderr, for example to feed a log."""
    lines = []
    monkeypatch.setattr(sys, "stderr", SimpleNamespace(write=lines.append, flush=lambda: None))
    monkeypatch.setattr(SubprocessReplayAdapter, "run", interrupt)
    with pytest.raises(KeyboardInterrupt):
        main(baseline_command(experiment_case))
    (line,) = lines
    assert json.loads(line)["error"]["budget_consumed"] is True


def full_pipe():
    reader, writer = os.pipe()
    os.set_blocking(writer, False)
    with suppress(BlockingIOError):
        while True:
            os.write(writer, b"x" * 512)
    os.set_blocking(writer, True)
    return reader, writer


def paused_terminal():
    keyboard, screen = pty.openpty()
    os.write(keyboard, b"\x13")  # Ctrl-S
    return keyboard, screen


@pytest.mark.parametrize("request_to_stop", [signal.SIGTERM, signal.SIGHUP])
@pytest.mark.parametrize("paused", [full_pipe, paused_terminal])
def test_a_paused_reader_does_not_keep_a_stopped_command(experiment_case, paused, request_to_stop):
    """It waited for the reader for ever and ignored every further request."""
    reader, stream = paused()
    streams = {"stdin": subprocess.DEVNULL, "stdout": stream, "stderr": stream}
    try:
        with running_command(experiment_case, **streams) as process:
            process.send_signal(request_to_stop)
            assert process.wait(30) == -request_to_stop
    finally:
        os.close(stream)
        os.close(reader)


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
