"""A controlled Job always leaves its control receipt and names the first cause.

Files, locks and workers are real. Only the moment at which a peer or a fault
appears is fixed, so every interleaving is reproducible.
"""

import errno
import json
import os
import shutil
import signal
import subprocess
import time
from contextlib import suppress
from threading import Event, Thread, Timer

import pytest
from test_job_control_runtime import configured
from test_job_control_supervisor import configure
from test_job_supervisor import _command, _queued, _wait_for
from test_jobs_cli import _submit
from test_native_job_supervisor import native_job_root as native_job_root
from test_native_job_supervisor import queued, saved_worker
from test_reduction_execution import reduction_case as reduction_case

from tickwitness import cli_jobs
from tickwitness.application.jobs import JobConflictError
from tickwitness.cli import main
from tickwitness.infrastructure import job_control_workspace, job_reduction, job_supervisor
from tickwitness.infrastructure.job_control_runtime import JobExecutionControl
from tickwitness.infrastructure.job_controls import JobControlBusy, JobControlStore
from tickwitness.infrastructure.job_resources import JobResourceStore
from tickwitness.infrastructure.job_supervisor import run_job
from tickwitness.infrastructure.sqlite_job_store import SqliteJobStore
from tickwitness.infrastructure.termination import TerminationRequested

pytestmark = pytest.mark.usefixtures("evidence_verified_once")


def controlled_cli_job(tmp_path, capsys):
    assert main(_submit(tmp_path)) == 0
    job_id = json.loads(capsys.readouterr().out)["job_id"]
    common = [job_id, "--jobs", str(tmp_path / "jobs")]
    assert main(["configure-job-control", *common]) == 0
    capsys.readouterr()
    return common


def shown(capsys, command, *common):
    assert main([command, *common]) == 0
    return json.loads(capsys.readouterr().out)


def own_end(tmp_path):
    """A worker that reports its own failure at once."""
    failure = {"code": "own_end", "message": "", "worker_exit_code": 7}
    return _command(
        tmp_path, f"emit('job_failure_v1', 1, failure={failure!r})\nraise SystemExit(7)\n"
    )


@pytest.fixture
def slow_reader(monkeypatch):
    """One ordinary inspection reads the journal when the ended Job writes its receipt."""
    threads, states = [], []
    actual_finish = JobExecutionControl.finish

    class SlowReader(JobControlStore):
        inside, release = Event(), Event()

        def _load_policy(self, directory):
            self.inside.set()
            assert self.release.wait(5)
            return super()._load_policy(directory)

    def finish(self, snapshot, **options):
        if not threads:
            states.append(snapshot["state"])
            peer = SlowReader(self.control._root, self.policy.document["job_id"])
            threads.append(Thread(target=peer.policy))
            threads[0].start()
            assert peer.inside.wait(5)
            Timer(0.1, peer.release.set).start()
        return actual_finish(self, snapshot, **options)

    monkeypatch.setattr(JobExecutionControl, "finish", finish)
    yield states
    SlowReader.release.set()
    for reader in threads:
        reader.join(5)


def test_an_inspection_never_costs_a_failed_job_its_receipt(tmp_path, capsys, slow_reader):
    common = controlled_cli_job(tmp_path, capsys)
    assert main(["run-job", *common]) == 0
    capsys.readouterr()
    assert slow_reader == ["FAILED"]
    control = shown(capsys, "inspect-job-control", *common)
    assert control["status"] == "FINISHED" and control["control_result"]["cause"] == "finished"
    assert shown(capsys, "inspect-job-resources", *common)["status"] == "RECORDED"


def test_an_inspection_never_costs_a_successful_job_its_receipt(
    reduction_case, native_job_root, tmp_path, monkeypatch, slow_reader
):
    spec, store, row = queued(reduction_case, native_job_root)
    controls, _policy = configure(store, row)
    monkeypatch.setattr(job_reduction, "require_native_runtime", lambda: None)
    worker = saved_worker(reduction_case, tmp_path)
    assert run_job(store, spec.spec_id, _worker_command=worker)["state"] == "SUCCEEDED"
    assert slow_reader == ["SUCCEEDED"]
    assert controls.result()["cause"] == "finished"
    assert JobResourceStore(store.root, spec.spec_id).read() is not None


