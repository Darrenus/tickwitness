"""One original Job family keeps one outcome and stays usable across Catalogs, early ends and
readers.

The comment above each test describes the behaviour before its fix.
"""

import fcntl
import json
import os
import shutil
import signal
import time
from types import SimpleNamespace

import pytest
from conftest import experiment_case as experiment_case
from test_job_followup_supervisor import failed_parent, submit
from test_job_followups import commit
from test_job_supervisor import _command
from test_native_job_supervisor import native_job_root as native_job_root
from test_native_job_supervisor import queued, saved_worker
from test_reduction_execution import reduction_case as reduction_case

from tickwitness.application.jobs import JobConflictError, JobStoreError
from tickwitness.cli import main
from tickwitness.domain.evidence.run_records import digest, parse
from tickwitness.domain.jobs.contracts import build_followup_job_spec
from tickwitness.infrastructure import job_lineage, job_reduction, job_supervisor
from tickwitness.infrastructure.job_followups import find_committed_dispatch
from tickwitness.infrastructure.job_lineage import JobFamily
from tickwitness.infrastructure.job_reduction import prepare_native_job
from tickwitness.infrastructure.job_supervisor import run_job
from tickwitness.infrastructure.nautilus_replay import ReplayDependencyError
from tickwitness.infrastructure.sqlite_job_store import SqliteJobStore

# A stale or second Catalog reruns the ORIGINAL Job after its retry committed.
#
# docs/contracts/job-followups-v1.md: the shared family lock/journal "serializes
# current cooperating coordinators across Catalogs and stale backups"; "Any
# verified committed receipt or failure leads only to acknowledgment".
# docs/job-result-readout.md: a committed result must not be executed again.
#
# Scenario (every step is a public, documented operation):
# 1. Catalog A queues the original native Job; a backup copy of Catalog A is taken.
# 2. The original Job fails BEFORE reserving (optional engine unavailable).
# 3. `retry_from_origin_v1` child runs in Catalog A and commits a real outcome.
# 4. The backup Catalog (original still QUEUED), or a brand-new Catalog that got
#    the same descriptor, runs the original Job.
#
# Expected: no second execution/slot and the family's committed outcome stays
# readable. Before the fix: a second slot is consumed, a second distinct outcome is
# published and every later family lookup fails closed for ever.


def _family_with_committed_retry(value, root, tmp_path, monkeypatch):
    origin, store, _ = queued(value, root)
    shutil.copytree(root / "catalog", root / "catalog-backup")

    def unavailable():
        raise ReplayDependencyError("engine_unavailable", "Controlled missing optional runtime")

    monkeypatch.setattr(job_reduction, "require_native_runtime", unavailable)
    assert run_job(store, origin.spec_id)["failure"]["code"] == "engine_unavailable"
    monkeypatch.setattr(job_reduction, "require_native_runtime", lambda: None)
    child, _ = submit(store, origin, origin.spec_id, "retry_from_origin_v1", "retry-a")
    command = saved_worker(value, tmp_path)
    assert run_job(store, child.spec_id, _worker_command=command)["state"] == "SUCCEEDED"
    return origin, child, store, command


def _other_catalog(root, origin, kind):
    if kind == "backup":
        return SqliteJobStore(root / "catalog-backup")
    store = SqliteJobStore(root / "catalog-second", create=True)
    with store.coordinator():
        store.submit(origin, now_ns=time.time_ns())
    return store


@pytest.mark.parametrize("kind", ["backup", "second"])
def test_other_catalog_cannot_execute_the_original_after_a_committed_retry(
    reduction_case, native_job_root, tmp_path, monkeypatch, capsys, kind
):
    value = reduction_case
    origin, child, store, command = _family_with_committed_retry(
        value, native_job_root, tmp_path, monkeypatch
    )
    protocol = value.prepared.materialization.source.validation.protocol
    slots = value.ledger.list_reservations(protocol)
    assert find_committed_dispatch(origin, JobFamily(origin).specs())[0] == child
    inspect = ["inspect-reduction-job", child.spec_id, "--jobs", str(store.root)]
    assert main(inspect) == 0
    before = json.loads(capsys.readouterr().out)

    other = _other_catalog(native_job_root, origin, kind)
    row = run_job(other, origin.spec_id, _worker_command=command)
    assert row["state"] == "FAILED" and row["failure"]["code"] == "job_superseded_by_retry"

    code = main(inspect)
    printed = capsys.readouterr()
    after = value.ledger.list_reservations(protocol)
    assert (len(after) - len(slots), code, printed.err) == (0, 0, "")
    assert json.loads(printed.out) == before


