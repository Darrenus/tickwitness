"""Regress the bounded rehearsal driver without research or native execution."""

import errno
import importlib.util
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture(scope="module")
def smoke():
    path = Path(__file__).parents[1] / "scripts" / "smoke_dataset_backup.py"
    spec = importlib.util.spec_from_file_location("tickwitness_dataset_backup_smoke", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def worker(smoke, tmp_path):
    from tickwitness.infrastructure.local_dataset_store import LocalDatasetStore

    root = tmp_path / "private-fixtures"
    root.mkdir(mode=0o700)
    instance = smoke.Worker(root, (32, 8, 8), time.monotonic() + 180, 8 * smoke.MIB)
    instance.Store = LocalDatasetStore
    return instance


@pytest.fixture
def supervisor(smoke, tmp_path):
    root = tmp_path / "parent-records"
    root.mkdir(mode=0o700)
    driver = tmp_path / "harmless_child.py"
    # This harmless child performs zero operations; its entire ceiling stays charged.
    result = {
        "charged": [0, 0, 0],
        "actual": {
            "sqlite_backup_started": 0,
            "sqlite_backup_completed": 0,
            "operations_started": 0,
            "operations_returned": 0,
            "restore_attempts_started": 0,
            "restore_publications": 0,
        },
    }
    driver.write_text(f"print({json.dumps(result)!r})\n")
    owner = smoke.Supervisor(sys.executable, root, driver)
    return SimpleNamespace(owner=owner, root=root, driver=driver, result=result)


def test_true_sqlite_backup_preserves_unindexed_closure_and_orphan(worker, smoke):
    result = worker.run("B01")
    backup, restored = result["observations"]
    assert result["charged"] == [2, 1, 1]
    assert result["actual"] == {
        "sqlite_backup_started": 1,
        "sqlite_backup_completed": 1,
        "operations_started": 2,
        "operations_returned": 2,
        "restore_attempts_started": 1,
        "restore_publications": 1,
    }
    assert backup["outcome"] == restored["outcome"] == "COMPLETED"
    assert backup["sqlite_backup"]["started"] is True
    assert backup["sqlite_backup"]["completed"] is True
    assert backup["sqlite_backup"]["progress"][-1][0] == sqlite3.SQLITE_DONE
    before, after = backup["source_before"], backup["source_after"]
    assert before == after
    assert len(before["catalog_rows"]) == 2
    physical = before["files"]
    assert len([name for name in physical if name.startswith("manifests/")]) == 3
    assert len([name for name in physical if name.startswith("objects/sha256/")]) == 8
    orphan = "objects/sha256/" + smoke.digest(b"safe synthetic unreferenced object\n")
    assert orphan in physical
    # Compare bytes from saved images, independently of the driver's boolean.
    source_image = worker.root / backup["source_image_before"]["image"]
    backup_image = worker.root / backup["target_image"]["image"]
    restored_image = worker.root / restored["target_image"]["image"]
    for name in physical:
        if name == "catalog.sqlite3":
            continue
        expected = (source_image / name).read_bytes()
        assert (backup_image / name).read_bytes() == expected
        assert (restored_image / name).read_bytes() == expected
    assert backup["prepared"]["catalog_rows"] == restored["prepared"]["catalog_rows"]
    source_read, restored_read = result["source_public_read"], result["restored_public_read"]
    assert source_read["source_create"] is False
    assert source_read["preparation"] is None
    assert restored_read["preparation"]["declared_restored_copy_rw_initialization"] is True
    assert source_read["values"] == restored_read["values"]
    assert len(source_read["values"]) == 2
    assert all(
        value["artifacts"]["raw"] == b"fixed shared synthetic raw\n".hex()
        for value in source_read["values"].values()
    )
    assert source_read["later_catalog_rows"] == "UNKNOWN"
    assert source_read["later_rows_queried"] is False


@pytest.mark.parametrize(
    "marker", ["catalog.sqlite3-wal", "catalog.sqlite3-shm", "catalog.sqlite3-journal"]
)
def test_each_sidecar_refuses_before_sql_or_payload_io(worker, smoke, marker):
    source = worker.fixture("source")
    raw = b"synthetic sidecar, not WAL recovery"
    (source / marker).write_bytes(raw)
    before = smoke.inventory(source)
    record = worker.operation("backup", source, worker.root / "backup", early_guard=True)
    assert record["outcome"] == "REFUSED"
    assert record["diagnostic"] == "sidecar_present"
    assert record["events"] == {"file_reads": 0, "sqlite_opens": 0, "forbidden_payload_attempts": 0}
    assert not (worker.root / "backup").exists()
    assert smoke.inventory(source) == before
    assert (source / marker).read_bytes() == raw
    assert worker.used == [1, 0, 0]


def test_mixed_authority_root_refuses_before_payload_io(worker, smoke):
    source = worker.fixture("source")
    authority = source / "reservations"
    authority.mkdir(mode=0o700)
    (authority / "marker").write_bytes(b"declared synthetic namespace")
    before = smoke.inventory(source)
    record = worker.operation("backup", source, worker.root / "backup", early_guard=True)
    assert record["outcome"] == "REFUSED"
    assert record["diagnostic"] == "unknown_namespace"
    assert all(value == 0 for value in record["events"].values())
    assert smoke.inventory(source) == before
    assert not (worker.root / "backup").exists()


def test_busy_actual_directory_inode_refuses_without_source_payload_reads(worker, smoke):
    source = worker.fixture("source")
    before = smoke.inventory(source)
    with worker.gate(source) as held:
        record = worker.operation("backup", source, worker.root / "backup", early_guard=True)
        identity = source.stat()
        assert held["device"] == identity.st_dev
        assert held["inode"] == identity.st_ino
        assert record["outcome"] == "REFUSED"
        assert record["diagnostic"] == "maintenance_busy"
        assert all(value == 0 for value in record["events"].values())
    assert smoke.inventory(source) == before
    assert not (worker.root / "backup").exists()


@pytest.mark.parametrize("target", ["referenced", "unindexed", "orphan"])
def test_same_size_corruption_is_found_in_every_physical_object(worker, smoke, target):
    source = worker.fixture("source", complete=True)
    value = {
        "referenced": b"fixed shared synthetic raw\n",
        "unindexed": b"synthetic normalized 2\n",
        "orphan": b"safe synthetic unreferenced object\n",
    }[target]
    path = source / "objects" / "sha256" / smoke.digest(value)
    bad = bytes([value[0] ^ 1]) + value[1:]
    path.write_bytes(bad)
    assert path.stat().st_size == len(value)
    before = smoke.inventory(source)
    record = worker.operation("backup", source, worker.root / "backup")
    assert record["outcome"] == "REFUSED"
    assert record["diagnostic"] == "invalid_content"
    assert record["events"]["sqlite_opens"] == 0
    assert smoke.inventory(source) == before
    assert path.read_bytes() == bad
    assert not (worker.root / "backup").exists()


def test_hash_correct_unindexed_manifest_still_needs_valid_semantics(worker, smoke):
    source = worker.fixture("source", complete=True)
    selected = None
    for path in (source / "manifests").iterdir():
        document = json.loads(path.read_bytes())
        report = source / document["objects"]["report"]["ref"]
        if json.loads(report.read_bytes())["number"] == 2:
            selected = path
            break
    assert selected is not None
    document = json.loads(selected.read_bytes())
    document["format_id"] = "invalid format with spaces"
    raw = smoke.canonical(document)
    selected.unlink()
    (source / "manifests" / (smoke.digest(raw) + ".json")).write_bytes(raw)
    before = smoke.inventory(source)
    record = worker.operation("backup", source, worker.root / "backup")
    assert record["outcome"] == "REFUSED"
    assert record["diagnostic"] == "invalid_manifest_or_reference"
    assert smoke.inventory(source) == before
    assert not (worker.root / "backup").exists()


@pytest.mark.parametrize("version", [0, 2])
def test_nonempty_unsupported_catalog_is_preserved_without_migration(worker, smoke, version):
    source = worker.fixture("source")
    connection = sqlite3.connect(source / "catalog.sqlite3")
    try:
        connection.execute(f"PRAGMA user_version={version}")
    finally:
        connection.close()
    before = smoke.inventory(source)
    record = worker.operation("backup", source, worker.root / "backup")
    assert record["outcome"] == "REFUSED"
    assert record["diagnostic"] == "unsupported_or_invalid_catalog"
    assert smoke.inventory(source) == before
    assert worker.used == [1, 0, 0]
    assert not (worker.root / "backup").exists()


def test_missing_referenced_content_is_not_recreated_from_fixture_inputs(worker, smoke):
    source = worker.fixture("source")
    missing = source / "objects" / "sha256" / smoke.digest(b"fixed shared synthetic raw\n")
    missing.unlink()
    before = smoke.inventory(source)
    record = worker.operation("backup", source, worker.root / "backup")
    assert record["outcome"] == "REFUSED"
    assert record["diagnostic"] == "invalid_manifest_or_reference"
    assert smoke.inventory(source) == before
    assert not missing.exists()
    assert not (worker.root / "backup").exists()


def test_explicit_repeat_and_existing_targets_are_never_overwritten(worker):
    result = worker.run("B07")
    assert result["charged"] == [5, 1, 4]
    assert result["actual"] == {
        "sqlite_backup_started": 1,
        "sqlite_backup_completed": 1,
        "operations_started": 5,
        "operations_returned": 5,
        "restore_attempts_started": 4,
        "restore_publications": 1,
    }
    first_backup, first_restore, *refusals = result["observations"]
    assert first_backup["outcome"] == first_restore["outcome"] == "COMPLETED"
    assert len(refusals) == 3
    for observation in refusals:
        assert observation["before"] == observation["after"]
        assert observation["operation"]["outcome"] == "REFUSED"
        assert observation["operation"]["diagnostic"] == "destination_exists"
        assert all(value == 0 for value in observation["operation"]["events"].values())
    assert (
        worker.root / "existing-nonempty" / "preserve.txt"
    ).read_bytes() == b"existing fixture content\n"


def test_partial_copy_and_postpublication_fsync_uncertainty_remain_distinct(worker):
    result = worker.run("B08")
    assert result["charged"] == [3, 1, 2]
    _, partial, uncertain = result["observations"]
    assert partial["outcome"] == "NOT_PUBLISHED"
    assert partial["published"] is False
    assert partial["error"]["errno"] == errno.ENOSPC
    hit = partial["fault_hits"][0]
    assert 0 < hit["written"] == hit["actual_partial_size"] < hit["requested"]
    assert not (worker.root / "prefix_enospc").exists()
    stage = worker.root / partial["stage_preserved"]["image"]
    assert (stage / hit["file"]).stat().st_size == hit["written"]
    assert uncertain["outcome"] == "IO_UNCONFIRMED"
    assert uncertain["published"] is True
    assert uncertain["error"]["errno"] == errno.EIO
    assert uncertain["durability"] == "UNKNOWN"
    assert uncertain["fault_hits"][0]["operation"] == "private_parent_fsync"
    assert (worker.root / "parent_fsync").is_dir()
    assert len(uncertain["independent_content_readback"]["values"]) == 2
    # Later successful content reading must not turn uncertain durability into success.
    saved = json.loads((worker.root / "operation-3.json").read_bytes())
    assert saved["outcome"] == "IO_UNCONFIRMED"
    assert saved["durability"] == "UNKNOWN"


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "oversized"])
def test_raw_file_reader_rejects_unsafe_or_excess_entries(smoke, tmp_path, kind):
    original = tmp_path / "original"
    original.write_bytes(b"fixed")
    candidate = tmp_path / "candidate"
    if kind == "symlink":
        candidate.symlink_to(original)
    elif kind == "hardlink":
        os.link(original, candidate)
    else:
        candidate.write_bytes(b"too large")
    with pytest.raises(smoke.Refused):
        smoke.read_file(candidate, limit=5)
    assert original.read_bytes() == b"fixed"


