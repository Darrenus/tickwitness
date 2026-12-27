"""A cached named-zero sample is injected; unlink and fresh ENOENT are real OS facts.

These tests do not reproduce a kernel lookup's internal timing or authenticate a
SQLite writer. Every observation remains refused before a reader SQL connection.
"""

import errno
import json
import os
import sqlite3
import stat
from contextlib import contextmanager

import pytest
from test_job_journal_races import real_journal
from test_sqlite_job_store import NOW, tree
from test_sqlite_job_store import job_case as job_case

from tickwitness.application.jobs import JobConflictError, JobStoreError
from tickwitness.infrastructure.sqlite_job_store import SqliteJobStore

JOURNAL = "catalog.sqlite3-journal"


def queued(value):
    with value.store.coordinator():
        return value.store.submit(value.spec, now_ns=NOW)


def facts(info):
    return {
        "device": info.st_dev,
        "inode": info.st_ino,
        "mode": stat.S_IFMT(info.st_mode),
        "nlink": info.st_nlink,
    }


def named_zero_sample(
    patch,
    root,
    writer,
    phase,
    *,
    replacement=None,
    fresh_errno=None,
    held_errno=None,
    after_cached=None,
):
    """Inject one named sample obtained from the actual unlinked held descriptor.

    A real writer COMMIT removes the rollback journal. We deliberately return its
    real fstat result for the first named stat, rather than pretending to force
    the operating system to return that result from a concurrent name lookup.
    """
    actual_open, actual_stat, actual_fstat = os.open, os.stat, os.fstat
    observed = {
        "opened": False,
        "commits": 0,
        "named_sample_injected": False,
        "fresh_named_calls": 0,
        "fresh_actual_ENOENT": 0,
        "held_rechecks": 0,
        "reader_sqlite_connects": 0,
    }

    def commit_once():
        assert observed["commits"] == 0
        initial = actual_fstat(observed["descriptor"])
        assert stat.S_ISREG(initial.st_mode) and initial.st_nlink == 1
        observed["before_commit"] = facts(initial)
        writer.commit()
        observed["commits"] += 1
        assert not writer.in_transaction
        with pytest.raises(FileNotFoundError) as missing:
            actual_stat(JOURNAL, dir_fd=observed["root_fd"], follow_symlinks=False)
        assert missing.value.errno == errno.ENOENT
        held = actual_fstat(observed["descriptor"])
        assert stat.S_ISREG(held.st_mode) and held.st_nlink == 0
        assert (held.st_dev, held.st_ino) == (initial.st_dev, initial.st_ino)
        observed["after_commit_held"] = facts(held)
        if replacement is not None:
            replacement()
        observed["after_boundary"] = tree(root)

    def opened(name, flags, *args, **kwargs):
        descriptor = actual_open(name, flags, *args, **kwargs)
        if name == JOURNAL and kwargs.get("dir_fd") is not None:
            assert not observed["opened"]
            observed.update(opened=True, descriptor=descriptor, root_fd=kwargs["dir_fd"])
            if phase == "initial_fstat":
                commit_once()
        return descriptor

    def statted(name, *args, **kwargs):
        if name == JOURNAL and kwargs.get("dir_fd") is not None and observed["opened"]:
            assert kwargs.get("follow_symlinks") is False
            if not observed["named_sample_injected"]:
                if phase == "final_named":
                    commit_once()
                snapshot = actual_fstat(observed["descriptor"])
                assert stat.S_ISREG(snapshot.st_mode) and snapshot.st_nlink == 0
                observed["injected_named_snapshot"] = facts(snapshot)
                observed["named_sample_injected"] = True
                if after_cached is not None:
                    after_cached(observed)
                print(
                    "injected_real_fd_named_zero_sample_v1 "
                    + json.dumps(
                        {
                            "phase": phase,
                            "named_stat_return_was_injected": True,
                            "real_unlink_observed": True,
                            "before_commit": observed["before_commit"],
                            "held_after_commit": observed["after_commit_held"],
                            "injected_named_snapshot": observed["injected_named_snapshot"],
                            "kernel_internal_lookup_timing_reproduced": False,
                            "held_descriptor_rebinding_performed": after_cached is not None,
                            "held_after_rebinding": observed.get("held_after_rebinding"),
                        },
                        sort_keys=True,
                    )
                )
                return snapshot
            observed["fresh_named_calls"] += 1
            if fresh_errno is not None:
                error = OSError(fresh_errno, "Declared fresh-name validation failure", JOURNAL)
                observed["fresh_error"] = error
                raise error
            try:
                current = actual_stat(name, *args, **kwargs)
            except FileNotFoundError as error:
                observed["fresh_actual_ENOENT"] += 1
                observed["fresh_missing"] = error
                raise
            observed["fresh_current"] = facts(current)
            return current
        return actual_stat(name, *args, **kwargs)

    def fstatted(descriptor):
        if descriptor == observed.get("descriptor") and observed["named_sample_injected"]:
            observed["held_rechecks"] += 1
            if held_errno is not None:
                error = OSError(held_errno, "Declared held-descriptor validation failure", JOURNAL)
                observed["held_error"] = error
                raise error
        return actual_fstat(descriptor)

    def no_reader_connection(*args, **kwargs):
        observed["reader_sqlite_connects"] += 1
        raise AssertionError("Unstable preflight must never open a reader SQL connection")

    patch.setattr(os, "open", opened)
    patch.setattr(os, "stat", statted)
    patch.setattr(os, "fstat", fstatted)
    patch.setattr(sqlite3, "connect", no_reader_connection)
    return observed