def test_a_superseded_original_can_still_read_the_committed_outcome(
    reduction_case, native_job_root, tmp_path, monkeypatch
):
    origin, child, _, command = _family_with_committed_retry(
        reduction_case, native_job_root, tmp_path, monkeypatch
    )
    other = _other_catalog(native_job_root, origin, "backup")
    assert run_job(other, origin.spec_id, _worker_command=command)["state"] == "FAILED"
    recovery, _ = submit(other, origin, origin.spec_id, "acknowledge_committed_v1", "after-restore")
    assert run_job(other, recovery.spec_id)["state"] == "SUCCEEDED"
    assert parse(other.result(recovery.spec_id))["dispatch_job_id"] == child.spec_id


# One retry that ends before its family claim blocks every later retry.
#
# docs/contracts/job-followups-v1.md: a terminal retry Job is a valid parent
# ("Chains have at most 32 original/retry dispatches"), one successor per parent.
# The Catalog therefore forces the next retry to name the FAILED/LOST retry as its
# parent, but the family journal only knows retries that reached `claim_retry`.
#
# A retry that ended earlier (Ctrl-C while the evidence is verified, evidence
# volume not mounted, family lock busy) was never registered, consumed no slot and
# has no outcome. Its own retry is accepted by `retry-reduction-job` and then
# always refused by `run-job`: "Retry parent is not the current original-family
# leaf". The other paths are closed too: the same key returns the terminal Job,
# another key for the original parent is a sibling conflict.


MODE = "retry_from_origin_v1"


def _end_before_claim(kind, root, store, origin, first, monkeypatch):
    """End the first retry before `claim_retry` through a transient condition."""
    if kind == "unmounted_preparation":
        (root / "prepared").rename(root / "prepared-away")
        run_job(store, first.spec_id)
        (root / "prepared-away").rename(root / "prepared")
        return "FAILED"
    if kind == "ctrl_c_during_verification":

        def interrupted(spec):
            if store.get(first.spec_id)["state"] == "RUNNING":
                raise KeyboardInterrupt
            return prepare_native_job(spec)

        with monkeypatch.context() as patch:
            patch.setattr(job_supervisor, "prepare_native_job", interrupted)
            with pytest.raises(KeyboardInterrupt):
                run_job(store, first.spec_id)
    else:  # another coordinator (another Catalog) owns this original family now
        with JobFamily(origin).locked(), pytest.raises(JobConflictError, match="Another"):
            run_job(store, first.spec_id)
    with store.coordinator():
        store.reconcile_orphans(now_ns=time.time_ns())
    return "LOST"


@pytest.mark.parametrize(
    "kind", ["ctrl_c_during_verification", "unmounted_preparation", "busy_family"]
)
def test_a_retry_that_never_reached_the_family_journal_can_itself_be_retried(
    reduction_case, native_job_root, tmp_path, monkeypatch, kind
):
    value = reduction_case
    origin, store, _ = failed_parent(value, native_job_root, tmp_path, monkeypatch)
    protocol = value.prepared.materialization.source.validation.protocol
    slots = value.ledger.list_reservations(protocol)
    first, _ = submit(store, origin, origin.spec_id, MODE, "retry-1")
    ended = _end_before_claim(kind, native_job_root, store, origin, first, monkeypatch)
    assert store.get(first.spec_id)["state"] == ended
    # The early end consumed nothing and registered nothing; a slot is still free.
    assert value.ledger.list_reservations(protocol) == slots
    assert len(slots) < protocol.document["budget"]["max_attempts"]
    assert JobFamily(origin).specs() == (origin,)

    # The only successor the Catalog still permits is a retry of that retry.
    with pytest.raises(JobConflictError):
        submit(store, origin, origin.spec_id, MODE, "retry-2")
    second, queued = submit(store, origin, first.spec_id, MODE, "retry-2")
    assert queued["state"] == "QUEUED"
    row = run_job(store, second.spec_id, _worker_command=saved_worker(value, tmp_path))
    assert row["state"] == "SUCCEEDED"