def test_raw_image_limit_preserves_only_known_prefix_and_refuses_completion(smoke, tmp_path):
    evidence = tmp_path / "evidence"
    evidence.mkdir(mode=0o700)
    source = tmp_path / "source"
    source.mkdir(mode=0o700)
    (source / "a").write_bytes(b"ab")
    (source / "b").write_bytes(b"cd")
    worker = smoke.Worker(evidence, (0, 0, 0), time.monotonic() + 30, image_limit=3)
    with pytest.raises(smoke.Refused, match="raw_image_limit"):
        worker.image("limited", source)
    assert worker.image_bytes == 2
    assert (evidence / "images" / "limited" / "a").read_bytes() == b"ab"
    assert not (evidence / "images" / "limited" / "b").exists()


def test_startup_failure_grants_remain_charged_until_restore_cap(smoke, supervisor, monkeypatch):
    launches = []

    def absent(argv, **kwargs):
        launches.append(argv)
        raise FileNotFoundError(errno.ENOENT, "controlled missing interpreter")

    monkeypatch.setattr(smoke.subprocess, "Popen", absent)
    for index in (1, 2):
        with pytest.raises(FileNotFoundError):
            supervisor.owner.start("B07", supervisor.root)
        assert supervisor.owner.calls == index
        assert supervisor.owner.charged == [5 * index, index, 4 * index]
        record = json.loads(
            (supervisor.root / "transcripts" / f"{index:04d}-startup-error.json").read_bytes()
        )
        assert record["pid"] is None
        assert record["started"] is False
        assert record["actual_execution"] == "UNKNOWN"
        assert record["grant_charged"] == [5, 1, 4]
    with pytest.raises(TimeoutError, match="operation grant"):
        supervisor.owner.start("B07", supervisor.root)
    assert len(launches) == 2
    assert supervisor.owner.charged == [10, 2, 8]