def test_a_gate_that_stays_busy_is_reported_and_leaves_nothing_uncertain(tmp_path, monkeypatch):
    _, control, row = configured(tmp_path)
    guard = JobExecutionControl(control)
    guard.bind(row)
    monkeypatch.setitem(guard._limits, "cleanup_grace_ns", 100_000_000)
    peer = JobControlStore(control._root, row["job_id"])
    with peer.gate(), pytest.raises(JobControlBusy, match="busy"):
        guard.finish(row)
    assert control.result() is None


def test_an_accepted_cancellation_during_worker_setup_is_settled(tmp_path, monkeypatch, capsys):
    store, row = _queued(tmp_path)
    configure(store, row)
    job_id = row["job_id"]
    inside, release, answers = Event(), Event(), []

    class SlowCancel(JobControlStore):
        def _publish(self, directory, name, raw):
            inside.set()  # the exclusive gate is held and cancel.json is about to be written
            assert release.wait(5)
            JobControlStore._publish(directory, name, raw)

    def cancel():
        answers.append(
            SlowCancel(store.root, job_id).request_cancel(
                "operator-stop", now_ns=time.time_ns(), snapshot=store.get(job_id)
            )
        )

    operator = Thread(target=cancel)
    actual_workspace = job_supervisor._workspace

    def workspace(claimed, *, prefix):
        operator.start()
        assert inside.wait(5)
        Timer(0.1, release.set).start()
        return actual_workspace(claimed, prefix=prefix)

    monkeypatch.setattr(job_supervisor, "_workspace", workspace)
    worker = _command(tmp_path, "emit('job_heartbeat_v1', 1)\ntime.sleep(5)\n")
    try:
        ended = run_job(store, job_id, _worker_command=worker)
    finally:
        release.set()
        operator.join(5)
    assert [answer["status"] for answer in answers] == ["accepted"]
    assert (ended["state"], ended["failure"]["code"]) == ("FAILED", "job_cancelled")
    view = shown(capsys, "inspect-job-control", job_id, "--jobs", str(store.root))
    assert view["status"] == "STOP_CONFIRMED"


def test_a_cancellation_after_the_job_ended_is_not_accepted(tmp_path, monkeypatch, capsys):
    store, row = _queued(tmp_path)
    controls, _policy = configure(store, row)
    job_id, proceed = row["job_id"], tmp_path / "let-the-worker-fail"
    worker = _command(
        tmp_path,
        "emit('job_heartbeat_v1', 1)\n"
        f"while not Path({str(proceed)!r}).exists():\n    time.sleep(0.01)\n"
        "emit('job_failure_v1', 2, failure={'code':'controlled_failure',"
        "'message':'ended by itself','worker_exit_code':7})\n"
        "raise SystemExit(7)\n",
    )
    coordinator = Thread(target=run_job, args=(store, job_id), kwargs={"_worker_command": worker})
    coordinator.start()

    def heartbeat_seen():
        attempt = store.get(job_id)["attempt"]
        return attempt is not None and attempt["heartbeat_sequence"] >= 1

    class Catalog(SqliteJobStore):
        """The command reads a running Job, which then ends before the gate is entered."""

        def get(self, key):
            observed = super().get(key)
            assert observed["state"] == "RUNNING"
            proceed.touch()
            coordinator.join(10)
            return observed

    try:
        _wait_for(heartbeat_seen, timeout=5)
        monkeypatch.setattr(cli_jobs, "SqliteJobStore", Catalog)
        answer = shown(
            capsys, "cancel-job", job_id, "--jobs", str(store.root), "--cancel-key", "stop"
        )
    finally:
        proceed.touch()
        coordinator.join(10)
    ended = store.get(job_id)
    assert (ended["state"], ended["failure"]["code"]) == ("FAILED", "controlled_failure")
    assert controls.result()["cause"] == "finished"
    assert (answer["status"], controls.cancel_request()) == ("already_terminal", None)


class FullDisk:
    """The os module as the scratch code sees it, with one step that finds no space."""

    def __init__(self, step):
        self.step = step

    def __getattr__(self, name):
        return getattr(os, name)

    def mkdir(self, name, *args, **options):
        if name == self.step:
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return os.mkdir(name, *args, **options)

    def write(self, descriptor, data):
        if self.step == "workspace.json":
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return os.write(descriptor, data)


@pytest.mark.parametrize("step", ["workspaces", "scratch", "workspace.json"])
def test_a_full_disk_is_named_by_the_command_and_its_receipt(tmp_path, capsys, monkeypatch, step):
    common = controlled_cli_job(tmp_path, capsys)
    monkeypatch.setattr(job_control_workspace, "os", FullDisk(step))
    code = main(["run-job", *common])
    printed = capsys.readouterr()
    monkeypatch.undo()
    assert code == 3 and "No space left on device" in printed.err
    receipt = shown(capsys, "inspect-job-control", *common)["control_result"]
    assert "No space left on device" in receipt["diagnostic"]
    assert (receipt["worker_started"], receipt["cleanup_confirmed"]) == (False, False)


