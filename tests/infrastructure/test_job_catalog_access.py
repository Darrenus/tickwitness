"""Healthy Catalogs are never refused or called damaged because of a path, a mode or another
process.

The comment above each test describes the behaviour before its fix.
"""

import fcntl
import json
import os
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest
from conftest import experiment_case as experiment_case
from test_job_supervisor import _command, _comparison_case, _queued, _wait_for
from test_native_job_supervisor import native_job_root as native_job_root
from test_native_job_supervisor import queued, saved_worker
from test_reduction_execution import reduction_case as reduction_case

from tickwitness.application.jobs import JobStoreError
from tickwitness.cli import main
from tickwitness.infrastructure import job_reduction, sqlite_job_store
from tickwitness.infrastructure.job_supervisor import run_job
from tickwitness.infrastructure.sqlite_job_store import SqliteJobStore

pytestmark = pytest.mark.usefixtures("evidence_verified_once")

# Directories made with a plain `mkdir` under umask 002 break managed Jobs.
#
# umask 002 (mode 0775) is a common login default where every user has a private
# group. The Catalog and the original ledger both accept such a directory: submit,
# inspect, read and every synchronous command work. Two later checks then refuse it:
#
# * `run-job` asks the optional controls store for a policy. The check of the
#   Catalog root itself fails although no control was ever configured, so an
#   ordinary Job can never start. docs/contracts/job-controls-v1.md:
#   "Unconfigured Jobs preserve their historical descriptors, schema1, snapshots,
#   events and result bytes."
# * a native Job is claimed first and only then finds the original ledger root
#   "unsafe": the one Job attempt is spent (RUNNING, later LOST) without any work.
#
# Neither requirement is documented and neither is checked when the Job is queued.


@pytest.mark.parametrize("mode", [0o755, 0o775])
def test_run_job_accepts_the_catalog_directory_that_submit_accepted(tmp_path, capsys, mode):
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    jobs.chmod(mode)
    submitted = main(
        [
            "submit-comparison-job",
            "0" * 64,
            "--input-root",
            str(tmp_path / "input"),
            "--source-evidence",
            "source",
            "--runs",
            str(tmp_path / "runs"),
            "--expected-bundle-id",
            "1" * 64,
            "--expected-report-id",
            "2" * 64,
            "--jobs",
            str(jobs),
        ]
    )
    job = json.loads(capsys.readouterr().out)
    assert submitted == 0 and job["state"] == "QUEUED"
    assert main(["inspect-job-resources", job["job_id"], "--jobs", str(jobs)]) == 0
    capsys.readouterr()
    code = main(["run-job", job["job_id"], "--jobs", str(jobs)])
    printed = capsys.readouterr()
    # The synthetic evidence does not exist: a started worker reports FAILED.
    assert (code, printed.err) == (0, "")
    assert json.loads(printed.out)["state"] == "FAILED"


@pytest.mark.parametrize("mode", [0o755, 0o775])
def test_native_job_is_not_spent_on_a_ledger_directory_mode(
    reduction_case, native_job_root, tmp_path, monkeypatch, mode
):
    value = reduction_case
    spec, store, _ = queued(value, native_job_root)
    monkeypatch.setattr(job_reduction, "require_native_runtime", lambda: None)
    (value.case.root / "runs").chmod(mode)
    protocol = value.prepared.materialization.source.validation.protocol
    slots = value.ledger.list_reservations(protocol)  # the ledger itself accepts the mode
    try:
        run_job(store, spec.spec_id, _worker_command=saved_worker(value, tmp_path))
    except JobStoreError as error:
        assert value.ledger.list_reservations(protocol) == slots
        # A refusal before the claim would be fine; a spent attempt is not.
        assert store.get(spec.spec_id)["state"] == "QUEUED", str(error)
    else:
        assert store.get(spec.spec_id)["state"] == "SUCCEEDED"


# `inspect-job` can call a Job that just succeeded COORDINATOR_LOST.
#
# docs/contracts/job-lifecycle-v1.md: "RUNNING with no active coordinator lock is
# COORDINATOR_LOST". The CLI reads the row first and probes the lock afterwards.
# When the coordinator commits its terminal and releases the lock between both
# reads, a stale RUNNING row is combined with a fresh "no coordinator" observation:
# a normally finished Job is reported as an orphan that needs reconciliation.
#
# The coordinator below is a real separate process on a real Catalog. Only the
# moment at which it may commit is controlled, to make the interleaving exact.