def test_admission_persistence_failure_does_not_refund_or_reuse_index(
    smoke, supervisor, monkeypatch
):
    actual_write = supervisor.owner.persist

    def fail_admission(path, value, *args, **kwargs):
        if path.name == "0001-admission.json":
            raise OSError(errno.EIO, "controlled evidence persistence failure")
        return actual_write(path, value, *args, **kwargs)

    monkeypatch.setattr(supervisor.owner, "persist", fail_admission)
    with pytest.raises(OSError, match="controlled evidence"):
        supervisor.owner.start("B01", supervisor.root)
    assert supervisor.owner.calls == 1
    assert supervisor.owner.charged == [2, 1, 1]
    assert supervisor.owner.pending == []
    pending = supervisor.owner.start("B01", supervisor.root)
    assert pending["record"]["number"] == "0002"
    assert supervisor.owner.finish(pending) == supervisor.result
    assert supervisor.owner.calls == 2
    assert supervisor.owner.charged == [4, 2, 2]


def test_child_startup_cap_counts_unconfirmed_launches(smoke, supervisor, monkeypatch):
    attempts = []

    def absent(argv, **kwargs):
        attempts.append(argv)
        raise FileNotFoundError(errno.ENOENT, "missing")

    monkeypatch.setattr(smoke.subprocess, "Popen", absent)
    for _ in range(24):
        with pytest.raises(FileNotFoundError):
            supervisor.owner.start("identity", supervisor.root)
    with pytest.raises(TimeoutError, match="child admission"):
        supervisor.owner.start("identity", supervisor.root)
    assert len(attempts) == supervisor.owner.calls == 24
    assert supervisor.owner.charged == [0, 0, 0]


