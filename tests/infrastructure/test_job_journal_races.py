"""Optional rollback-journal races refuse observations without weakening IO checks."""

import errno
import json
import os
import sqlite3
import stat
from contextlib import contextmanager

import pytest
from test_sqlite_job_store import NOW, tree
from test_sqlite_job_store import job_case as job_case

from tickwitness.application.jobs import JobConflictError, JobStoreError
from tickwitness.infrastructure.sqlite_job_store import SqliteJobStore

JOURNAL = "catalog.sqlite3-journal"
CATALOG = "catalog.sqlite3"


def queued(value):
    with value.store.coordinator():
        return value.store.submit(value.spec, now_ns=NOW)


@contextmanager
def real_journal(root):
    """A real transaction changes a header cookie and restores it before COMMIT."""
    connection = sqlite3.connect(root / CATALOG, isolation_level=None)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("PRAGMA user_version=2")
        connection.execute("PRAGMA user_version=1")
        assert (root / JOURNAL).is_file()
        assert (root / JOURNAL).stat().st_size > 0
        yield connection
    finally:
        if connection.in_transaction:
            connection.rollback()
        connection.close()


def commit_at_boundary(patch, root, connection, phase, *, after_unlink=None, stat_errno=None):
    """Commit at one preflight boundary, then delegate the actual failing syscall."""
    actual_open, actual_stat, actual_fstat = os.open, os.stat, os.fstat
    observed = {"opened": False, "commits": 0, "sqlite_connects": 0, "named_failures": []}

    def commit():
        assert observed["commits"] == 0
        assert (root / JOURNAL).is_file()
        connection.commit()
        assert not (root / JOURNAL).exists()
        observed["commits"] += 1
        observed["after_commit"] = tree(root)

    def opened(path, flags, *args, **kwargs):
        if path == JOURNAL and kwargs.get("dir_fd") is not None:
            if phase == "open":
                commit()
            descriptor = actual_open(path, flags, *args, **kwargs)
            observed["opened"] = True
            observed["descriptor"] = descriptor
            if phase == "fstat":
                before = actual_fstat(descriptor)
                assert stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                commit()
                after = actual_fstat(descriptor)
                assert stat.S_ISREG(after.st_mode) and after.st_nlink == 0
                assert (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino)
                with pytest.raises(FileNotFoundError) as missing:
                    actual_stat(path, dir_fd=kwargs["dir_fd"], follow_symlinks=False)
                assert missing.value.errno == errno.ENOENT and missing.value.filename == JOURNAL
                observed["zero_link_verified"] = True
                if after_unlink is not None:
                    after_unlink()
                observed["after_boundary"] = tree(root)
            return descriptor
        return actual_open(path, flags, *args, **kwargs)

    def statted(path, *args, **kwargs):
        if path == JOURNAL and kwargs.get("dir_fd") is not None and observed["opened"]:
            if phase == "restat":
                commit()
            elif stat_errno is not None:
                assert phase == "fstat" and kwargs.get("follow_symlinks") is False
                error = OSError(stat_errno, "Declared named zero-link journal IO failure", JOURNAL)
                observed["named_failures"].append(error)
                raise error
        return actual_stat(path, *args, **kwargs)

    def no_sqlite_observation(*args, **kwargs):
        observed["sqlite_connects"] += 1
        raise AssertionError("A conflicted preflight must not open or yield a SQLite observation")

    patch.setattr(os, "open", opened)
    patch.setattr(os, "stat", statted)
    patch.setattr(sqlite3, "connect", no_sqlite_observation)
    return observed


def assert_preflight_closed(observed):
    assert observed["sqlite_connects"] == 0
    if "descriptor" in observed:
        with pytest.raises(OSError) as closed:
            os.fstat(observed["descriptor"])
        assert closed.value.errno == errno.EBADF


def preflight_inventory(root):
    """Capture every flat fixture entry without following unsafe replacement types."""
    entries = {}
    with os.scandir(root) as children:
        for entry in children:
            info = entry.stat(follow_symlinks=False)
            payload = None
            if stat.S_ISREG(info.st_mode):
                payload = (root / entry.name).read_bytes()
            elif stat.S_ISLNK(info.st_mode):
                payload = os.readlink(entry.path)
            entries[entry.name] = (
                info.st_dev,
                info.st_ino,
                info.st_mode,
                info.st_nlink,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
                payload,
            )
    return entries


