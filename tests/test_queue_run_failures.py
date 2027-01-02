"""Queue runs say truthfully what happened to the shared budget when storage fails.

The stores, the ledger and the commands are real. The real engine is never started here.
"""

import errno
import json
import os
import signal
import subprocess
import threading

import pytest
from test_queue_execution import arguments, inspect_family, queue_case
from test_queue_execution_cli import EXAMPLES

from tickwitness.application.experiments import ProtocolRunError
from tickwitness.application.queue_execution import run_queue_family, run_queue_model
from tickwitness.cli import main
from tickwitness.infrastructure import queue_replay, tagged_queue_replay
from tickwitness.infrastructure.attempt_ledger import AttemptLedgerError, LocalAttemptLedger
from tickwitness.infrastructure.subprocess_replay import ReplayProcessError

__all__ = ["queue_case"]
FAMILY = ("run-queue-family", "run-queue-model", "inspect-queue-family", "cancel_front_first_v1")
TAGGED = (
    "run-tagged-queue-pair",
    "run-tagged-queue-model",
    "inspect-tagged-queue",
    "protected_tag_front_cancel_v1",
)


def add_checkpoints(inputs, count):
    """Make the records of the example larger with checkpoints that change nothing."""
    observations = inputs / "queue-observations.jsonl"
    last = json.loads(observations.read_bytes().splitlines()[-1])
    with observations.open("a") as file:
        for step in range(1, count + 1):
            row = {name: last[name] + step for name in last if name.endswith(("_seq", "_ns"))}
            sequence = last["last_sequence"] + step
            row |= {"first_sequence": sequence, "last_sequence": sequence}
            file.write(json.dumps(last | row) + "\n")
    later = json.loads((inputs / "replay-confirmation.jsonl").read_bytes())
    later |= {name: later[name] + count for name in ("capture_seq", "last_sequence")}
    (inputs / "replay-confirmation.jsonl").write_text(json.dumps(later) + "\n")
    constraint = json.loads((inputs / "queue-constraint-request.json").read_bytes())
    update = constraint["updates"][-1]
    for step in range(1, count + 1):
        constraint["updates"].append(update | {"capture_seq": update["capture_seq"] + step})
    (inputs / "queue-constraint-request.json").write_text(json.dumps(constraint))
    family = json.loads((inputs / "queue-family-request.json").read_bytes())
    family["cancel_at_capture_seq"] += count
    (inputs / "queue-family-request.json").write_text(json.dumps(family))


def freeze(root, capsys, kind, *, session=None, extra=0):
    """Freeze one shipped example and return its identity with the options of every command."""
    inputs = root / "inputs"
    inputs.mkdir()
    for source in EXAMPLES.glob("*.json*"):
        raw = source.read_bytes()
        if session is not None and source.suffix == ".jsonl":
            rows = [json.loads(line) | {"session": session} for line in raw.splitlines()]
            raw = "".join(json.dumps(row) + "\n" for row in rows).encode()
        (inputs / source.name).write_bytes(raw)
    if extra:
        add_checkpoints(inputs, extra)

    def command(name, *values):
        assert main([name, *values]) == 0, capsys.readouterr().err
        return json.loads(capsys.readouterr().out)

    files = ["--input-root", str(inputs)]
    store = ["--store", str(root / "data")]
    registry = ["--registry", str(root / "registry")]
    development, confirmation = (
        command("import-events", name, *files, *store)["dataset_id"]
        for name in ("queue-observations.jsonl", "replay-confirmation.jsonl")
    )
    source_id = command(
        "freeze-experiment",
        "experiment-request.json",
        "--development-dataset",
        development,
        "--confirmation-dataset",
        confirmation,
        *files,
        *store,
        *registry,
    )["protocol_id"]
    if kind is FAMILY:
        families = ["--families", str(root / "families")]
        frozen = command(
            "freeze-queue-family",
            source_id,
            "queue-family-request.json",
            "queue-constraint-request.json",
            *files,
            *store,
            *registry,
            *families,
        )
        return frozen["family_id"], [*families, *store, "--runs", str(root / "ledger")]
    frozen = command(
        "freeze-tagged-queue",
        source_id,
        "tagged-queue-request.json",
        "queue-constraint-request.json",
        *files,
        *store,
        *registry,
    )
    return frozen["protocol_id"], [*store, *registry, "--ledger", str(root / "ledger")]


@pytest.mark.parametrize("kind", [FAMILY, TAGGED], ids=["family", "tagged"])
@pytest.mark.parametrize("both_policies", [True, False])
def test_a_slot_whose_commit_is_unconfirmed_is_never_called_unused(
    tmp_path, capsys, monkeypatch, kind, both_policies
):
    pair, single, inspect, policy = kind
    owner, options = freeze(tmp_path, capsys, kind)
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
    command = [pair, owner] if both_policies else [single, owner, policy]
    assert main([*command, *options, "--engine-python", "/nonexistent/python"]) == 3
    printed = capsys.readouterr()
    failure = (
        json.loads(printed.out)["failures"][0]
        if both_policies
        else json.loads(printed.err)["error"]
    )
    assert failure["code"].endswith("queue_reservation_unconfirmed")
    assert failure["budget_consumed"] is None
    # The slot was committed, as the read-only inspection of the same ledger shows.
    assert main([inspect, owner, *options]) == 0
    inspected = json.loads(capsys.readouterr().out)
    assert inspected["budget"]["consumed_attempts"] == 1
    assert inspected["attempts"][0]["state"] == "reserved_unfinalized"