@pytest.mark.parametrize("charged", [(32, 0, 0), (0, 8, 0), (0, 0, 8)])
def test_each_parent_cap_refuses_before_new_launch(smoke, supervisor, monkeypatch, charged):
    def forbidden(*args, **kwargs):
        pytest.fail("Exhausted parent may not start another child")

    monkeypatch.setattr(smoke.subprocess, "Popen", forbidden)
    supervisor.owner.charged = list(charged)
    with pytest.raises(TimeoutError, match="operation grant"):
        supervisor.owner.start("B01", supervisor.root)
    assert supervisor.owner.charged == list(charged)
    assert supervisor.owner.calls == 0


def test_shared_parent_deadline_stops_admission_without_new_charge(smoke, tmp_path):
    root = tmp_path / "records"
    root.mkdir(mode=0o700)
    driver = tmp_path / "child.py"
    driver.write_text('print("{}")\n')
    now = [100.0]
    owner = smoke.Supervisor(sys.executable, root, driver, clock=lambda: now[0])
    now[0] = 280.0
    with pytest.raises(TimeoutError, match="child admission"):
        owner.start("B01", root)
    assert owner.calls == 0
    assert owner.charged == [0, 0, 0]
    assert list(owner.transcripts.iterdir()) == []


def test_worker_deadline_and_grant_exhaustion_never_admit_later_operation(smoke, tmp_path):
    expired = smoke.Worker(tmp_path, (1, 1, 1), 0)
    with pytest.raises(TimeoutError, match="deadline"):
        expired.charge(0)
    assert expired.used == [0, 0, 0]
    bounded = smoke.Worker(tmp_path, (1, 0, 0), time.monotonic() + 30)
    bounded.charge(0)
    with pytest.raises(TimeoutError, match="grant"):
        bounded.charge(0)
    assert bounded.used == [1, 0, 0]