def change_at_boundary(patch, root, phase, change, *, name=JOURNAL):
    """Change a real opened name at first fstat or final no-follow named restat."""
    actual_open, actual_stat, actual_fstat = os.open, os.stat, os.fstat
    observed = {"opened": False, "changes": 0, "sqlite_connects": 0}

    def metadata(info):
        return {
            "device": info.st_dev,
            "inode": info.st_ino,
            "mode": info.st_mode,
            "nlink": info.st_nlink,
        }

    def changed(root_fd):
        assert observed["changes"] == 0
        before = actual_fstat(observed["descriptor"])
        assert stat.S_ISREG(before.st_mode) and before.st_nlink == 1
        observed["before"] = metadata(before)
        observed["changing"] = True
        change(root_fd)
        held = actual_fstat(observed["descriptor"])
        named = actual_stat(name, dir_fd=root_fd, follow_symlinks=False)
        observed["held"] = metadata(held)
        observed["named"] = metadata(named)
        observed["changes"] += 1
        observed["changing"] = False
        observed["after_boundary"] = preflight_inventory(root)
        report = {"phase": phase, "name": name}
        report.update({key: observed[key] for key in ("before", "held", "named")})
        print("journal_turnover_boundary_v1 " + json.dumps(report, sort_keys=True))

    def opened(path, flags, *args, **kwargs):
        if path == name and kwargs.get("dir_fd") is not None:
            assert not observed["opened"], "A refused preflight must not reopen the replacement"
            descriptor = actual_open(path, flags, *args, **kwargs)
            observed["opened"] = True
            observed["descriptor"] = descriptor
            if phase == "fstat":
                changed(kwargs["dir_fd"])
            return descriptor
        return actual_open(path, flags, *args, **kwargs)

    def statted(path, *args, **kwargs):
        if (
            path == name
            and kwargs.get("dir_fd") is not None
            and observed["opened"]
            and phase == "restat"
            and not observed["changes"]
            and not observed.get("changing")
        ):
            assert kwargs.get("follow_symlinks") is False
            changed(kwargs["dir_fd"])
        return actual_stat(path, *args, **kwargs)

    def no_sqlite_observation(*args, **kwargs):
        observed["sqlite_connects"] += 1
        raise AssertionError("An unstable preflight must not open or yield a SQLite observation")

    patch.setattr(os, "open", opened)
    patch.setattr(os, "stat", statted)
    patch.setattr(sqlite3, "connect", no_sqlite_observation)
    return observed


def assert_unlinked_regular_replacement(observed):
    before, held, named = (observed[key] for key in ("before", "held", "named"))
    assert observed["changes"] == 1
    assert stat.S_ISREG(before["mode"]) and before["nlink"] == 1
    assert stat.S_ISREG(held["mode"]) and held["nlink"] == 0
    assert stat.S_ISREG(named["mode"]) and named["nlink"] == 1
    assert (before["device"], before["inode"]) == (held["device"], held["inode"])
    assert (held["device"], held["inode"]) != (named["device"], named["inode"])


def begin_next_journal(root, connection, root_fd):
    """COMMIT really removes one journal; a second real transaction creates another."""
    connection.commit()
    assert not connection.in_transaction
    with pytest.raises(FileNotFoundError) as missing:
        os.stat(JOURNAL, dir_fd=root_fd, follow_symlinks=False)
    assert missing.value.errno == errno.ENOENT and missing.value.filename == JOURNAL
    connection.execute("BEGIN IMMEDIATE")
    connection.execute("PRAGMA user_version=2")
    connection.execute("PRAGMA user_version=1")
    assert connection.in_transaction
    assert (root / JOURNAL).stat().st_size > 0