def assert_closed_and_refused(observed):
    assert observed["reader_sqlite_connects"] == 0
    assert observed["commits"] == 1
    with pytest.raises(OSError) as closed:
        os.fstat(observed["descriptor"])
    assert closed.value.errno == errno.EBADF


@contextmanager
def observed_boundary(monkeypatch, root, writer, phase, **options):
    observed = None
    try:
        with monkeypatch.context() as patch:
            observed = named_zero_sample(patch, root, writer, phase, **options)
            yield observed
    finally:
        if observed is not None:
            assert_closed_and_refused(observed)


@pytest.mark.parametrize("phase", ["initial_fstat", "final_named"])
@pytest.mark.parametrize("method", ["get", "events", "result"])
def test_same_zero_link_snapshot_then_enoent_refuses_read_as_conflict(
    job_case, monkeypatch, phase, method
):
    value = job_case
    original = queued(value)
    history = value.store.events(value.spec.spec_id)
    reader = SqliteJobStore(value.root, create=False)
    with real_journal(value.root) as writer:
        with (
            observed_boundary(monkeypatch, value.root, writer, phase) as observed,
            pytest.raises(JobConflictError, match="read is busy; retry read") as caught,
        ):
            getattr(reader, method)(value.spec.spec_id)
        assert observed["named_sample_injected"] is True
        assert observed["held_rechecks"] == 1
        assert observed["fresh_named_calls"] == observed["fresh_actual_ENOENT"] == 1
        assert caught.value.__cause__ is observed["fresh_missing"]
        assert caught.value.code == "job_conflict" and caught.value.exit_code == 9
        assert tree(value.root) == observed["after_boundary"]
    assert reader.get(value.spec.spec_id) == original
    assert reader.events(value.spec.spec_id) == history
    assert reader.result(value.spec.spec_id) is None
    assert tree(value.root) == observed["after_boundary"]