def test_missing_child_result_keeps_full_grant_and_completion_record(supervisor):
    supervisor.driver.write_text('import sys\nsys.stdout.write("{")\n')
    # Supervisor retains the exact driver entry used for this invocation.
    supervisor.owner.entry_bytes = supervisor.driver.read_bytes()
    supervisor.owner.entry = supervisor.owner.entry_bytes.decode("utf-8")
    pending = supervisor.owner.start("B01", supervisor.root)
    with pytest.raises(json.JSONDecodeError):
        supervisor.owner.finish(pending)
    assert supervisor.owner.charged == [2, 1, 1]
    assert supervisor.owner.calls == 1
    record = json.loads((supervisor.root / "transcripts" / "0001-completion.json").read_bytes())
    assert record["started"] is True
    assert record["exit_code"] == 0
    assert record["actual_execution"] == "UNKNOWN"
    assert record["actual_operation_counters"] == "UNKNOWN"
    assert pending["finished"] is True


def test_owned_timeout_is_reaped_without_refunding_grants(supervisor):
    supervisor.driver.write_text("import time\ntime.sleep(60)\n")
    supervisor.owner.entry_bytes = supervisor.driver.read_bytes()
    supervisor.owner.entry = supervisor.owner.entry_bytes.decode("utf-8")
    pending = supervisor.owner.start("B01", supervisor.root)
    with pytest.raises(TimeoutError):
        supervisor.owner.finish(pending, wait_limit=0)
    assert supervisor.owner.charged == [2, 1, 1]
    assert supervisor.owner.calls == 1
    assert pending["process"].poll() is not None
    record = json.loads((supervisor.root / "transcripts" / "0001-completion.json").read_bytes())
    assert record["timed_out"] is True
    assert record["cleanup"]["reap_confirmed"] is True
    assert record["actual_execution"] == "UNKNOWN"


def test_json_evidence_limit_is_explicit_and_preserves_existing_file(smoke, tmp_path):
    target = tmp_path / "record.json"
    with pytest.raises(ValueError, match="limit"):
        smoke.write_json(target, {"oversized": "x" * 20}, limit=10)
    assert not target.exists()
    smoke.write_json(target, {"original": True})
    original = target.read_bytes()
    with pytest.raises(FileExistsError):
        smoke.write_json(target, {"replacement": True})
    assert target.read_bytes() == original