@pytest.mark.parametrize("mode", [MODE, "acknowledge_committed_v1"])
@pytest.mark.parametrize("lost", ["journal", "claim"])
def test_an_incomplete_family_journal_never_hides_a_committed_outcome(
    reduction_case, native_job_root, tmp_path, monkeypatch, lost, mode
):
    """For example `cp -r backup/* runs/`, which leaves the hidden journal behind."""
    value = reduction_case
    origin, store, _ = failed_parent(value, native_job_root, tmp_path, monkeypatch)
    first, _ = submit(store, origin, origin.spec_id, MODE, "retry-1")
    command = saved_worker(value, tmp_path)
    assert run_job(store, first.spec_id, _worker_command=command)["state"] == "SUCCEEDED"
    protocol = value.prepared.materialization.source.validation.protocol
    slots = value.ledger.list_reservations(protocol)
    journal = value.case.root / "runs" / ".job-followups"
    if lost == "journal":
        shutil.rmtree(journal)
    else:
        (journal / origin.spec_id / f"{origin.spec_id}.json").unlink()

    second, _ = submit(store, origin, first.spec_id, mode, "second")
    assert run_job(store, second.spec_id, _worker_command=command)["state"] == "SUCCEEDED"
    resolution = parse(store.result(second.spec_id))
    assert (resolution["action"], resolution["dispatch_job_id"]) == (
        "acknowledged_committed",
        first.spec_id,
    )
    assert value.ledger.list_reservations(protocol) == slots


def test_recovery_and_inspection_find_a_retry_that_only_the_catalog_knows(
    reduction_case, native_job_root, tmp_path, monkeypatch, capsys
):
    # Both looked at the journal only: "no committed outcome", although the retry had one.
    value = reduction_case
    origin, child, store, _ = _family_with_committed_retry(
        value, native_job_root, tmp_path, monkeypatch
    )
    outcome = parse(store.result(child.spec_id))["outcome"]
    shutil.rmtree(value.case.root / "runs" / ".job-followups")
    assert main(["inspect-reduction-job", child.spec_id, "--jobs", str(store.root)]) == 0
    seen = json.loads(capsys.readouterr().out)
    assert (seen["committed_dispatch_job_id"], seen["outcome"]) == (child.spec_id, outcome)
    assert seen["registered_dispatch_job_ids"] == [origin.spec_id]

    recovery, _ = submit(store, origin, origin.spec_id, "acknowledge_committed_v1", "recover")
    assert run_job(store, recovery.spec_id)["state"] == "SUCCEEDED"
    resolution = parse(store.result(recovery.spec_id))
    assert (resolution["dispatch_job_id"], resolution["outcome"]) == (child.spec_id, outcome)


@pytest.mark.parametrize("mode", [MODE, "acknowledge_committed_v1"])
def test_different_outcomes_of_journal_and_catalog_are_refused(
    reduction_case, native_job_root, tmp_path, monkeypatch, mode
):
    # The search ended at the first outcome, so the other one was acknowledged for the retry.
    value = reduction_case
    origin, child, store, command = _family_with_committed_retry(
        value, native_job_root, tmp_path, monkeypatch
    )
    shutil.rmtree(value.case.root / "runs" / ".job-followups")
    older = _other_catalog(native_job_root, origin, "backup")
    assert run_job(older, origin.spec_id, _worker_command=command)["state"] == "SUCCEEDED"
    after, _ = submit(store, origin, child.spec_id, mode, "after")
    row = run_job(store, after.spec_id, _worker_command=command)
    assert row["state"] == "FAILED" and "multiple distinct" in row["failure"]["message"]