@pytest.mark.parametrize("unreadable", [False, True])
def test_a_confirmed_stop_is_recorded_when_the_catalog_refuses(
    tmp_path, monkeypatch, capsys, unreadable
):
    store, row = _queued(tmp_path)
    configure(store, row)
    job_id, pid_file = row["job_id"], tmp_path / "worker.pid"
    worker = _command(
        tmp_path,
        f"Path({str(pid_file)!r}).write_text(str(os.getpid()))\n"
        "emit('job_heartbeat_v1', 1)\ntime.sleep(30)\n",
    )
    actual_clock, actual_heartbeat = time.time_ns, SqliteJobStore.heartbeat

    def refused(*_args, **_options):
        raise JobConflictError("Catalog is unreadable")

    def heartbeat(self, *args, **options):
        current = actual_heartbeat(self, *args, **options)
        answer = JobControlStore(self.root, job_id).request_cancel(
            "operator-stop", now_ns=time.time_ns(), snapshot=current
        )
        assert answer["status"] == "accepted"
        if unreadable:
            monkeypatch.setattr(SqliteJobStore, "get", refused)
        # An ordinary correction of the host clock; the Catalog refuses to go back in time.
        monkeypatch.setattr(time, "time_ns", lambda: actual_clock() - 10_000_000_000)
        return current

    monkeypatch.setattr(SqliteJobStore, "heartbeat", heartbeat)
    with pytest.raises(JobConflictError, match="unreadable" if unreadable else "backwards"):
        run_job(store, job_id, _worker_command=worker)
    monkeypatch.undo()
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)
    with suppress(FileNotFoundError):
        assert not list((store.root / ".job-controls" / job_id).glob("workspaces/*/scratch"))
    view = shown(capsys, "inspect-job-control", job_id, "--jobs", str(store.root))
    receipt = view["control_result"]
    assert (receipt["cause"], receipt["stop_confirmed"]) == ("job_cancelled", True)
    assert receipt["catalog_state"] == (None if unreadable else "RUNNING")
    assert view["status"] == "STOPPED_CATALOG_UNCONFIRMED"


@pytest.fixture
def clock_behind(monkeypatch):
    """The host clock is ten seconds behind the submission, so the Catalog refuses the claim."""
    actual = time.time_ns

    def command(*arguments):
        with monkeypatch.context() as behind:
            behind.setattr(time, "time_ns", lambda: actual() - 10_000_000_000)
            return main(list(arguments))

    return command


def test_a_refused_claim_does_not_cost_the_later_run(
    reduction_case, native_job_root, tmp_path, monkeypatch, capsys, clock_behind
):
    spec, store, row = queued(reduction_case, native_job_root)
    controls, _policy = configure(store, row)
    monkeypatch.setattr(job_reduction, "require_native_runtime", lambda: None)
    assert clock_behind("run-job", spec.spec_id, "--jobs", str(store.root)) == 9
    assert "backwards" in capsys.readouterr().err
    assert (store.get(spec.spec_id)["state"], controls.result()) == ("QUEUED", None)
    worker = saved_worker(reduction_case, tmp_path)
    assert run_job(store, spec.spec_id, _worker_command=worker)["state"] == "SUCCEEDED"
    assert controls.result()["cause"] == "finished"


@pytest.mark.parametrize("with_old_receipt", [False, True])
def test_a_job_that_was_never_claimed_can_be_cancelled(
    tmp_path, monkeypatch, capsys, clock_behind, with_old_receipt
):
    common = controlled_cli_job(tmp_path, capsys)
    store = SqliteJobStore(tmp_path / "jobs", create=False)
    assert clock_behind("run-job", *common) == 9
    if with_old_receipt:  # earlier versions sealed one for the refused claim
        controls = JobControlStore(store.root, common[0])
        JobExecutionControl(controls).finish(store.get(common[0]), cause="job_control_error")
        capsys.readouterr()
        assert main(["run-job", *common]) == 9
        assert "cancel it" in capsys.readouterr().err
    assert store.get(common[0])["state"] == "QUEUED"
    monkeypatch.setattr(job_supervisor, "_start_worker", lambda *_: pytest.fail("worker started"))
    capsys.readouterr()
    answer = shown(capsys, "cancel-job", *common, "--cancel-key", "stop")
    ended = store.get(common[0])
    assert (answer["status"], ended["state"]) == ("accepted", "FAILED")
    assert ended["failure"]["code"] == "job_cancelled"