@pytest.mark.parametrize("phase", ["initial_fstat", "final_named"])
@pytest.mark.parametrize("entry", ["regular", "symlink", "hardlink", "fifo", "directory"])
def test_current_name_after_injected_zero_sample_is_not_an_absence_conflict(
    job_case, monkeypatch, phase, entry
):
    value = job_case
    queued(value)
    reader = SqliteJobStore(value.root, create=False)
    journal = value.root / JOURNAL
    outside = value.root.parent / "protected-named-zero-target"
    outside.write_bytes(b"protected target bytes")

    def replacement():
        if entry == "regular":
            journal.write_bytes(b"present replacement remains untrusted")
        elif entry == "symlink":
            journal.symlink_to(outside)
        elif entry == "hardlink":
            os.link(outside, journal)
        elif entry == "fifo":
            os.mkfifo(journal)
        else:
            journal.mkdir()

    with real_journal(value.root) as writer:
        with (
            observed_boundary(
                monkeypatch, value.root, writer, phase, replacement=replacement
            ) as observed,
            pytest.raises(JobStoreError) as caught,
        ):
            reader.get(value.spec.spec_id)
        assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
        assert observed["fresh_actual_ENOENT"] == 0
        assert tree(value.root) == observed["after_boundary"]
    assert outside.read_bytes() == b"protected target bytes"
    assert journal.exists() or journal.is_symlink()


@pytest.mark.parametrize("failure_errno", [errno.ENOENT, errno.EIO])
def test_held_descriptor_failure_after_named_zero_is_never_named_absence(
    job_case, monkeypatch, failure_errno
):
    value = job_case
    queued(value)
    reader = SqliteJobStore(value.root, create=False)
    with real_journal(value.root) as writer:
        with (
            observed_boundary(
                monkeypatch, value.root, writer, "final_named", held_errno=failure_errno
            ) as observed,
            pytest.raises(JobStoreError) as caught,
        ):
            reader.get(value.spec.spec_id)
        assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
        assert observed["fresh_named_calls"] == 0
        if observed["held_rechecks"]:
            assert observed["held_rechecks"] == 1
            assert caught.value.__cause__ is observed["held_error"]


@pytest.mark.parametrize(
    "failure_errno", [errno.EACCES, errno.EPERM, errno.EIO, errno.ELOOP, errno.ENOTDIR]
)
def test_non_ENOENT_fresh_named_failure_retains_strict_IO_refusal(
    job_case, monkeypatch, failure_errno
):
    value = job_case
    queued(value)
    reader = SqliteJobStore(value.root, create=False)
    with real_journal(value.root) as writer:
        with (
            observed_boundary(
                monkeypatch, value.root, writer, "final_named", fresh_errno=failure_errno
            ) as observed,
            pytest.raises(JobStoreError) as caught,
        ):
            reader.get(value.spec.spec_id)
        assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
        if observed["fresh_named_calls"]:
            assert observed["fresh_named_calls"] == 1
            assert caught.value.__cause__ is observed["fresh_error"]


@pytest.mark.parametrize("phase", ["initial_fstat", "final_named"])
def test_writer_preflight_never_uses_readonly_named_zero_absence_route(
    job_case, monkeypatch, phase
):
    value = job_case
    queued(value)
    with value.store.coordinator(), real_journal(value.root) as writer:
        with (
            observed_boundary(monkeypatch, value.root, writer, phase) as observed,
            pytest.raises(JobStoreError) as caught,
            value.store._connection(write=True),
        ):
            pytest.fail("Writer instability must not yield a connection")
        assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
        assert observed["fresh_named_calls"] == 0