@pytest.mark.parametrize("phase", ["fstat", "restat"])
@pytest.mark.parametrize("method", ["get", "events", "result"])
def test_real_commit_begin_journal_turnover_is_a_refused_read_conflict(
    job_case, monkeypatch, phase, method
):
    value = job_case
    original = queued(value)
    history = value.store.events(value.spec.spec_id)
    reader = SqliteJobStore(value.root, create=False)
    with real_journal(value.root) as writer:
        with monkeypatch.context() as patch:
            observed = change_at_boundary(
                patch,
                value.root,
                phase,
                lambda root_fd: begin_next_journal(value.root, writer, root_fd),
            )
            try:
                with pytest.raises(JobConflictError, match="read is busy; retry read") as caught:
                    getattr(reader, method)(value.spec.spec_id)
            finally:
                assert_preflight_closed(observed)
                assert_unlinked_regular_replacement(observed)
                assert writer.in_transaction
                assert preflight_inventory(value.root) == observed["after_boundary"]
        assert caught.value.code == "job_conflict" and caught.value.exit_code == 9
        assert str(caught.value) == "Job catalog read is busy; retry read"
        writer.rollback()
        assert not writer.in_transaction and not (value.root / JOURNAL).exists()
        after_rollback = preflight_inventory(value.root)
        assert reader.get(value.spec.spec_id) == original
        assert reader.events(value.spec.spec_id) == history
        assert reader.result(value.spec.spec_id) is None
        assert preflight_inventory(value.root) == after_rollback


@pytest.mark.parametrize("phase", ["fstat", "restat"])
def test_real_commit_begin_journal_turnover_keeps_writer_strict(job_case, monkeypatch, phase):
    value = job_case
    queued(value)
    with value.store.coordinator(), real_journal(value.root) as writer:
        with monkeypatch.context() as patch:
            observed = change_at_boundary(
                patch,
                value.root,
                phase,
                lambda root_fd: begin_next_journal(value.root, writer, root_fd),
            )
            try:
                with pytest.raises(JobStoreError) as caught, value.store._connection(write=True):
                    pytest.fail("Writer turnover must not yield a connection")
            finally:
                assert_preflight_closed(observed)
                assert_unlinked_regular_replacement(observed)
                assert preflight_inventory(value.root) == observed["after_boundary"]
        assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3


@pytest.mark.parametrize("phase", ["open", "restat", "fstat"])
@pytest.mark.parametrize("method", ["get", "events", "result"])
def test_real_commit_journal_disappearance_is_an_explicit_read_conflict(
    job_case, monkeypatch, phase, method
):
    value = job_case
    original = queued(value)
    history = value.store.events(value.spec.spec_id)
    reader = SqliteJobStore(value.root, create=False)
    with real_journal(value.root) as writer, monkeypatch.context() as patch:
        observed = commit_at_boundary(patch, value.root, writer, phase)
        try:
            with pytest.raises(JobConflictError, match="read is busy; retry read") as caught:
                getattr(reader, method)(value.spec.spec_id)
        finally:
            assert_preflight_closed(observed)
            assert observed["commits"] == 1 and not writer.in_transaction
            assert tree(value.root) == observed["after_commit"]
            if phase == "fstat":
                assert observed["zero_link_verified"]
    cause = caught.value.__cause__
    assert isinstance(cause, FileNotFoundError)
    assert cause.errno == errno.ENOENT and cause.filename == JOURNAL
    assert caught.value.code == "job_conflict" and caught.value.exit_code == 9
    assert reader.get(value.spec.spec_id) == original
    assert reader.events(value.spec.spec_id) == history
    assert reader.result(value.spec.spec_id) is None
    assert tree(value.root) == observed["after_commit"]


@pytest.mark.parametrize("phase", ["open", "restat", "fstat"])
def test_real_commit_journal_disappearance_keeps_writer_io_unconfirmed(
    job_case, monkeypatch, phase
):
    value = job_case
    original = queued(value)
    with value.store.coordinator():
        with real_journal(value.root) as writer:
            with monkeypatch.context() as patch:
                observed = commit_at_boundary(patch, value.root, writer, phase)
                try:
                    with (
                        pytest.raises(JobStoreError) as caught,
                        value.store._connection(write=True),
                    ):
                        pytest.fail("A failed writer preflight must not yield a connection")
                finally:
                    assert_preflight_closed(observed)
            assert observed["commits"] == 1
            assert tree(value.root) == observed["after_commit"]
        assert not isinstance(caught.value, JobConflictError)
        assert caught.value.exit_code == 3
        cause = caught.value.__cause__
        if phase == "fstat":
            assert observed["zero_link_verified"] and cause is None
            assert str(caught.value) == "Job catalog files must be unaliased regular files"
        else:
            assert isinstance(cause, FileNotFoundError) and cause.errno == errno.ENOENT
        assert value.store.get(value.spec.spec_id) == original