_COORDINATOR = """
import sys, time
from pathlib import Path
from tickwitness.infrastructure.job_supervisor import run_job
from tickwitness.infrastructure.sqlite_job_store import SqliteJobStore
ready, commit = Path(sys.argv[4]), Path(sys.argv[5])
class Gated(SqliteJobStore):
    def complete(self, *args, **kwargs):
        ready.touch()
        while not commit.exists():
            time.sleep(0.005)
        return super().complete(*args, **kwargs)
row = run_job(Gated(Path(sys.argv[1])), sys.argv[2],
              _worker_command=(sys.executable, '-I', '-B', sys.argv[3]))
assert row['state'] == 'SUCCEEDED'
"""


def test_a_job_that_finishes_during_inspection_is_never_reported_as_lost(
    reduction_case, tmp_path, tmp_path_factory, monkeypatch, capsys
):
    comparison, request = _comparison_case(reduction_case)
    store, queued = _queued(tmp_path_factory.mktemp("inspect") / "case", request=request)
    job_id = queued["job_id"]
    worker = _command(
        tmp_path,
        f"emit('job_result_v1',1,export=json.loads({comparison.export_bytes.decode()!r}))\n",
    )[-1]
    ready, commit = tmp_path / "ready", tmp_path / "commit"
    coordinator = subprocess.Popen(
        [
            sys.executable,
            "-B",
            "-c",
            _COORDINATOR,
            str(store.root),
            job_id,
            worker,
            str(ready),
            str(commit),
        ]
    )
    try:
        _wait_for(ready.exists)
        assert store.get(job_id)["state"] == "RUNNING"
        actual = SqliteJobStore.coordinator_active

        def finished_meanwhile(self):
            commit.touch()
            assert coordinator.wait(timeout=20) == 0
            return actual(self)

        monkeypatch.setattr(SqliteJobStore, "coordinator_active", finished_meanwhile)
        assert main(["inspect-job", job_id, "--jobs", str(store.root)]) == 0
        view = json.loads(capsys.readouterr().out)
    finally:
        commit.touch()
        if coordinator.poll() is None:
            coordinator.kill()
        coordinator.wait(timeout=15)
    assert store.get(job_id)["state"] == "SUCCEEDED"
    assert view["state"] in {"RUNNING", "SUCCEEDED"}, view["state"]


# A read-only `inspect-job` can make a free Catalog refuse a coordinator.
#
# `SqliteJobStore.coordinator_active` answers "is a coordinator active?" by taking
# the shared flock on coordinator.lock for a moment. `coordinator()` takes the
# exclusive flock with exactly one nonblocking attempt. If both coincide, submit,
# run, retry or reconcile is refused with exit 9 "Another coordinator owns this
# catalog" although no coordinator exists: a reader changed what a writer may do.
#
# docs/contracts/job-lifecycle-v1.md: inspection is read-only; exit 9 means a real
# ownership/version/terminal/read-busy conflict. With two real processes and no
# patching, 1377 of 20000 coordinator starts were refused while another process
# only probed.


def _submit(tmp_path, run_id):
    return main(
        [
            "submit-comparison-job",
            run_id,
            "--input-root",
            str(tmp_path / "input"),
            "--source-evidence",
            "source",
            "--runs",
            str(tmp_path / "runs"),
            "--expected-bundle-id",
            "1" * 64,
            "--expected-report-id",
            "2" * 64,
            "--jobs",
            str(tmp_path / "jobs"),
        ]
    )