def test_child_capture_limit_retains_raw_prefix_and_marks_incomplete(smoke, supervisor):
    supervisor.driver.write_text('import os\nos.write(1, b"x" * (1024 * 1024 + 7))\n')
    supervisor.owner.entry_bytes = supervisor.driver.read_bytes()
    supervisor.owner.entry = supervisor.owner.entry_bytes.decode("utf-8")
    pending = supervisor.owner.start("B01", supervisor.root)
    with pytest.raises(TimeoutError, match="Incomplete"):
        supervisor.owner.finish(pending)
    record = json.loads((supervisor.root / "transcripts" / "0001-completion.json").read_bytes())
    out = (supervisor.root / record["stdout_raw"]["path"]).read_bytes()
    err = (supervisor.root / record["stderr_raw"]["path"]).read_bytes()
    assert len(out) + len(err) == smoke.MIB
    assert out == b"x" * len(out)
    assert record["stdout_raw"]["sha256"] == smoke.digest(out)
    assert record["stdout_raw"]["size_bytes"] == len(out)
    assert record["output_complete"] is False
    assert record["stdout_raw"]["complete"] is False
    assert record["actual_execution"] == record["actual_operation_counters"] == "UNKNOWN"
    assert record["cleanup"]["reap_confirmed"] is True
    assert pending["process"].poll() is not None
    assert supervisor.owner.charged == [2, 1, 1]


def test_non_utf8_child_bytes_are_saved_before_failed_result_decode(smoke, supervisor):
    supervisor.driver.write_text('import os\nos.write(1, b"\\xff\\r\\n")\n')
    supervisor.owner.entry_bytes = supervisor.driver.read_bytes()
    supervisor.owner.entry = supervisor.owner.entry_bytes.decode("utf-8")
    pending = supervisor.owner.start("B01", supervisor.root)
    with pytest.raises(UnicodeDecodeError):
        supervisor.owner.finish(pending)
    record = json.loads((supervisor.root / "transcripts" / "0001-completion.json").read_bytes())
    raw = (supervisor.root / record["stdout_raw"]["path"]).read_bytes()
    assert raw == b"\xff\r\n"
    assert record["stdout_raw"]["sha256"] == smoke.digest(raw)
    assert record["stdout_raw"]["complete"] is True
    assert record["exit_code"] == 0
    assert record["actual_operation_counters"] == "UNKNOWN"
    assert supervisor.owner.charged == [2, 1, 1]


def test_post_child_evidence_failure_keeps_grants_and_owned_child_reaped(supervisor, monkeypatch):
    original = supervisor.owner.persist

    def fail_raw(path, value):
        if path.name == "0001.stdout.bin":
            raise OSError(errno.EIO, "controlled post-child capture persistence failure")
        return original(path, value)

    monkeypatch.setattr(supervisor.owner, "persist", fail_raw)
    pending = supervisor.owner.start("B01", supervisor.root)
    with pytest.raises(OSError, match="post-child capture"):
        supervisor.owner.finish(pending)
    assert pending["finished"] is True
    assert pending["process"].poll() == 0
    assert supervisor.owner.calls == 1
    assert supervisor.owner.charged == [2, 1, 1]
    assert not (supervisor.root / "transcripts" / "0001-completion.json").exists()
    next_child = supervisor.owner.start("B01", supervisor.root)
    assert next_child["record"]["number"] == "0002"
    assert supervisor.owner.finish(next_child) == supervisor.result
    assert supervisor.owner.charged == [4, 2, 2]


def test_image_grants_remain_charged_when_child_never_starts(smoke, supervisor, monkeypatch):
    def absent(*args, **kwargs):
        raise FileNotFoundError(errno.ENOENT, "controlled unavailable interpreter")

    monkeypatch.setattr(smoke.subprocess, "Popen", absent)
    for index in range(1, 9):
        with pytest.raises(FileNotFoundError):
            supervisor.owner.start("B02-prepare", supervisor.root)
        assert supervisor.owner.image_grants_charged == index * 8 * smoke.MIB
    with pytest.raises(TimeoutError, match="raw image grant"):
        supervisor.owner.start("B02-prepare", supervisor.root)
    assert supervisor.owner.calls == 8
    assert supervisor.owner.image_grants_charged == 64 * smoke.MIB
    assert supervisor.owner.charged == [0, 0, 0]