@pytest.mark.parametrize("moment", ["temporary_written", "claim_linked"])
def test_a_coordinator_killed_while_it_registers_a_retry_does_not_block_the_family(
    reduction_case, native_job_root, tmp_path, monkeypatch, moment
):
    # Its temporary file was "an unknown entry" for every later retry, recovery and reader.
    value = reduction_case
    origin, store, _ = failed_parent(value, native_job_root, tmp_path, monkeypatch)
    first, _ = submit(store, origin, origin.spec_id, MODE, "retry-1")
    coordinator = os.fork()
    if coordinator == 0:  # a real process that really dies; no cleanup runs
        actual = os.link

        def killed(source, target, **options):
            if target != origin.spec_id + ".json" or moment == "claim_linked":
                actual(source, target, **options)
            if target == origin.spec_id + ".json":
                os.kill(os.getpid(), signal.SIGKILL)

        os.link = killed
        try:
            run_job(store, first.spec_id)
        finally:
            os._exit(99)
    assert os.waitpid(coordinator, 0)[1] == signal.SIGKILL
    journal = value.case.root / "runs" / ".job-followups" / origin.spec_id
    assert len(list(journal.glob(".pending-*"))) == 1
    registered = (origin, first) if moment == "claim_linked" else (origin,)
    assert JobFamily(origin).specs() == registered  # a reader needs no lock and removes nothing
    assert len(list(journal.glob(".pending-*"))) == 1

    with store.coordinator():
        store.reconcile_orphans(now_ns=time.time_ns())
    second, _ = submit(store, origin, first.spec_id, MODE, "retry-2")
    command = saved_worker(value, tmp_path)
    assert run_job(store, second.spec_id, _worker_command=command)["state"] == "SUCCEEDED"
    assert JobFamily(origin).specs() == (origin, first, second)
    assert not list(journal.glob(".pending-*"))


def test_a_second_link_of_a_claim_without_an_unfinished_write_is_still_refused(
    reduction_case, native_job_root, tmp_path, monkeypatch
):
    value = reduction_case
    origin, _child, _store, _ = _family_with_committed_retry(
        value, native_job_root, tmp_path, monkeypatch
    )
    journal = value.case.root / "runs" / ".job-followups" / origin.spec_id
    os.link(journal / f"{origin.spec_id}.json", tmp_path / "alias")
    with pytest.raises(JobStoreError, match="unaliased"):
        JobFamily(origin).specs()


def test_a_restored_catalog_cannot_run_a_retry_that_already_has_a_successor(
    reduction_case, native_job_root, tmp_path, monkeypatch
):
    value = reduction_case
    origin, store, _ = failed_parent(value, native_job_root, tmp_path, monkeypatch)
    first, _ = submit(store, origin, origin.spec_id, MODE, "retry-1")
    shutil.copytree(native_job_root / "catalog", native_job_root / "catalog-backup")
    _end_before_claim("busy_family", native_job_root, store, origin, first, monkeypatch)
    second, _ = submit(store, origin, first.spec_id, MODE, "retry-2")
    crash = _command(tmp_path, "emit('job_heartbeat_v1',1)\nsys.exit(7)\n")
    assert run_job(store, second.spec_id, _worker_command=crash)["state"] == "FAILED"
    protocol = value.prepared.materialization.source.validation.protocol
    slots = value.ledger.list_reservations(protocol)
    stale = SqliteJobStore(native_job_root / "catalog-backup")
    row = run_job(stale, first.spec_id, _worker_command=saved_worker(value, tmp_path))
    assert row["state"] == "FAILED" and row["failure"]["code"] == "job_superseded_by_retry"
    assert value.ledger.list_reservations(protocol) == slots


# Two first coordinators of one original Job can brick the family for ever.
#
# `JobFamily.locked` creates the directory and an empty `coordinator.lock`, syncs
# both, and only then takes the lock. The seal `origin.json` is written only by
# the process that created the directory. Interleaving (no crash, no damage):
#
#   A  mkdir family, create coordinator.lock, fsync file and directory ...
#   B  directory exists -> opens coordinator.lock, takes the lock
#   A  flock -> "Another coordinator owns this original Job family", A gives up
#   B  origin.json is missing -> integrity error, B gives up
#
# Nobody publishes origin.json any more, so every later original run, retry,
# recovery and inspection of this original Job fails with exit 3, although no
# research slot was consumed. docs/contracts/job-followups-v1.md promises
# that a busy family only "fails visibly" for the losing coordinator.