@pytest.mark.parametrize("shape", ["linked_regular", "unlinked_other_regular", "unlinked_fifo"])
def test_actual_rebound_held_descriptor_is_not_original_zero_link_journal(
    job_case, monkeypatch, shape
):
    value = job_case
    queued(value)
    reader = SqliteJobStore(value.root, create=False)
    other = value.root.parent / "different-held-descriptor"
    if shape == "unlinked_fifo":
        os.mkfifo(other)
    else:
        other.write_bytes(b"different held inode")
    other_fd = os.open(other, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        if shape != "linked_regular":
            other.unlink()

        def rebound(observed):
            # This is real descriptor rebinding, not fabricated fstat metadata.
            os.dup2(other_fd, observed["descriptor"])
            current = os.fstat(observed["descriptor"])
            observed["held_after_rebinding"] = facts(current)
            assert (current.st_dev, current.st_ino) != (
                observed["injected_named_snapshot"]["device"],
                observed["injected_named_snapshot"]["inode"],
            )
            if shape == "linked_regular":
                assert stat.S_ISREG(current.st_mode) and current.st_nlink == 1
            elif shape == "unlinked_other_regular":
                assert stat.S_ISREG(current.st_mode) and current.st_nlink == 0
            else:
                assert stat.S_ISFIFO(current.st_mode) and current.st_nlink == 0

        with real_journal(value.root) as writer:
            with (
                observed_boundary(
                    monkeypatch, value.root, writer, "final_named", after_cached=rebound
                ) as observed,
                pytest.raises(JobStoreError) as caught,
            ):
                reader.get(value.spec.spec_id)
            assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
            assert observed["fresh_named_calls"] == 0
    finally:
        os.close(other_fd)


@pytest.mark.parametrize(
    "name,flag",
    [
        (JOURNAL, False),
        ("catalog.sqlite3", True),
        ("coordinator.lock", True),
        ("different-journal", True),
        ("catalog.sqlite3-wal", True),
        ("catalog.sqlite3-shm", True),
    ],
)
def test_wrong_flag_or_name_cannot_gain_named_zero_read_conflict(job_case, monkeypatch, name, flag):
    value = job_case
    target = value.root / name
    if not target.exists():
        target.write_bytes(b"owned generic file fixture")
    actual_open, actual_stat, actual_fstat = os.open, os.stat, os.fstat
    observed = {"descriptor": None, "sampled": False, "fresh_named_calls": 0}

    def opened(path, flags, *args, **kwargs):
        descriptor = actual_open(path, flags, *args, **kwargs)
        if path == name and kwargs.get("dir_fd") is not None:
            observed["descriptor"] = descriptor
        return descriptor

    def statted(path, *args, **kwargs):
        if path == name and kwargs.get("dir_fd") is not None and observed["descriptor"] is not None:
            if not observed["sampled"]:
                os.unlink(path, dir_fd=kwargs["dir_fd"])
                sample = actual_fstat(observed["descriptor"])
                assert stat.S_ISREG(sample.st_mode) and sample.st_nlink == 0
                observed["sampled"] = True
                return sample  # Explicit named-snapshot injection from a real held FD.
            observed["fresh_named_calls"] += 1
        return actual_stat(path, *args, **kwargs)

    with value.store._root_fd() as root_fd:
        with monkeypatch.context() as patch:
            patch.setattr(os, "open", opened)
            patch.setattr(os, "stat", statted)
            with (
                pytest.raises(JobStoreError) as caught,
                value.store._regular(root_fd, name, transient_journal=flag),
            ):
                pass
        assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
        assert observed["sampled"] is True
        assert observed["fresh_named_calls"] == 0
        with pytest.raises(OSError) as closed:
            actual_fstat(observed["descriptor"])
        assert closed.value.errno == errno.EBADF


@pytest.mark.parametrize("suffix", ["-wal", "-shm"])
def test_forbidden_sidecar_still_refuses_before_optional_journal_observation(
    job_case, monkeypatch, suffix
):
    value = job_case
    queued(value)
    reader = SqliteJobStore(value.root, create=False)
    (value.root / ("catalog.sqlite3" + suffix)).write_bytes(b"forbidden sidecar fixture")
    before = tree(value.root)
    observed = {"sqlite_connects": 0}

    def no_observer(*args, **kwargs):
        observed["sqlite_connects"] += 1
        raise AssertionError("WAL/shm must be refused before SQLite observer open")

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", no_observer)
        with pytest.raises(JobStoreError, match="WAL sidecar") as caught:
            reader.get(value.spec.spec_id)
    assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
    assert observed["sqlite_connects"] == 0
    assert tree(value.root) == before