def test_existing_destination_refuses_even_if_source_catalog_is_invalid(worker, smoke):
    source = worker.fixture("source")
    (source / "catalog.sqlite3").write_bytes(b"invalid SQLite fixture")
    target = worker.root / "existing"
    target.mkdir(mode=0o700)
    (target / "original").write_bytes(b"preserve exact target bytes")
    source_before, target_before = smoke.inventory(source), smoke.inventory(target)
    record = worker.operation("restore", source, target, early_guard=True)
    assert record["outcome"] == "REFUSED"
    assert record["diagnostic"] == "destination_exists"
    assert all(value == 0 for value in record["events"].values())
    assert smoke.inventory(source) == source_before
    assert smoke.inventory(target) == target_before
    assert worker.used == [1, 0, 1]


def test_holder_lifetime_uses_shared_deadline_and_release_wait_stays_bounded(smoke, tmp_path):
    root = tmp_path / "records"
    root.mkdir(mode=0o700)
    driver = tmp_path / "holder.py"
    driver.write_text('print("{}")\n')
    now = [100.0]
    owner = smoke.Supervisor(sys.executable, root, driver, clock=lambda: now[0])
    pending = owner.start("holder", root)
    try:
        # A valid holder may remain live while the separate B02 child uses30s.
        assert pending["deadline"] == 280.0
        assert pending["record"]["image_grant_charged"] == 0
        now[0] = 132.0
        assert owner.finish(pending, wait_limit=2) == {}
    finally:
        if pending["process"].poll() is None:
            pending["process"].kill()
            pending["process"].wait(timeout=5)
    assert owner.calls == 1
    assert owner.charged == [0, 0, 0]


@pytest.mark.parametrize("mutation", ["bytes", "new_file", "empty_directory"])
def test_protected_tree_inventory_detects_changes_without_sqlite_open(
    smoke, tmp_path, monkeypatch, mutation
):
    source = tmp_path / "old-evidence"
    source.mkdir(mode=0o700)
    (source / "catalog.sqlite3").write_bytes(b"old bytes never queried as SQL")
    (source / "nested").mkdir(mode=0o700)
    (source / "nested" / "original.bin").write_bytes(b"unchanged")
    manifest = {
        "catalog.sqlite3": smoke.digest((source / "catalog.sqlite3").read_bytes()),
        "nested/original.bin": smoke.digest(b"unchanged"),
    }
    smoke.write_json(source / "artifact-files.json", manifest)

    def forbidden(*args, **kwargs):
        pytest.fail("Old evidence must be preserved only as raw bytes")

    monkeypatch.setattr(smoke.sqlite3, "connect", forbidden)
    before = smoke.check_prior(source)
    assert "artifact-files.json" in before["files"]
    if mutation == "bytes":
        old = (source / "catalog.sqlite3").read_bytes()
        (source / "catalog.sqlite3").write_bytes(bytes([old[0] ^ 1]) + old[1:])
    elif mutation == "new_file":
        (source / "nested" / "extra.bin").write_bytes(b"new")
    else:
        (source / "empty-new").mkdir(mode=0o700)
    assert smoke.inventory(source) != before
    if mutation != "empty_directory":
        with pytest.raises(AssertionError):
            smoke.check_prior(source)


def test_excess_physical_entries_refuse_before_catalog_open(worker, smoke):
    source = worker.fixture("source")
    for index in range(65):
        raw = f"extra safe orphan {index}".encode()
        (source / "objects" / "sha256" / smoke.digest(raw)).write_bytes(raw)
    before = smoke.inventory(source)
    record = worker.operation("backup", source, worker.root / "backup")
    assert record["outcome"] == "REFUSED"
    assert record["diagnostic"] == "entry_limit"
    assert record["events"]["sqlite_opens"] == 0
    assert record["events"]["file_reads"] == 0
    assert smoke.inventory(source) == before
    assert not (worker.root / "backup").exists()