def test_a_restored_older_catalog_is_not_sent_to_a_useless_cancellation(tmp_path, capsys):
    store, row = _queued(tmp_path)
    configure(store, row)
    common = [row["job_id"], "--jobs", str(store.root)]
    backup = shutil.copy2(store.root / "catalog.sqlite3", tmp_path / "backup.sqlite3")
    assert run_job(store, row["job_id"], _worker_command=own_end(tmp_path))["state"] == "FAILED"
    shutil.copy2(backup, store.root / "catalog.sqlite3")
    assert main(["run-job", *common]) == 9
    refusal = capsys.readouterr().err
    assert "older than its control journal" in refusal and "state FAILED" in refusal
    assert shown(capsys, "cancel-job", *common, "--cancel-key", "k")["status"] == "already_terminal"
    assert "cancel it" not in refusal and store.get(row["job_id"])["state"] == "QUEUED"


@pytest.mark.parametrize(
    ("error", "cause"),
    [
        (KeyboardInterrupt(), "coordinator_interrupted"),
        (TerminationRequested(signal.SIGTERM), "coordinator_interrupted"),
        (RuntimeError("a defect"), "job_control_error"),
    ],
)
def test_the_receipt_tells_an_interruption_from_a_defect(tmp_path, monkeypatch, error, cause):
    store, row = _queued(tmp_path)
    controls, _policy = configure(store, row)

    def interrupted(*_arguments):
        raise error

    monkeypatch.setattr(job_supervisor, "_exchange", interrupted)
    with pytest.raises(type(error)):
        run_job(store, row["job_id"], _worker_command=_command(tmp_path, "time.sleep(5)\n"))
    receipt = controls.result()
    assert (receipt["cause"], receipt["cleanup_confirmed"]) == (cause, True)


@pytest.fixture
def ctrl_c():
    """Raise like in a terminal, also when the tests run in the background of a shell."""
    previous = signal.signal(signal.SIGINT, signal.default_int_handler)
    yield lambda: signal.raise_signal(signal.SIGINT)
    signal.signal(signal.SIGINT, previous)


@pytest.mark.parametrize("controlled", [True, False])
def test_an_interruption_at_the_start_ends_the_started_worker(
    tmp_path, monkeypatch, ctrl_c, controlled
):
    # The handle was lost when the exception came out of Popen: nobody ended the worker,
    # and the receipt denied that one had been started.
    store, row = _queued(tmp_path)
    controls = configure(store, row)[0] if controlled else None
    actual, started = subprocess.Popen, []

    def launch(*args, **options):
        started.append(actual(*args, **options))
        ctrl_c()
        return started[0]

    monkeypatch.setattr(subprocess, "Popen", launch)
    with pytest.raises(KeyboardInterrupt):
        run_job(store, row["job_id"], _worker_command=_command(tmp_path, "time.sleep(30)\n"))
    assert started[0].poll() is not None
    if controls is not None:
        receipt = controls.result()
        assert receipt["cause"] == "coordinator_interrupted"
        assert receipt["worker_started"] and receipt["cleanup_confirmed"]


@pytest.mark.parametrize("record", ["result.json", "report.json"])
def test_an_interruption_waits_for_the_last_records_of_an_ended_job(
    tmp_path, capsys, monkeypatch, ctrl_c, record
):
    # Both records are written only once. The receipt was missing for good, or a resource
    # directory without its report made every later inspection fail.
    store, row = _queued(tmp_path)
    configure(store, row)
    actual, interrupted = JobControlStore._publish, []

    def publish(directory, name, raw):
        if name == record and not interrupted:
            interrupted.append(name)
            ctrl_c()
        actual(directory, name, raw)

    monkeypatch.setattr(JobControlStore, "_publish", staticmethod(publish))
    with pytest.raises(KeyboardInterrupt):
        run_job(store, row["job_id"], _worker_command=own_end(tmp_path))
    assert (interrupted, store.get(row["job_id"])["state"]) == ([record], "FAILED")
    common = [row["job_id"], "--jobs", str(store.root)]
    assert shown(capsys, "inspect-job-control", *common)["control_result"]["cause"] == "finished"
    assert shown(capsys, "inspect-job-resources", *common)["status"] == "RECORDED"