@pytest.mark.parametrize("kind", [FAMILY, TAGGED], ids=["family", "tagged"])
def test_a_full_temporary_disk_is_an_unavailable_engine(tmp_path, capsys, monkeypatch, kind):
    # It was recorded as a failure of the model itself, unlike in a baseline run.
    def full(*_values, **_options):
        raise OSError(errno.ENOSPC, "No space left on device")

    _pair, single, _inspect, policy = kind
    owner, options = freeze(tmp_path, capsys, kind)
    for module in (queue_replay, tagged_queue_replay):
        monkeypatch.setattr(module, "TemporaryFile", full)
    assert main([single, owner, policy, *options]) == 6
    error = json.loads(capsys.readouterr().err)["error"]
    assert error["code"] == "engine_unavailable" and "errno 28" in error["message"]


@pytest.mark.parametrize("kind", [FAMILY, TAGGED], ids=["family", "tagged"])
@pytest.mark.parametrize("fault", ["file", "symlink", "damaged slot"])
def test_a_broken_ledger_is_a_storage_error_and_not_a_recorded_run(tmp_path, capsys, kind, fault):
    pair, single, _inspect, policy = kind
    owner, options = freeze(tmp_path, capsys, kind)
    ledger = tmp_path / "ledger"
    if fault == "file":
        ledger.write_text("not a directory")
    elif fault == "symlink":
        (tmp_path / "elsewhere").mkdir()
        ledger.symlink_to(tmp_path / "elsewhere")
    else:
        (ledger / "slots" / owner).mkdir(parents=True)
        (ledger / "slots" / owner / "0001.json").write_text("{}")
    refusals = []
    for command in ([pair, owner], [single, owner, policy]):
        assert main([*command, *options, "--engine-python", "/nonexistent/python"]) == 3
        printed = capsys.readouterr()
        assert not printed.out
        refusals.append(json.loads(printed.err)["error"]["code"])
    assert refusals[0] == "research_store_integrity_or_io_failure"


def test_a_finished_run_is_kept_when_the_ledger_breaks_before_the_second(queue_case):
    case = queue_case
    opened = []

    class BreaksLater(LocalAttemptLedger):
        def list_reservations(self, owner):
            opened.append(owner)
            if len(opened) == 2:
                raise AttemptLedgerError("Controlled storage failure")
            return super().list_reservations(owner)

    result = run_queue_family(
        case.family.family_id,
        **arguments(case, ledger_factory=lambda: BreaksLater(case.root / "runs")),
    )
    assert result["status"] == "partial" and len(result["runs"]) == 1
    (failure,) = result["failures"]
    assert (failure["exit_code"], failure["budget_consumed"]) == (3, False)
    assert failure["code"] == "research_store_integrity_or_io_failure"


def test_a_finalized_attempt_is_listed_with_the_policy_that_ran(queue_case):
    case = queue_case
    reserved, may_bind, failures = threading.Event(), threading.Event(), []

    class Writer(LocalAttemptLedger):
        def bind_intent(self, *args, **options):
            reserved.set()
            assert may_bind.wait(10)
            return super().bind_intent(*args, **options)

    class Unavailable:
        def run(self, _replay_input):
            raise ReplayProcessError("engine_unavailable", "Controlled worker failure", 6)

    def write():
        options = arguments(
            case,
            ledger_factory=lambda: Writer(case.root / "runs"),
            replay_factory=lambda _timeout: Unavailable(),
        )
        try:
            run_queue_model(case.family.family_id, "cancel_back_first_v1", **options)
        except ProtocolRunError as error:
            failures.append(error.code)

    writer = threading.Thread(target=write)

    class Reader(LocalAttemptLedger):
        """Another process finishes the attempt after the first of the two reads."""

        def _finish_writer(self, observed):
            if not may_bind.is_set():
                may_bind.set()
                writer.join(10)
            return observed

        def get_intent(self, attempt_id):
            return self._finish_writer(super().get_intent(attempt_id))

        def get_outcome(self, attempt_id):
            return self._finish_writer(super().get_outcome(attempt_id))

    writer.start()
    assert reserved.wait(10)
    case.ledger_factory = lambda: Reader(case.root / "runs", create=False)
    (row,) = inspect_family(case)["attempts"]
    may_bind.set()
    writer.join(10)
    assert failures == ["engine_unavailable"]
    assert row["state"] == "reserved_unfinalized" or row["policy_id"] == "cancel_back_first_v1"
    (row,) = inspect_family(case)["attempts"]
    assert (row["state"], row["policy_id"]) == ("finalized", "cancel_back_first_v1")


@pytest.mark.parametrize("kind", [FAMILY, TAGGED], ids=["family", "tagged"])
def test_every_documented_session_name_can_be_frozen(tmp_path, capsys, kind):
    owner, _options = freeze(tmp_path, capsys, kind, session="s" * 256)
    assert len(owner) == 64


@pytest.mark.parametrize("kind", [FAMILY, TAGGED], ids=["family", "tagged"])
def test_an_interruption_at_the_start_leaves_no_engine(tmp_path, capsys, monkeypatch, kind):
    # The handle was lost when the exception came out of Popen, so the engine went on alone.
    _pair, single, _inspect, policy = kind
    owner, options = freeze(tmp_path, capsys, kind)
    engine = tmp_path / "engine"
    engine.write_text("#!/bin/sh\nexec sleep 30\n")
    engine.chmod(0o700)
    actual, started = subprocess.Popen, []

    def launch(*args, **values):
        started.append(actual(*args, **values))
        signal.raise_signal(signal.SIGINT)
        return started[0]

    monkeypatch.setattr(subprocess, "Popen", launch)
    previous = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        with pytest.raises(KeyboardInterrupt):
            main([single, owner, policy, *options, "--engine-python", str(engine)])
    finally:
        signal.signal(signal.SIGINT, previous)
    assert started[0].poll() == -signal.SIGKILL