@pytest.mark.parametrize("operation", [fcntl.LOCK_EX, fcntl.LOCK_SH])
def test_a_lock_on_the_directory_never_refuses_an_existing_catalog(
    tmp_path, monkeypatch, capsys, operation
):
    # `flock /srv/jobs tickwitness submit-comparison-job ... --jobs /srv/jobs` holds such a
    # lock while the command runs. Only the creation of a new Catalog needs it itself.
    assert _submit(tmp_path, "0" * 64) == 0
    monkeypatch.setattr(sqlite_job_store, "_BUSY_TIMEOUT_SECONDS", 0.2)
    directory = os.open(tmp_path / "jobs", os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(directory, operation)
        assert _submit(tmp_path, "3" * 64) == 0, capsys.readouterr().err
    finally:
        os.close(directory)


@pytest.mark.parametrize("command", ["reconcile-jobs", "inspect-job", "run-job"])
def test_a_reader_never_calls_a_catalog_in_creation_damaged(tmp_path, monkeypatch, capsys, command):
    # The first submission creates an empty file and then commits the schema into it.
    monkeypatch.setattr(sqlite_job_store, "_BUSY_TIMEOUT_SECONDS", 0.2)
    actual, seen = SqliteJobStore._commit, []

    def commit(connection):
        if not seen:
            job = [] if command == "reconcile-jobs" else ["0" * 64]
            seen.append(main([command, *job, "--jobs", str(tmp_path / "jobs")]))
        return actual(connection)

    monkeypatch.setattr(SqliteJobStore, "_commit", staticmethod(commit))
    assert _submit(tmp_path, "0" * 64) == 0
    assert seen == [9], capsys.readouterr().err


def test_inspection_does_not_refuse_a_concurrent_submission(tmp_path, monkeypatch, capsys):
    assert _submit(tmp_path, "0" * 64) == 0
    job = json.loads(capsys.readouterr().out)
    codes, started, attempted = [], [], threading.Event()
    second = threading.Thread(target=lambda: codes.append(_submit(tmp_path, "3" * 64)))

    def flock(descriptor, operation):
        try:
            result = fcntl.flock(descriptor, operation)
        except BlockingIOError:
            attempted.set()
            raise
        if operation == fcntl.LOCK_SH | fcntl.LOCK_NB and not started:
            # The reader is exactly between its probe and its release. Another
            # terminal submits a Job now; nobody coordinates this Catalog. The
            # reader goes on as soon as the submission made its first attempt.
            started.append(True)
            second.start()
            attempted.wait(5)
        return result

    names = ("LOCK_EX", "LOCK_SH", "LOCK_NB", "LOCK_UN")
    monkeypatch.setattr(
        sqlite_job_store,
        "fcntl",
        SimpleNamespace(flock=flock, **{name: getattr(fcntl, name) for name in names}),
    )
    assert main(["inspect-job", job["job_id"], "--jobs", str(tmp_path / "jobs")]) == 0
    if not started:  # a fixed reader may no longer lock at all
        second.start()
    second.join(30)
    assert codes == [0], capsys.readouterr().err


# Two parallel first submissions: one is told that the Catalog is damaged.
#
# `submit-comparison-job` / `submit-reduction-job` create the Catalog. While one
# process creates it, a second submission sees only coordinator.lock, or an empty
# catalog.sqlite3, and reports exit 3 with "Partial job catalog cannot be reset
# implicitly" or "Job catalog SQLite header is invalid" for a healthy Catalog.
#
# docs/contracts/job-lifecycle-v1.md: exit 3 is Catalog/integrity/uncertain IO,
# exit 9 is ownership/busy. The user of the losing command has to believe that the
# new Catalog is broken. With two real CLI processes and no patching this happened
# in 14 of 60 simultaneous first submissions.


@pytest.mark.parametrize("moment", ["lock_file_created", "database_file_created"])
def test_parallel_first_submission_never_reports_a_damaged_catalog(
    tmp_path, monkeypatch, capsys, moment
):
    codes, started = [], []
    second = threading.Thread(target=lambda: codes.append(_submit(tmp_path, "3" * 64)))
    name = "coordinator" if moment == "lock_file_created" else "_commit"
    actual = getattr(SqliteJobStore, name)

    def paused(*args, **kwargs):
        if not started:
            # The first submission is in the middle of creating the Catalog. The
            # second one may wait, succeed later or report "busy", nothing else.
            started.append(True)
            second.start()
            second.join(1.0)
        return actual(*args, **kwargs)

    monkeypatch.setattr(
        SqliteJobStore, name, paused if name == "coordinator" else staticmethod(paused)
    )
    assert _submit(tmp_path, "0" * 64) == 0
    second.join(30)
    printed = capsys.readouterr()
    assert codes[0] in {0, 9}, printed.err


# `--jobs //dir` is refused and leaves an unusable half-made Catalog.
#
# `--jobs "$ROOT/jobs"` with ROOT=/ gives //jobs. On Linux and macOS that is the
# same directory as /jobs, pathlib keeps the two slashes, and every other path
# option accepts them. The Job store builds "file:" + path for SQLite, and
# "file://jobs/..." means host "jobs": sqlite3 answers "invalid uri authority".
#
# * A new Catalog: coordinator.lock and an empty catalog.sqlite3 were already
#   created, so the corrected command /dir fails for ever with exit 3.
# * An existing healthy Catalog cannot be read through that path.
#
# A directory name that is not valid UTF-8 fails in the same expression with an
# uncaught UnicodeEncodeError (traceback, exit 1) and leaves the same half-made
# Catalog.


def _submit_with_jobs(tmp_path, jobs):
    return main(
        [
            "submit-comparison-job",
            "0" * 64,
            "--input-root",
            str(tmp_path / "input"),
            "--source-evidence",
            "source",
            "--runs",
            str(tmp_path / "runs"),
            "--expected-bundle-id",
            "1" * 64,
            "--expected-report-id",
            "2" * 64,
            "--jobs",
            jobs,
        ]
    )


def test_two_leading_slashes_never_leave_an_unusable_catalog(tmp_path, capsys):
    jobs = str(tmp_path / "jobs")
    _submit_with_jobs(tmp_path, "/" + jobs)  # accepting or refusing the spelling are both fine
    capsys.readouterr()
    assert _submit_with_jobs(tmp_path, jobs) == 0, capsys.readouterr().err


def test_two_leading_slashes_read_the_same_existing_catalog(tmp_path, capsys):
    jobs = str(tmp_path / "jobs")
    assert _submit_with_jobs(tmp_path, jobs) == 0
    job = json.loads(capsys.readouterr().out)
    code = main(["inspect-job", job["job_id"], "--jobs", "/" + jobs])
    printed = capsys.readouterr()
    assert (code, printed.err) == (0, "")
    assert json.loads(printed.out)["state"] == "QUEUED"


def test_undecodable_directory_name_gets_a_typed_answer(tmp_path, capsys):
    jobs = tmp_path / "jobs-\udcff"  # how Python presents the byte 0xFF in argv
    try:
        code = _submit_with_jobs(tmp_path, str(jobs))
    except UnicodeEncodeError as error:
        pytest.fail(f"traceback instead of a typed refusal: {error}")
    assert code in {0, 2, 3}


# A symlink loop in a path option ends in a traceback with exit 1.
#
# `cli_jobs._disjoint` and the native overlap checks call Path.resolve(). On
# Python 3.12 (the pinned version) resolve() raises RuntimeError for a symlink
# loop. The CLI maps no RuntimeError, so submit-comparison-job and
# submit-reduction-job print a traceback and exit 1 instead of a JSON refusal
# with exit 2 or 3.


@pytest.mark.parametrize(
    ("command", "option"),
    [
        *(("submit-comparison-job", item) for item in ("--runs", "--input-root", "--jobs")),
        *(("submit-reduction-job", item) for item in ("--runs", "--input-root", "--jobs")),
        ("submit-reduction-job", "preparation"),
    ],
)
def test_symlink_loop_is_a_typed_refusal(tmp_path, capsys, command, option):
    loop = tmp_path / "loop"
    loop.symlink_to(loop)
    options = {
        "--input-root": str(tmp_path / "input"),
        "--runs": str(tmp_path / "runs"),
        "--jobs": str(tmp_path / "jobs"),
        "--source-evidence": "source",
        "--expected-bundle-id": "1" * 64,
        "--expected-report-id": "2" * 64,
    }
    if command == "submit-reduction-job":
        options["--expected-preparation-id"] = "3" * 64
    positional = "0" * 64 if command == "submit-comparison-job" else str(tmp_path / "prepared")
    if option == "preparation":
        positional = str(loop)
    else:
        options[option] = str(loop)
    arguments = [command, positional, *(item for pair in options.items() for item in pair)]
    try:
        code = main(arguments)
    except RuntimeError as error:
        pytest.fail(f"traceback instead of a typed refusal: {error}")
    assert code in {2, 3}
    assert '"error"' in capsys.readouterr().err