@pytest.mark.parametrize("phase", ["open", "restat"])
@pytest.mark.parametrize("failure_errno", [errno.EACCES, errno.EIO])
def test_nonmissing_journal_io_errors_never_become_read_conflicts(
    job_case, monkeypatch, phase, failure_errno
):
    value = job_case
    queued(value)
    journal = value.root / JOURNAL
    journal.write_bytes(b"")
    before = tree(value.root)
    actual_open, actual_stat = os.open, os.stat
    did_open = False

    def failed():
        raise OSError(failure_errno, "Declared non-ENOENT journal IO failure", JOURNAL)

    def opened(path, flags, *args, **kwargs):
        nonlocal did_open
        if path == JOURNAL and kwargs.get("dir_fd") is not None:
            if phase == "open":
                failed()
            descriptor = actual_open(path, flags, *args, **kwargs)
            did_open = True
            return descriptor
        return actual_open(path, flags, *args, **kwargs)

    def statted(path, *args, **kwargs):
        if path == JOURNAL and kwargs.get("dir_fd") is not None and did_open:
            assert phase == "restat"
            failed()
        return actual_stat(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", opened)
        patch.setattr(os, "stat", statted)
        with pytest.raises(JobStoreError) as caught:
            value.store.get(value.spec.spec_id)
    assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
    assert isinstance(caught.value.__cause__, OSError)
    assert caught.value.__cause__.errno == failure_errno
    assert tree(value.root) == before


@pytest.mark.parametrize("entry", ["symlink", "hardlink", "fifo", "directory"])
def test_persistent_unsafe_optional_journal_is_retained_and_refused(job_case, entry):
    value = job_case
    queued(value)
    journal = value.root / JOURNAL
    outside = value.root.parent / "protected-outside"
    outside.write_bytes(b"outside bytes must remain unchanged")
    if entry == "symlink":
        journal.symlink_to(outside)
    elif entry == "hardlink":
        os.link(outside, journal)
    elif entry == "fifo":
        os.mkfifo(journal)
    else:
        journal.mkdir()
    before, before_stat = tree(value.root), journal.lstat()
    with pytest.raises(JobStoreError) as caught:
        value.store.get(value.spec.spec_id)
    assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
    after_stat = journal.lstat()
    assert (before_stat.st_dev, before_stat.st_ino, before_stat.st_mode, before_stat.st_nlink) == (
        after_stat.st_dev,
        after_stat.st_ino,
        after_stat.st_mode,
        after_stat.st_nlink,
    )
    assert tree(value.root) == before
    assert outside.read_bytes() == b"outside bytes must remain unchanged"


def test_missing_mandatory_catalog_is_not_an_optional_journal_read_conflict(job_case):
    value = job_case
    queued(value)
    reader = SqliteJobStore(value.root, create=False)
    (value.root / CATALOG).unlink()
    before = tree(value.root)
    with pytest.raises(JobStoreError) as caught:
        reader.get(value.spec.spec_id)
    assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
    cause = caught.value.__cause__
    assert isinstance(cause, FileNotFoundError) and cause.filename == CATALOG
    assert tree(value.root) == before and not (value.root / CATALOG).exists()


@pytest.mark.parametrize("phase", ["fstat", "restat"])
def test_replaced_regular_optional_journal_is_a_refused_observation_conflict(
    job_case, monkeypatch, phase
):
    value = job_case
    queued(value)
    journal = value.root / JOURNAL
    journal.write_bytes(b"original journal fixture")
    replacement = value.root.parent / "replacement-journal"
    replacement.write_bytes(b"replacement journal must remain visible")
    assert replacement.stat().st_ino != journal.stat().st_ino
    with monkeypatch.context() as patch:
        observed = change_at_boundary(
            patch, value.root, phase, lambda root_fd: os.replace(replacement, journal)
        )
        try:
            with pytest.raises(JobConflictError, match="read is busy; retry read") as caught:
                value.store.get(value.spec.spec_id)
        finally:
            assert_preflight_closed(observed)
            assert_unlinked_regular_replacement(observed)
            assert preflight_inventory(value.root) == observed["after_boundary"]
    assert caught.value.code == "job_conflict" and caught.value.exit_code == 9
    assert str(caught.value) == "Job catalog read is busy; retry read"
    assert not replacement.exists()
    assert journal.read_bytes() == b"replacement journal must remain visible"


@pytest.mark.parametrize("phase", ["fstat", "restat"])
@pytest.mark.parametrize("entry", ["symlink", "hardlink", "fifo", "directory"])
def test_unlinked_journal_with_an_unsafe_named_replacement_remains_strict(
    job_case, monkeypatch, phase, entry
):
    value = job_case
    queued(value)
    journal = value.root / JOURNAL
    journal.write_bytes(b"original journal fixture")
    outside = value.root.parent / "protected-unsafe-replacement"
    outside.write_bytes(b"protected replacement target")

    def replace(root_fd):
        os.unlink(JOURNAL, dir_fd=root_fd)
        if entry == "symlink":
            journal.symlink_to(outside)
        elif entry == "hardlink":
            os.link(outside, journal)
        elif entry == "fifo":
            os.mkfifo(journal)
        else:
            journal.mkdir()

    with monkeypatch.context() as patch:
        observed = change_at_boundary(patch, value.root, phase, replace)
        try:
            with pytest.raises(JobStoreError) as caught:
                value.store.get(value.spec.spec_id)
        finally:
            assert_preflight_closed(observed)
            assert observed["changes"] == 1 and observed["held"]["nlink"] == 0
            assert preflight_inventory(value.root) == observed["after_boundary"]
    assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
    named = observed["named"]
    if entry == "hardlink":
        assert stat.S_ISREG(named["mode"]) and named["nlink"] == 2
    else:
        assert not stat.S_ISREG(named["mode"])
    assert outside.read_bytes() == b"protected replacement target"


@pytest.mark.parametrize("phase", ["fstat", "restat"])
@pytest.mark.parametrize("entry", ["linked-old", "same-identity-alias"])
def test_observed_linked_old_journal_never_selects_turnover_conflict(
    job_case, monkeypatch, phase, entry
):
    value = job_case
    queued(value)
    journal = value.root / JOURNAL
    retained = value.root / "retained-journal"
    journal.write_bytes(b"linked original journal fixture")

    def replace(root_fd):
        if entry == "linked-old":
            os.rename(journal, retained)
            journal.write_bytes(b"current regular replacement")
        else:
            os.link(journal, retained)

    with monkeypatch.context() as patch:
        observed = change_at_boundary(patch, value.root, phase, replace)
        try:
            with pytest.raises(JobStoreError) as caught:
                value.store.get(value.spec.spec_id)
        finally:
            assert_preflight_closed(observed)
            assert observed["changes"] == 1
            assert preflight_inventory(value.root) == observed["after_boundary"]
    assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
    held, named = observed["held"], observed["named"]
    assert stat.S_ISREG(held["mode"]) and stat.S_ISREG(named["mode"])
    if entry == "linked-old":
        assert held["nlink"] == named["nlink"] == 1
        assert (held["device"], held["inode"]) != (named["device"], named["inode"])
    else:
        assert held["nlink"] == named["nlink"] == 2
        assert (held["device"], held["inode"]) == (named["device"], named["inode"])
    assert retained.read_bytes() == b"linked original journal fixture"


@pytest.mark.parametrize("phase", ["fstat", "restat"])
@pytest.mark.parametrize("gate", ["false-flag", "wrong-name"])
def test_regular_replacement_requires_the_exact_readonly_optional_journal_gate(
    job_case, monkeypatch, phase, gate
):
    value = job_case
    queued(value)
    name = JOURNAL if gate == "false-flag" else "other-journal"
    journal = value.root / name
    journal.write_bytes(b"original generic fixture")
    replacement = value.root.parent / "generic-regular-replacement"
    replacement.write_bytes(b"replacement must not acquire journal authority")
    with value.store._root_fd() as root_fd, monkeypatch.context() as patch:
        observed = change_at_boundary(
            patch,
            value.root,
            phase,
            lambda directory_fd: os.replace(replacement, journal),
            name=name,
        )
        try:
            with (
                pytest.raises(JobStoreError) as caught,
                value.store._regular(root_fd, name, transient_journal=gate == "wrong-name"),
            ):
                pass  # This generic FD preflight must never become a Job observation.
        finally:
            assert_preflight_closed(observed)
            assert_unlinked_regular_replacement(observed)
            assert preflight_inventory(value.root) == observed["after_boundary"]
    assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3


@pytest.mark.parametrize("name", [CATALOG, "coordinator.lock"])
def test_unlinked_mandatory_file_with_regular_replacement_remains_strict(
    job_case, monkeypatch, name
):
    value = job_case
    queued(value)
    reader = SqliteJobStore(value.root, create=False)
    target = value.root / name
    replacement = value.root.parent / "mandatory-regular-replacement"
    replacement.write_bytes(target.read_bytes())
    with monkeypatch.context() as patch:
        observed = change_at_boundary(
            patch,
            value.root,
            "fstat",
            lambda root_fd: os.replace(replacement, target),
            name=name,
        )
        try:
            with pytest.raises(JobStoreError) as caught:
                if name == CATALOG:
                    reader.get(value.spec.spec_id)
                else:
                    reader.coordinator_active()
        finally:
            assert_preflight_closed(observed)
            assert_unlinked_regular_replacement(observed)
            assert preflight_inventory(value.root) == observed["after_boundary"]
    assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3


@pytest.mark.parametrize("failure_errno", [errno.ENOENT, errno.EIO])
def test_final_held_descriptor_recheck_io_is_not_named_journal_absence(
    job_case, monkeypatch, failure_errno
):
    value = job_case
    queued(value)
    journal = value.root / JOURNAL
    journal.write_bytes(b"original journal fixture")
    replacement = value.root.parent / "fstat-regular-replacement"
    replacement.write_bytes(b"retained regular replacement")
    actual_fstat = os.fstat
    failures = []
    with monkeypatch.context() as patch:
        observed = change_at_boundary(
            patch, value.root, "restat", lambda root_fd: os.replace(replacement, journal)
        )

        def failed_fstat(descriptor):
            info = actual_fstat(descriptor)
            if descriptor == observed.get("descriptor") and observed["changes"]:
                error = OSError(failure_errno, "Declared held-descriptor IO failure", JOURNAL)
                failures.append(error)
                raise error
            return info

        patch.setattr(os, "fstat", failed_fstat)
        try:
            with pytest.raises(JobStoreError) as caught:
                value.store.get(value.spec.spec_id)
        finally:
            assert_preflight_closed(observed)
            assert_unlinked_regular_replacement(observed)
            assert preflight_inventory(value.root) == observed["after_boundary"]
    assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
    # The new held-FD check must actually reach this failure, without treating
    # its ENOENT as a missing name or merely retaining the old identity refusal.
    assert len(failures) == 1
    assert caught.value.__cause__ is failures[0]
    assert caught.value.__cause__.errno == failure_errno


@pytest.mark.parametrize("entry", ["regular", "symlink", "fifo", "directory"])
def test_zero_link_open_journal_with_a_current_replacement_refuses_observation(
    job_case, monkeypatch, entry
):
    value = job_case
    queued(value)
    reader = SqliteJobStore(value.root, create=False)
    journal = value.root / JOURNAL
    outside = value.root.parent / "protected-replacement-target"
    outside.write_bytes(b"protected replacement target")

    def replace():
        if entry == "regular":
            journal.write_bytes(b"current replacement must remain visible")
        elif entry == "symlink":
            journal.symlink_to(outside)
        elif entry == "fifo":
            os.mkfifo(journal)
        else:
            journal.mkdir()

    with real_journal(value.root) as writer:
        with monkeypatch.context() as patch:
            observed = commit_at_boundary(patch, value.root, writer, "fstat", after_unlink=replace)
            try:
                expected = JobConflictError if entry == "regular" else JobStoreError
                with pytest.raises(expected) as caught:
                    reader.get(value.spec.spec_id)
            finally:
                assert_preflight_closed(observed)
            replacement_stat = journal.lstat()
        assert observed["commits"] == 1 and observed["zero_link_verified"]
        assert not writer.in_transaction
        if entry == "regular":
            assert caught.value.code == "job_conflict" and caught.value.exit_code == 9
            assert str(caught.value) == "Job catalog read is busy; retry read"
        else:
            assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
        assert tree(value.root) == observed["after_boundary"]
    retained = journal.lstat()
    assert (retained.st_dev, retained.st_ino, retained.st_mode, retained.st_nlink) == (
        replacement_stat.st_dev,
        replacement_stat.st_ino,
        replacement_stat.st_mode,
        replacement_stat.st_nlink,
    )
    assert outside.read_bytes() == b"protected replacement target"
    if entry == "regular":
        assert journal.read_bytes() == b"current replacement must remain visible"
    elif entry == "symlink":
        assert journal.readlink() == outside


@pytest.mark.parametrize(
    "failure_errno", [errno.EACCES, errno.EPERM, errno.EIO, errno.ELOOP, errno.ENOTDIR]
)
def test_zero_link_open_journal_other_named_stat_errno_never_becomes_a_conflict(
    job_case, monkeypatch, failure_errno
):
    value = job_case
    original = queued(value)
    reader = SqliteJobStore(value.root, create=False)
    with real_journal(value.root) as writer:
        with monkeypatch.context() as patch:
            observed = commit_at_boundary(
                patch, value.root, writer, "fstat", stat_errno=failure_errno
            )
            try:
                with pytest.raises(JobStoreError) as caught:
                    reader.get(value.spec.spec_id)
            finally:
                assert_preflight_closed(observed)
        assert observed["commits"] == 1 and observed["zero_link_verified"]
        assert not writer.in_transaction
        assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
        # The old product refuses before named stat; the corrected branch must retain
        # the actual non-ENOENT cause if it reaches this additional validation.
        assert len(observed["named_failures"]) <= 1
        if observed["named_failures"]:
            assert caught.value.__cause__ is observed["named_failures"][0]
            assert caught.value.__cause__.errno == failure_errno
        assert tree(value.root) == observed["after_commit"]
    assert reader.get(value.spec.spec_id) == original
    assert tree(value.root) == observed["after_commit"]


def unlink_at_open(patch, root, name, *, regular):
    """Remove an actually opened fixture without inventing an fstat observation."""
    actual_open, actual_stat, actual_fstat = os.open, os.stat, os.fstat
    observed = {"opened": False, "sqlite_connects": 0}

    def opened(path, flags, *args, **kwargs):
        descriptor = actual_open(path, flags, *args, **kwargs)
        if path == name and kwargs.get("dir_fd") is not None:
            assert not observed["opened"]
            observed["opened"] = True
            observed["descriptor"] = descriptor
            before = actual_fstat(descriptor)
            assert stat.S_ISREG(before.st_mode) is regular and before.st_nlink == 1
            os.unlink(path, dir_fd=kwargs["dir_fd"])
            after = actual_fstat(descriptor)
            assert stat.S_ISREG(after.st_mode) is regular and after.st_nlink == 0
            assert (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino)
            with pytest.raises(FileNotFoundError) as missing:
                actual_stat(path, dir_fd=kwargs["dir_fd"], follow_symlinks=False)
            assert missing.value.errno == errno.ENOENT and missing.value.filename == name
            observed["after_unlink"] = tree(root)
        return descriptor

    def no_sqlite_observation(*args, **kwargs):
        observed["sqlite_connects"] += 1
        raise AssertionError("Unsafe zero-link preflight must not connect to SQLite")

    patch.setattr(os, "open", opened)
    patch.setattr(sqlite3, "connect", no_sqlite_observation)
    return observed


@pytest.mark.parametrize("name", [CATALOG, "coordinator.lock"])
def test_zero_link_open_mandatory_file_is_never_an_optional_journal_conflict(
    job_case, monkeypatch, name
):
    value = job_case
    queued(value)
    reader = SqliteJobStore(value.root, create=False)
    with monkeypatch.context() as patch:
        observed = unlink_at_open(patch, value.root, name, regular=True)
        try:
            with pytest.raises(JobStoreError) as caught:
                if name == CATALOG:
                    reader.get(value.spec.spec_id)
                else:
                    reader.coordinator_active()
        finally:
            assert_preflight_closed(observed)
    assert observed["opened"]
    assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
    assert str(caught.value) == "Job catalog files must be unaliased regular files"
    assert tree(value.root) == observed["after_unlink"]
    assert not (value.root / name).exists()


def test_zero_link_open_nonregular_journal_is_never_an_absence_conflict(job_case, monkeypatch):
    value = job_case
    queued(value)
    reader = SqliteJobStore(value.root, create=False)
    os.mkfifo(value.root / JOURNAL)
    with monkeypatch.context() as patch:
        observed = unlink_at_open(patch, value.root, JOURNAL, regular=False)
        try:
            with pytest.raises(JobStoreError) as caught:
                reader.get(value.spec.spec_id)
        finally:
            assert_preflight_closed(observed)
    assert observed["opened"]
    assert not isinstance(caught.value, JobConflictError) and caught.value.exit_code == 3
    assert str(caught.value) == "Job catalog files must be unaliased regular files"
    assert tree(value.root) == observed["after_unlink"]
    assert not (value.root / JOURNAL).exists()