def test_two_first_coordinators_leave_a_usable_family(reduction_case, native_job_root, monkeypatch):
    origin, _, _ = queued(reduction_case, native_job_root)
    first, second = JobFamily(origin), JobFamily(origin)
    outcomes = {}
    actual_flock, actual_specs = fcntl.flock, JobFamily._specs
    paused = []

    def flock(descriptor, operation):
        # The first exclusive attempt belongs to A. B runs up to its own lock
        # ownership inside this window, exactly between A's fsync and A's flock.
        if operation == fcntl.LOCK_EX | fcntl.LOCK_NB and not paused:
            paused.append(descriptor)
            try:
                with second.locked():
                    outcomes["second"] = "owned"
            except JobStoreError as error:
                outcomes["second"] = str(error)
            if outcomes.get("first_refused"):
                raise BlockingIOError(11, "Resource temporarily unavailable")
        return actual_flock(descriptor, operation)

    def specs(self, directory):
        if self is second and "first_refused" not in outcomes:
            # B owns the lock right now: A's real nonblocking attempt is refused.
            try:
                actual_flock(paused[0], fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                outcomes["first_refused"] = True
        return actual_specs(self, directory)

    monkeypatch.setattr(
        job_lineage,
        "fcntl",
        SimpleNamespace(
            flock=flock, LOCK_EX=fcntl.LOCK_EX, LOCK_NB=fcntl.LOCK_NB, LOCK_UN=fcntl.LOCK_UN
        ),
    )
    monkeypatch.setattr(JobFamily, "_specs", specs)
    try:
        with first.locked():
            outcomes["first"] = "owned"
    except JobStoreError as error:
        outcomes["first"] = str(error)
    monkeypatch.undo()

    # The race may refuse one of them, but the family must stay usable.
    try:
        with JobFamily(origin).locked():
            after = JobFamily(origin).specs()
    except JobStoreError as error:
        pytest.fail(f"family is permanently unusable: {error} (race outcomes: {outcomes})")
    assert after == (origin,)


# A diagnosed evidence failure in a followup Job is recorded as LOST.
#
# docs/contracts/job-lifecycle-v1.md state diagram:
#     RUNNING --> FAILED: diagnosed worker or verification failure
#     RUNNING --> LOST:   lease expires or coordinator incarnation is lost
# and "Valid state operations, including a returned FAILED or LOST view, exit 0".
#
# `recover-reduction-job` / `retry-reduction-job` Jobs reread the committed
# outcome of their family. When that evidence is damaged the coordinator knows the
# exact cause, but the exception escapes: run-job exits 3, the Job stays RUNNING
# (shown as COORDINATOR_LOST) and the next command stores "Coordinator ownership
# was lost" as the permanent reason. The same kind of failure one call earlier
# (prepare_native_job) is stored correctly as FAILED with its message.


@pytest.mark.parametrize("mode", ["acknowledge_committed_v1", "retry_from_origin_v1"])
def test_damaged_family_outcome_is_stored_as_the_failure_of_the_followup(
    reduction_case, native_job_root, tmp_path, monkeypatch, capsys, mode
):
    value = reduction_case
    origin, store, _ = queued(value, native_job_root)
    monkeypatch.setattr(job_reduction, "require_native_runtime", lambda: None)
    run_job(store, origin.spec_id, _worker_command=saved_worker(value, tmp_path))
    receipt = store.result(origin.spec_id)
    followup, _ = submit(store, origin, origin.spec_id, mode, "after-damage")
    # Declared damage: the committed receipt's content object was deleted.
    (value.case.root / "runs" / "objects" / "sha256" / digest(receipt)).unlink()

    catalog = ["--jobs", str(store.root)]
    main(["run-job", followup.spec_id, *catalog])
    first = capsys.readouterr()
    assert "closure is missing" in first.out + first.err  # the cause was diagnosed
    main(["run-job", followup.spec_id, *catalog])  # any later coordinator settles the row
    capsys.readouterr()
    assert main(["inspect-job", followup.spec_id, *catalog]) == 0
    view = json.loads(capsys.readouterr().out)
    assert view["stored_state"] == "FAILED", view["failure"]
    assert "closure is missing" in view["failure"]["message"]


def test_two_committed_outcomes_are_the_stored_failure_of_every_followup(
    reduction_case, native_job_root, tmp_path, monkeypatch
):
    # An older version could leave this state behind: the original Job ran again from a
    # second Catalog. It reports the damage, but it can no longer be decided.
    value = reduction_case
    origin, store, _ = queued(value, native_job_root)
    monkeypatch.setattr(job_reduction, "require_native_runtime", lambda: None)
    run_job(store, origin.spec_id, _worker_command=saved_worker(value, tmp_path))
    other = build_followup_job_spec(origin, origin.spec_id, MODE, "from-another-catalog")
    family = JobFamily(origin)
    with family.locked():
        family.claim_retry(other)
    commit(value, prepare_native_job(origin), other, failure=True)
    for mode in ("acknowledge_committed_v1", MODE):
        followup, _ = submit(store, origin, origin.spec_id, mode, "later")
        row = run_job(store, followup.spec_id)
        assert row["state"] == "FAILED", row
        assert "multiple distinct committed outcomes" in row["failure"]["message"]


def test_a_repaired_journal_still_finds_its_job_queued(
    reduction_case, native_job_root, tmp_path, monkeypatch
):
    value = reduction_case
    origin, store, _ = queued(value, native_job_root)
    monkeypatch.setattr(job_reduction, "require_native_runtime", lambda: None)
    with JobFamily(origin).locked():
        pass
    journal = value.case.root / "runs" / ".job-followups"
    journal.chmod(0o770)
    with pytest.raises(JobStoreError, match="job-followups"):
        run_job(store, origin.spec_id)
    assert store.get(origin.spec_id)["state"] == "QUEUED"
    journal.chmod(0o700)
    command = saved_worker(value, tmp_path)
    assert run_job(store, origin.spec_id, _worker_command=command)["state"] == "SUCCEEDED"


# Reading a Job family while its coordinator publishes says "damaged".
#
# `inspect-reduction-job FOLLOWUP` reads runs/.job-followups/ORIGIN without a lock.
# A healthy coordinator that registers a retry shows, for the time of a few fsync
# calls, these states. The reader reports each of them as exit 3
# job_store_integrity_or_io_failure:
#
# * new directory without its seal   -> "No such file or directory: 'origin.json'"
# * origin.json with two links       -> "Family paths require ... unaliased regular files"
# * a `.pending-*` entry             -> "Family journal has an unknown entry"
# * a claim file with two links      -> the same, or (directory order decides)
#                                       "Family claim contains an invalid Job specification"
#
# The project already ruled on the same situation for the SQLite journal: a normal
# publication seen half-way is a retryable read conflict, exit 9, not an integrity
# failure (docs/adr/0040, 0054 and 0059, docs/contracts/job-lifecycle-v1.md).


@pytest.mark.parametrize(
    "moment",
    ["directory_without_seal", "origin_linked_twice", "claim_pending", "claim_linked_twice"],
)
def test_a_reader_never_calls_a_family_in_publication_damaged(
    reduction_case, native_job_root, tmp_path, monkeypatch, capsys, moment
):
    value = reduction_case
    origin, store, _ = queued(value, native_job_root)

    def unavailable():
        raise ReplayDependencyError("engine_unavailable", "Controlled missing optional runtime")

    monkeypatch.setattr(job_reduction, "require_native_runtime", unavailable)
    run_job(store, origin.spec_id)  # FAILED before any family metadata exists
    monkeypatch.setattr(job_reduction, "require_native_runtime", lambda: None)
    child, _ = submit(store, origin, origin.spec_id, "retry_from_origin_v1", "retry-a")
    inspect = ["inspect-reduction-job", child.spec_id, "--jobs", str(store.root)]
    observed = []

    def observe():
        if not observed:
            observed.append(None)
            capsys.readouterr()
            observed[0] = (main(inspect), capsys.readouterr().err)

    actual_publish, actual_link = JobFamily._publish, os.link
    publishing = []

    def publish(directory, name, raw):
        subject = "origin" if name == "origin.json" else "claim"
        if subject == "origin" and moment == "directory_without_seal":
            observe()
        publishing.append(subject)
        try:
            return actual_publish(directory, name, raw)
        finally:
            publishing.pop()

    def link(*args, **kwargs):
        if publishing == ["claim"] and moment == "claim_pending":
            observe()
        result = actual_link(*args, **kwargs)
        if publishing and moment == publishing[0] + "_linked_twice":
            observe()
        return result

    monkeypatch.setattr(JobFamily, "_publish", staticmethod(publish))
    monkeypatch.setattr(os, "link", link)
    row = run_job(store, child.spec_id, _worker_command=saved_worker(value, tmp_path))
    assert row["state"] == "SUCCEEDED"  # the family was healthy all the time
    code, message = observed[0]
    assert code in {0, 9}, message