def test_prior_report_over_one_mib_reaches_identity_without_child_admission(
    smoke, tmp_path, monkeypatch
):
    sources = []
    definitions = (
        ("controls", "job-controls-smoke", "installed_job_controls_acceptance_v1"),
        ("retention", "dataset-retention-smoke", "installed_dataset_retention_acceptance_v1"),
        ("faults", "dataset-faults-smoke", "installed_dataset_fault_budget_acceptance_v1"),
    )
    for name, directory, kind in definitions:
        root = tmp_path / name
        target = root / directory
        target.mkdir(parents=True, mode=0o700)
        raw = smoke.canonical({"kind": kind, "accepted": True, "padding": "x" * smoke.MIB})
        assert smoke.MIB < len(raw) < smoke.PRIOR_REPORT_LIMIT
        (target / "report.json").write_bytes(raw)
        smoke.write_json(
            root / "artifact-files.json", {directory + "/report.json": smoke.digest(raw)}
        )
        sources.append(root)
    reached = []

    def stop_at_identity(self, case, location, **kwargs):
        reached.append(case)
        raise RuntimeError("stop_after_all_prior_reports")

    def forbidden(*args, **kwargs):
        raise AssertionError("Metadata verification must not launch a child")

    monkeypatch.setattr(smoke.Supervisor, "invoke", stop_at_identity)
    monkeypatch.setattr(smoke.subprocess, "Popen", forbidden)
    report = tmp_path / "outer.json"
    records = tmp_path / "records"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "smoke_dataset_backup.py",
            "--python",
            sys.executable,
            "--report",
            str(report),
            "--records-dir",
            str(records),
            "--source-records",
            str(sources[0]),
            "--retention-records",
            str(sources[1]),
            "--fault-records",
            str(sources[2]),
        ],
    )
    assert smoke.main() == 1
    observed = json.loads(report.read_bytes())
    assert reached == ["identity"]
    assert observed["failure"] == {
        "type": "RuntimeError",
        "message": "stop_after_all_prior_reports",
    }
    assert observed["protected_sources_equal"] is True
    assert observed["budget"]["children_charged"] == 0
    assert observed["budget"]["grants_charged"] == [0, 0, 0]
    assert observed["observations"] == []
    assert observed["accepted"] is False


def test_prior_report_accepts_exact_metadata_boundary(smoke, tmp_path):
    directory = tmp_path / "job-controls-smoke"
    directory.mkdir()
    value = {"kind": "installed_job_controls_acceptance_v1", "accepted": True, "padding": ""}
    value["padding"] = "x" * (smoke.PRIOR_REPORT_LIMIT - len(smoke.canonical(value)))
    raw = smoke.canonical(value)
    assert len(raw) == smoke.PRIOR_REPORT_LIMIT
    (directory / "report.json").write_bytes(raw)
    assert smoke.read_prior_report(tmp_path, directory.name, value["kind"]) == value


def test_prior_report_over_metadata_boundary_refuses_before_open(smoke, tmp_path, monkeypatch):
    directory = tmp_path / "job-controls-smoke"
    directory.mkdir()
    target = directory / "report.json"
    with target.open("wb") as stream:
        stream.truncate(smoke.PRIOR_REPORT_LIMIT + 1)
    calls = []

    def forbidden(*args, **kwargs):
        calls.append(True)
        raise AssertionError("Over-limit metadata must refuse before open")

    with monkeypatch.context() as context:
        context.setattr(smoke.os, "open", forbidden)
        with pytest.raises(smoke.Refused, match="file_limit"):
            smoke.read_prior_report(
                tmp_path, directory.name, "installed_job_controls_acceptance_v1"
            )
    assert calls == []


def test_default_catalog_reads_and_outer_report_stay_one_mib(smoke, tmp_path):
    value = {"padding": "x" * smoke.MIB}
    raw = smoke.canonical(value)
    target = tmp_path / "large.json"
    target.write_bytes(raw)
    with pytest.raises(smoke.Refused, match="file_limit"):
        smoke.read_file(target)
    outer = tmp_path / "outer.json"
    with pytest.raises(ValueError, match="Evidence JSON limit exceeded"):
        smoke.write_json(outer, value)
    assert not outer.exists()
