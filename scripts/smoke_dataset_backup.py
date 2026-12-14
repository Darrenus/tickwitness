#!/usr/bin/env python3
"""Rehearse closed synthetic DatasetStore backup; this is not a recovery API."""

import argparse
import builtins
import errno
import fcntl
import hashlib
import importlib.abc
import io
import json
import os
import re
import selectors
import socket
import sqlite3
import stat
import subprocess
import sys
import time
import tomllib
from contextlib import ExitStack, contextmanager
from importlib import metadata
from pathlib import Path

CASES = tuple(f"B{number:02d}" for number in range(1, 9))
GRANTS = {
    "identity": (0, 0, 0),
    "B01": (2, 1, 1),
    "B02-prepare": (0, 0, 0),
    "holder": (0, 0, 0),
    "B02": (1, 0, 0),
    "B03": (3, 0, 0),
    "B04": (2, 0, 0),
    "B05": (2, 0, 0),
    "B06": (1, 0, 0),
    "B07": (5, 1, 4),
    "B08": (3, 1, 2),
}
SIDECARS = ("catalog.sqlite3-wal", "catalog.sqlite3-shm", "catalog.sqlite3-journal")
HASH = re.compile(r"[0-9a-f]{64}\Z")
MIB = 1024 * 1024
PRIOR_REPORT_LIMIT = 8 * MIB


class Refused(ValueError):
    """A declared experimental operation refused before publication."""


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def write_json(path, value, limit=MIB):
    raw = canonical(value)
    if len(raw) > limit:
        raise ValueError("Evidence JSON limit exceeded")
    with path.open("xb") as stream:
        stream.write(raw)


def fingerprint(info):
    return [
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
        info.st_nlink,
    ]


def safe(info, *, directory=False):
    valid = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if (
        not valid
        or info.st_uid != os.geteuid()
        or info.st_mode & 0o022
        or (not directory and info.st_nlink != 1)
    ):
        raise Refused("unsafe_entry")


def bounded_names(directory, limit=64):
    names = []
    with os.scandir(directory) as entries:
        for entry in entries:
            names.append(entry.name)
            if len(names) > limit:
                raise Refused("entry_limit")
    return sorted(names)


def read_file(path, limit=MIB):
    before = path.lstat()
    safe(before)
    if before.st_size > limit:
        raise Refused("file_limit")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, "rb") as stream:
        opened = os.fstat(stream.fileno())
        safe(opened)
        if fingerprint(before) != fingerprint(opened):
            raise Refused("file_changed")
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    if (
        len(raw) > limit
        or fingerprint(before) != fingerprint(after)
        or fingerprint(before) != fingerprint(path.lstat())
    ):
        raise Refused("file_changed_or_limit")
    return raw


def inventory(root):
    """Raw data inventory only; never open an old Catalog through SQLite."""
    safe(root.lstat(), directory=True)
    files = {}
    directories = []
    for path in sorted(root.rglob("*")):
        info = path.lstat()
        relative = str(path.relative_to(root))
        if stat.S_ISDIR(info.st_mode):
            safe(info, directory=True)
            directories.append(relative)
        else:
            raw = read_file(path, 64 * MIB)
            files[relative] = {"sha256": digest(raw), "size_bytes": len(raw)}
    return {"directories": directories, "files": files}


def install_guards():
    try:
        metadata.version("nautilus_trader")
    except metadata.PackageNotFoundError:
        pass
    else:
        raise AssertionError("An independent core-only installed wheel is required")

    class NoNative(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            if fullname.startswith("nautilus_trader"):
                raise AssertionError("No native import in backup rehearsal")

    sys.meta_path.insert(0, NoNative())
    from tickwitness.infrastructure.attempt_ledger import LocalAttemptLedger
    from tickwitness.infrastructure.bounded_replay import BoundedReplayAdapter
    from tickwitness.infrastructure.local_dataset_store import LocalDatasetStore
    from tickwitness.infrastructure.subprocess_replay import SubprocessReplayAdapter

    def forbidden(*args, **kwargs):
        raise AssertionError("No research execution, authority, subprocess or network")

    for owner in (LocalAttemptLedger, BoundedReplayAdapter, SubprocessReplayAdapter):
        owner.__init__ = forbidden
    for name in ("reserve", "reserve_with_nonce", "bind_intent", "publish"):
        setattr(LocalAttemptLedger, name, forbidden)
    socket.socket = forbidden
    socket.create_connection = forbidden
    subprocess.Popen = forbidden
    return LocalDatasetStore


class Worker:
    def __init__(self, root, grant, deadline, image_limit=8 * MIB):
        self.root = root
        self.grant = grant
        self.deadline = deadline
        self.used = [0, 0, 0]
        self.actual = {
            "sqlite_backup_started": 0,
            "sqlite_backup_completed": 0,
            "operations_started": 0,
            "operations_returned": 0,
            "restore_attempts_started": 0,
            "restore_publications": 0,
        }
        self.operations = []
        self.image_bytes = 0
        self.image_limit = image_limit
        self.Store = None

    def tick(self):
        if time.monotonic() >= self.deadline:
            raise TimeoutError("Frozen shared rehearsal deadline exhausted")

    def charge(self, index):
        self.tick()
        if self.used[index] >= self.grant[index]:
            raise TimeoutError("Frozen child admission grant exhausted")
        self.used[index] += 1

    def image(self, name, root):
        """Closed raw image, including sidecars; no SQL handles may be live."""
        target = self.root / "images" / name
        target.mkdir(parents=True)
        files = {}
        facts = {}
        total = 0
        for path in sorted(root.rglob("*")):
            info = path.lstat()
            relative = path.relative_to(root)
            if stat.S_ISDIR(info.st_mode):
                safe(info, directory=True)
                (target / relative).mkdir(exist_ok=True)
                continue
            raw = read_file(path)
            total += len(raw)
            if total > 8 * MIB or self.image_bytes + len(raw) > self.image_limit:
                raise Refused("raw_image_limit")
            self.image_bytes += len(raw)
            (target / relative).parent.mkdir(parents=True, exist_ok=True)
            (target / relative).write_bytes(raw)
            files[str(relative)] = {"sha256": digest(raw), "size_bytes": len(raw)}
            facts[str(relative)] = fingerprint(info)
        return {
            "image": str(target.relative_to(self.root)),
            "files": files,
            "fingerprints": facts,
            "sqlite_opened": False,
        }

    def fixture(self, name, *, complete=False):
        self.tick()
        root = self.root / name
        owner = self.Store(root)
        entries = []
        for number in range(3 if complete else 1):
            record = owner.publish(
                b"fixed shared synthetic raw\n",
                f"synthetic normalized {number}\n".encode(),
                {"fixture_only": True, "number": number},
            )
            entries.append(record.dataset_id)
        if complete:
            connection = sqlite3.connect(root / "catalog.sqlite3")
            try:
                connection.execute("DELETE FROM datasets WHERE dataset_id=?", (entries[-1],))
                connection.commit()
            finally:
                connection.close()
            raw = b"safe synthetic unreferenced object\n"
            (root / "objects" / "sha256" / digest(raw)).write_bytes(raw)
        assert not any((root / name).exists() for name in SIDECARS)
        return root

    @contextmanager
    def gate(self, root):
        initial = root.lstat()
        safe(initial, directory=True)
        descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            opened = os.fstat(descriptor)
            safe(opened, directory=True)
            if (opened.st_dev, opened.st_ino) != (initial.st_dev, initial.st_ino):
                raise Refused("root_changed")
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise Refused("maintenance_busy") from error
            try:
                yield {"device": opened.st_dev, "inode": opened.st_ino, "lock": "EX"}
            finally:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)

    def namespace(self, root):
        names = set(bounded_names(root, 6))
        if names.intersection(SIDECARS):
            raise Refused("sidecar_present")
        if names != {"catalog.sqlite3", "objects", "manifests"}:
            raise Refused("unknown_namespace")
        safe((root / "objects").lstat(), directory=True)
        descriptor = os.open(root / "objects", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            if bounded_names(descriptor, 1) != ["sha256"]:
                raise Refused("unknown_namespace")
        finally:
            os.close(descriptor)

    def catalog(self, root, events):
        self.tick()
        events["sqlite_opens"] += 1
        connection = sqlite3.connect(
            (root / "catalog.sqlite3").as_uri() + "?mode=ro&immutable=1",
            uri=True,
            isolation_level=None,
            timeout=0,
        )
        try:
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("BEGIN")
            self.Store._check_schema(connection)
            rows = connection.execute(
                "SELECT dataset_id,manifest_sha256,sealed FROM datasets "
                "ORDER BY dataset_id LIMIT 65"
            ).fetchall()
            if len(rows) > 64:
                raise Refused("entry_limit")
            for row in rows:
                self.Store._validate_row(row)
            return rows
        except (sqlite3.Error, ValueError) as error:
            raise Refused("unsupported_or_invalid_catalog") from error
        finally:
            connection.close()

    def snapshot(self, root, events):
        self.namespace(root)
        blobs = {}
        fingerprints = {}
        with ExitStack() as stack:
            directory_facts = {}
            for directory in (
                root,
                root / "objects",
                root / "objects" / "sha256",
                root / "manifests",
            ):
                initial = directory.lstat()
                safe(initial, directory=True)
                descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                stack.callback(os.close, descriptor)
                info = os.fstat(descriptor)
                safe(info, directory=True)
                if (initial.st_dev, initial.st_ino) != (info.st_dev, info.st_ino):
                    raise Refused("directory_changed")
                directory_facts[directory] = (info.st_dev, info.st_ino)
            manifests = [root / "manifests" / name for name in bounded_names(root / "manifests")]
            objects = [
                root / "objects" / "sha256" / name
                for name in bounded_names(root / "objects" / "sha256", 64 - len(manifests))
            ]
            paths = [root / "catalog.sqlite3", *manifests, *objects]
            total = 0
            for path in paths:
                self.tick()
                limit = 16_384 if path.parent == root / "manifests" else MIB
                events["file_reads"] += 1
                raw = read_file(path, limit)
                total += len(raw)
                if total > 8 * MIB:
                    raise Refused("snapshot_byte_limit")
                relative = str(path.relative_to(root))
                blobs[relative] = raw
                fingerprints[relative] = fingerprint(path.lstat())
                expected = path.stem if path.parent == root / "manifests" else path.name
                if path != root / "catalog.sqlite3":
                    if HASH.fullmatch(expected) is None or digest(raw) != expected:
                        raise Refused("invalid_content")
                    if path.parent == root / "manifests" and path.suffix != ".json":
                        raise Refused("unknown_manifest")
            rows = self.catalog(root, events)
            manifest_ids = set()
            for path in manifests:
                raw = blobs[str(path.relative_to(root))]
                try:
                    document = json.loads(raw)
                    if canonical(document) != raw or set(document) != {
                        "schema_version",
                        "format_id",
                        "objects",
                    }:
                        raise ValueError("Invalid manifest")
                    if (
                        type(document["schema_version"]) is not int
                        or document["schema_version"] != 1
                    ):
                        raise ValueError("Unsupported manifest")
                    self.Store._validate_format(document["format_id"])
                    roles = document["objects"]
                    if not isinstance(roles, dict) or set(roles) != {"raw", "normalized", "report"}:
                        raise ValueError("Invalid roles")
                    for role, reference in roles.items():
                        if not isinstance(reference, dict) or set(reference) != {
                            "sha256",
                            "size_bytes",
                            "ref",
                        }:
                            raise ValueError("Invalid reference")
                        sha, size = reference["sha256"], reference["size_bytes"]
                        if (
                            not isinstance(sha, str)
                            or HASH.fullmatch(sha) is None
                            or type(size) is not int
                            or size < 0
                        ):
                            raise ValueError("Invalid reference identity")
                        if reference["ref"] != "objects/sha256/" + sha:
                            raise ValueError("Invalid reference path")
                        payload = blobs.get(reference["ref"])
                        if payload is None or len(payload) != size:
                            raise ValueError("Missing or mis-sized referenced object")
                        if role == "report":
                            report = json.loads(payload)
                            if not isinstance(report, dict) or canonical(report) != payload:
                                raise ValueError("Report must be a canonical object")
                    manifest_ids.add(path.stem)
                except (ValueError, TypeError, KeyError) as error:
                    raise Refused("invalid_manifest_or_reference") from error
            if any(row[0] not in manifest_ids for row in rows):
                raise Refused("missing_catalog_manifest")
            self.namespace(root)
            for directory, expected in directory_facts.items():
                info = directory.lstat()
                safe(info, directory=True)
                if (info.st_dev, info.st_ino) != expected:
                    raise Refused("directory_changed")
            for relative, expected in fingerprints.items():
                if fingerprint((root / relative).lstat()) != expected:
                    raise Refused("file_changed")
        return {"blobs": blobs, "fingerprints": fingerprints, "rows": rows}

    def summary(self, snapshot):
        return {
            "catalog_rows": snapshot["rows"],
            "files": {
                name: {"sha256": digest(raw), "size_bytes": len(raw)}
                for name, raw in snapshot["blobs"].items()
            },
            "fingerprints": snapshot["fingerprints"],
        }

    @contextmanager
    def payload_guard(self, root, enabled, events):
        if not enabled:
            yield
            return
        original_open, original_io, original_builtin = os.open, io.open, builtins.open
        original_connect = sqlite3.connect

        def check(path):
            if isinstance(path, (str, bytes, os.PathLike)):
                candidate = Path(os.fsdecode(path))
                if (
                    candidate.is_absolute()
                    and candidate.is_relative_to(root)
                    and candidate != root
                    and (
                        candidate.name == "catalog.sqlite3"
                        or candidate.parent in (root / "manifests", root / "objects" / "sha256")
                    )
                ):
                    events["forbidden_payload_attempts"] += 1
                    raise AssertionError("Admission guard detected premature source payload IO")

        def opened(path, *args, **kwargs):
            check(path)
            return original_open(path, *args, **kwargs)

        def io_open(path, *args, **kwargs):
            check(path)
            return original_io(path, *args, **kwargs)

        def builtin_open(path, *args, **kwargs):
            check(path)
            return original_builtin(path, *args, **kwargs)

        def connect(*args, **kwargs):
            events["forbidden_payload_attempts"] += 1
            raise AssertionError("Admission guard detected premature SQL open")

        os.open, io.open, builtins.open, sqlite3.connect = opened, io_open, builtin_open, connect
        try:
            yield
        finally:
            os.open, io.open, builtins.open = original_open, original_io, original_builtin
            sqlite3.connect = original_connect

    def sync_tree(self, root):
        for path in sorted(root.rglob("*"), reverse=True):
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def operation(self, kind, source, target, *, fault=None, early_guard=False):
        self.charge(0)
        if kind == "restore":
            self.charge(2)
            self.actual["restore_attempts_started"] += 1
        self.actual["operations_started"] += 1
        number = len(self.operations) + 1
        record = {
            "kind": kind,
            "source": source.name,
            "target": target.name,
            "outcome": "UNKNOWN",
            "published": False,
            "durability": "UNKNOWN",
            "events": {"file_reads": 0, "sqlite_opens": 0, "forbidden_payload_attempts": 0},
            "fault": fault,
            "fault_hits": [],
            "stage": None,
        }
        self.operations.append(record)
        stage = target.with_name(".stage-" + target.name)
        try:
            if source.parent != self.root or target.parent != self.root or source == target:
                raise Refused("private_parent_required")
            if target.exists() or target.is_symlink():
                raise Refused("destination_exists")
            with (
                self.payload_guard(source, early_guard, record["events"]),
                self.gate(source) as lock,
            ):
                record["gate"] = lock
                original = self.snapshot(source, record["events"])
                record["source_before"] = self.summary(original)
                record["source_image_before"] = self.image(
                    f"operation-{number}-source-before", source
                )
                stage.mkdir(mode=0o700)
                (stage / "objects" / "sha256").mkdir(parents=True, mode=0o700)
                (stage / "manifests").mkdir(mode=0o700)
                record["stage"] = stage.name
                if kind == "backup":
                    self.charge(1)
                    record["sqlite_backup"] = {"started": False, "completed": False, "progress": []}
                    record["events"]["sqlite_opens"] += 1
                    source_connection = sqlite3.connect(
                        (source / "catalog.sqlite3").as_uri() + "?mode=ro&immutable=1",
                        uri=True,
                        timeout=0,
                    )
                    try:
                        record["events"]["sqlite_opens"] += 1
                        destination_connection = sqlite3.connect(
                            stage / "catalog.sqlite3", timeout=0
                        )
                        try:

                            def progress(status, remaining, total):
                                self.tick()
                                record["sqlite_backup"]["progress"].append(
                                    [status, remaining, total]
                                )

                            self.actual["sqlite_backup_started"] += 1
                            record["sqlite_backup"]["started"] = True
                            source_connection.backup(
                                destination_connection, pages=64, progress=progress, sleep=0
                            )
                            record["sqlite_backup"]["completed"] = True
                            self.actual["sqlite_backup_completed"] += 1
                        finally:
                            destination_connection.close()
                    finally:
                        source_connection.close()
                for relative, raw in original["blobs"].items():
                    if kind == "backup" and relative == "catalog.sqlite3":
                        continue
                    self.tick()
                    path = stage / relative
                    with path.open("xb") as stream:
                        if fault == "prefix_enospc" and not record["fault_hits"]:
                            prefix = raw[: max(1, len(raw) // 2)]
                            written = stream.write(prefix)
                            stream.flush()
                            record["fault_hits"].append(
                                {
                                    "origin": "injected_boundary",
                                    "errno": errno.ENOSPC,
                                    "file": relative,
                                    "requested": len(raw),
                                    "written": written,
                                    "actual_partial_size": os.fstat(stream.fileno()).st_size,
                                }
                            )
                            raise OSError(errno.ENOSPC, "Declared real-prefix restore failure")
                        if stream.write(raw) != len(raw):
                            raise OSError(errno.EIO, "Incomplete fixture copy")
                restored = self.snapshot(stage, record["events"])
                expected_content = {
                    key: value
                    for key, value in original["blobs"].items()
                    if key != "catalog.sqlite3"
                }
                actual_content = {
                    key: value
                    for key, value in restored["blobs"].items()
                    if key != "catalog.sqlite3"
                }
                assert expected_content == actual_content and original["rows"] == restored["rows"]
                record["prepared"] = self.summary(restored)
                record["prepared_image"] = self.image(f"operation-{number}-prepared", stage)
                after = self.snapshot(source, record["events"])
                assert original == after
                record["source_after"] = self.summary(after)
                record["source_image_after"] = self.image(
                    f"operation-{number}-source-after", source
                )
                self.sync_tree(stage)
                self.tick()
                assert not target.exists()
                os.rename(stage, target)
                record["published"] = True
                if kind == "restore":
                    self.actual["restore_publications"] += 1
                parent = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    if fault == "parent_fsync":
                        record["fault_hits"].append(
                            {
                                "origin": "injected_boundary",
                                "errno": errno.EIO,
                                "operation": "private_parent_fsync",
                                "device": os.fstat(parent).st_dev,
                                "inode": os.fstat(parent).st_ino,
                            }
                        )
                        raise OSError(errno.EIO, "Declared post-rename parent fsync uncertainty")
                    os.fsync(parent)
                finally:
                    os.close(parent)
                record["outcome"] = "COMPLETED"
                record["durability"] = "SYNC_CONFIRMED_IN_REHEARSAL"
        except Refused as error:
            record["outcome"] = "REFUSED"
            record["diagnostic"] = str(error)
        except OSError as error:
            record["outcome"] = "IO_UNCONFIRMED" if record["published"] else "NOT_PUBLISHED"
            record["error"] = {
                "type": type(error).__name__,
                "errno": error.errno,
                "message": str(error),
            }
        finally:
            if stage.exists():
                record["stage_preserved"] = self.image(f"operation-{number}-failed-stage", stage)
            if target.exists():
                record["target_image"] = self.image(f"operation-{number}-target", target)
            write_json(self.root / f"operation-{number}.json", record)
        self.actual["operations_returned"] += 1
        return record

    def public_read(self, name, root, *, prepare=False):
        self.tick()
        before = self.image(name + "-before-reader", root)
        preparation = None
        if prepare:
            self.tick()
            self.Store(root)
            preparation = {
                "declared_restored_copy_rw_initialization": True,
                "sidecars_after": [name for name in SIDECARS if (root / name).exists()],
                "after_preparation_before_read": self.image(name + "-after-preparation", root),
            }
        self.tick()
        owner = self.Store(root, create=False)
        values = {}
        for record in owner.list_datasets():
            self.tick()
            assert owner.get(record.dataset_id) == record
            values[record.dataset_id] = {
                "manifest": record.manifest,
                "artifacts": {
                    role: raw.hex() for role, raw in owner.read_artifacts(record.dataset_id).items()
                },
            }
        after = self.image(name + "-after-reader", root)
        return {
            "values": values,
            "source_create": False,
            "preparation": preparation,
            "before": before,
            "after": after,
            "sidecars_after": [name for name in SIDECARS if (root / name).exists()],
            "later_catalog_rows": "UNKNOWN",
            "later_rows_queried": False,
        }

    def expect_refusal(self, source, target, diagnostic, *, early=False):
        self.tick()
        before = self.image(f"refusal-{len(self.operations) + 1}-before", source)
        result = self.operation("backup", source, target, early_guard=early)
        after = self.image(f"refusal-{len(self.operations)}-after", source)
        assert result["outcome"] == "REFUSED" and result["diagnostic"] == diagnostic
        assert not target.exists() and before["files"] == after["files"]
        assert before["fingerprints"] == after["fingerprints"]
        if early:
            assert result["events"] == {
                "file_reads": 0,
                "sqlite_opens": 0,
                "forbidden_payload_attempts": 0,
            }
        return {"operation": result, "before": before, "after": after}

    def run(self, case):
        self.tick()
        result = {"case_id": case, "observations": []}
        if case == "B02-prepare":
            source = self.fixture("source")
            result["before"] = self.image("holder-preparation", source)
        elif case == "B02":
            result["observations"].append(
                self.expect_refusal(
                    self.root / "source", self.root / "backup", "maintenance_busy", early=True
                )
            )
        elif case in ("B01", "B07", "B08"):
            source = self.fixture("source", complete=True)
            backup = self.root / "backup"
            first = self.operation("backup", source, backup)
            assert first["outcome"] == "COMPLETED" and first["sqlite_backup"]["completed"] is True
            result["observations"].append(first)
            if case == "B01":
                destination = self.root / "restored"
                restored = self.operation("restore", backup, destination)
                assert restored["outcome"] == "COMPLETED"
                source_read = self.public_read("source-public", source)
                restored_read = self.public_read("restored-public", destination, prepare=True)
                assert (
                    source_read["values"] == restored_read["values"]
                    and len(source_read["values"]) == 2
                )
                result.update(source_public_read=source_read, restored_public_read=restored_read)
                result["observations"].append(restored)
            elif case == "B07":
                destination = self.root / "restored"
                restored = self.operation("restore", backup, destination)
                assert restored["outcome"] == "COMPLETED"
                result["observations"].append(restored)
                for name in ("restored", "existing-empty", "existing-nonempty"):
                    target = self.root / name
                    if name != "restored":
                        target.mkdir(mode=0o700)
                    if name == "existing-nonempty":
                        (target / "preserve.txt").write_bytes(b"existing fixture content\n")
                    before = inventory(target)
                    operation = self.operation("restore", backup, target)
                    after = inventory(target)
                    assert (
                        before == after
                        and operation["outcome"] == "REFUSED"
                        and operation["diagnostic"] == "destination_exists"
                    )
                    result["observations"].append(
                        {"operation": operation, "before": before, "after": after}
                    )
            else:
                for fault in ("prefix_enospc", "parent_fsync"):
                    target = self.root / fault
                    operation = self.operation("restore", backup, target, fault=fault)
                    assert len(operation["fault_hits"]) == 1
                    if fault == "prefix_enospc":
                        assert operation["outcome"] == "NOT_PUBLISHED" and not target.exists()
                        assert operation["fault_hits"][0]["written"] > 0
                    else:
                        assert operation["outcome"] == "IO_UNCONFIRMED" and target.exists()
                        operation["independent_content_readback"] = self.public_read(
                            "uncertain-public", target, prepare=True
                        )
                        assert operation["durability"] == "UNKNOWN"
                    result["observations"].append(operation)
        elif case == "B03":
            for index, marker in enumerate(SIDECARS):
                source = self.fixture(f"source-{index}")
                (source / marker).write_bytes(b"explicit synthetic sidecar admission marker\n")
                result["observations"].append(
                    self.expect_refusal(
                        source, self.root / f"backup-{index}", "sidecar_present", early=True
                    )
                )
        elif case == "B04":
            for variant in ("missing", "corrupt"):
                source = self.fixture("source-" + variant)
                manifest = json.loads(next((source / "manifests").iterdir()).read_bytes())
                path = source / manifest["objects"]["raw"]["ref"]
                if variant == "missing":
                    path.unlink()
                    reason = "invalid_manifest_or_reference"
                else:
                    raw = path.read_bytes()
                    path.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
                    reason = "invalid_content"
                observation = self.expect_refusal(source, self.root / ("backup-" + variant), reason)
                observation["fault_origin"] = "declared_fixture_mutation"
                result["observations"].append(observation)
        elif case == "B05":
            for version in (0, 2):
                source = self.fixture(f"source-{version}")
                connection = sqlite3.connect(source / "catalog.sqlite3")
                try:
                    connection.execute(f"PRAGMA user_version={version}")
                finally:
                    connection.close()
                assert not any((source / name).exists() for name in SIDECARS)
                result["observations"].append(
                    self.expect_refusal(
                        source, self.root / f"backup-{version}", "unsupported_or_invalid_catalog"
                    )
                )
        elif case == "B06":
            source = self.fixture("source")
            (source / "reservations").mkdir(mode=0o700)
            (source / "reservations" / "marker.txt").write_bytes(
                b"synthetic mixed namespace, never an authority\n"
            )
            result["observations"].append(
                self.expect_refusal(source, self.root / "backup", "unknown_namespace", early=True)
            )
        else:
            raise AssertionError("Unknown fixed case")
        result.update(charged=self.used, actual=self.actual, raw_image_bytes=self.image_bytes)
        write_json(self.root / (case + "-result.json"), result)
        return result


class Supervisor:
    def __init__(self, interpreter, root, driver, *, clock=time.monotonic):
        self.interpreter = interpreter
        self.root = root
        self.driver = driver
        self.clock = clock
        self.started = clock()
        self.calls = 0
        self.charged = [0, 0, 0]
        self.image_grants_charged = 0
        self.transcript_bytes = 0
        self.transcripts = root / "transcripts"
        self.transcripts.mkdir()
        self.pending = []
        self.attempts = []
        self.entry_bytes = driver.read_bytes()
        self.entry = self.entry_bytes.decode("utf-8")

    def persist(self, path, value):
        raw = value if isinstance(value, bytes) else canonical(value)
        if len(raw) > MIB or self.transcript_bytes + len(raw) > 8 * MIB:
            raise ValueError("Frozen transcript evidence budget exhausted")
        self.transcript_bytes += len(raw)
        with path.open("xb") as stream:
            stream.write(raw)

    def remaining(self):
        return 180 - (self.clock() - self.started)

    def start(self, case, location, *, image_limit=8 * MIB):
        grant = GRANTS[case]
        if case in ("identity", "holder"):
            image_limit = 0
        if self.remaining() <= 0 or self.calls >= 24:
            raise TimeoutError("Frozen parent child admission budget exhausted")
        if any(
            used + allowed > cap
            for used, allowed, cap in zip(self.charged, grant, (32, 8, 8), strict=True)
        ):
            raise TimeoutError("Frozen parent operation grant budget exhausted")
        if (
            image_limit < 0
            or image_limit > 8 * MIB
            or self.image_grants_charged + image_limit > 64 * MIB
        ):
            raise TimeoutError("Frozen parent raw image grant budget exhausted")
        self.calls += 1
        self.charged = [used + allowed for used, allowed in zip(self.charged, grant, strict=True)]
        self.image_grants_charged += image_limit
        number = f"{self.calls:04d}"
        deadline = self.started + 180
        argv = [
            self.interpreter,
            "-I",
            "-B",
            str(self.driver),
            "--worker",
            case,
            "--location",
            str(location),
            "--grant",
            json.dumps(grant),
            "--deadline",
            str(deadline),
            "--image-limit",
            str(image_limit),
            "--driver-sha256",
            digest(self.entry_bytes),
        ]
        record = {
            "number": number,
            "charged_child": self.calls,
            "case": case,
            "grant_charged": list(grant),
            "parent_grants_charged": self.charged[:],
            "argv": argv,
            "entry": ["file", str(self.driver), self.entry],
            "driver_sha256": digest(self.entry_bytes),
            "image_grant_charged": image_limit,
            "pid": None,
            "started": False,
            "actual_execution": "UNKNOWN",
            "exit_code": None,
            "actual_operation_counters": "UNKNOWN",
        }
        self.attempts.append(record)
        self.persist(self.transcripts / (number + "-admission.json"), record)
        try:
            if self.remaining() <= 0:
                raise TimeoutError("Deadline exhausted after charged admission; no child started")
            process = subprocess.Popen(
                argv, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE
            )
        except OSError as error:
            record["startup_error"] = {
                "type": type(error).__name__,
                "errno": error.errno,
                "message": str(error),
            }
            self.persist(self.transcripts / (number + "-startup-error.json"), record)
            raise
        record.update(pid=process.pid, started=True)
        pending = {
            "process": process,
            "record": record,
            "number": number,
            "deadline": deadline if case == "holder" else min(deadline, self.clock() + 30),
            "finished": False,
        }
        self.pending.append(pending)
        self.persist(
            self.transcripts / (number + "-started.json"),
            {key: value for key, value in record.items() if key != "entry"},
        )
        return pending

    def capture(self, pending, allowance):
        """Drain raw pipes with one combined cap; never capture then check size."""
        process = pending["process"]
        streams = {process.stdout: bytearray(), process.stderr: bytearray()}
        captured = 0
        timed_out = False
        complete = True
        cleanup = None
        deadline = self.clock() + max(0, allowance)
        with selectors.DefaultSelector() as selector:
            for stream in streams:
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ)
            while selector.get_map():
                remaining = deadline - self.clock()
                if remaining <= 0:
                    timed_out = True
                    break
                for key, _ in selector.select(min(0.05, remaining)):
                    raw = os.read(key.fileobj.fileno(), min(65_536, MIB - captured + 1))
                    if not raw:
                        selector.unregister(key.fileobj)
                        continue
                    allowed = min(len(raw), MIB - captured)
                    streams[key.fileobj].extend(raw[:allowed])
                    captured += allowed
                    if allowed != len(raw):
                        complete = False
                        break
                if not complete:
                    break
            if timed_out or not complete:
                cleanup_started = self.clock()
                if process.poll() is None:
                    process.kill()
                try:
                    process.wait(timeout=5)
                    reaped = True
                except subprocess.TimeoutExpired:
                    reaped = False
                cleanup = {
                    "elapsed_seconds": self.clock() - cleanup_started,
                    "reap_confirmed": reaped,
                }
            else:
                try:
                    process.wait(timeout=max(0, deadline - self.clock()))
                except subprocess.TimeoutExpired:
                    timed_out = True
                    cleanup_started = self.clock()
                    if process.poll() is None:
                        process.kill()
                    try:
                        process.wait(timeout=5)
                        reaped = True
                    except subprocess.TimeoutExpired:
                        reaped = False
                    cleanup = {
                        "elapsed_seconds": self.clock() - cleanup_started,
                        "reap_confirmed": reaped,
                    }
        out, err = (bytes(streams[stream]) for stream in (process.stdout, process.stderr))
        process.stdout.close()
        process.stderr.close()
        return out, err, timed_out, complete, cleanup

    def finish(self, pending, *, wait_limit=None):
        process, record = pending["process"], pending["record"]
        allowance = min(pending["deadline"] - self.clock(), self.remaining())
        if wait_limit is not None:
            allowance = min(allowance, wait_limit)
        out, err, timed_out, output_complete, cleanup = self.capture(pending, allowance)
        pending["finished"] = True
        for label, raw in (("stdout", out), ("stderr", err)):
            path = self.transcripts / (pending["number"] + "." + label + ".bin")
            self.persist(path, raw)
            record[label + "_raw"] = {
                "path": str(path.relative_to(self.root)),
                "sha256": digest(raw),
                "size_bytes": len(raw),
                "complete": output_complete and not timed_out,
            }
        record.update(
            stdout_preview=out[:4096].decode("utf-8", errors="backslashreplace"),
            stderr_preview=err[:4096].decode("utf-8", errors="backslashreplace"),
            decoded_previews_complete=len(out) <= 4096 and len(err) <= 4096,
            exit_code=process.returncode,
            timed_out=timed_out,
            cleanup=cleanup,
            output_complete=output_complete,
            actual_execution="COMPLETED"
            if process.returncode == 0 and output_complete and not timed_out
            else "UNKNOWN",
        )
        result = None
        parse_error = None
        if not timed_out and output_complete and process.returncode == 0 and not err:
            try:
                result = json.loads(out)
                if not isinstance(result, dict):
                    raise ValueError("Helper result must be an object")
                if "charged" in result:
                    charged = result["charged"]
                    if len(charged) != 3 or any(
                        type(value) is not int or value < 0 or value > cap
                        for value, cap in zip(charged, record["grant_charged"], strict=True)
                    ):
                        raise ValueError("Child counters exceed its retained parent grant")
                    actual = result["actual"]
                    if any(type(value) is not int or value < 0 for value in actual.values()):
                        raise ValueError("Invalid actual child counter")
                    if not (
                        actual["sqlite_backup_completed"]
                        <= actual["sqlite_backup_started"]
                        <= charged[1]
                        and actual["restore_publications"]
                        <= actual["restore_attempts_started"]
                        <= charged[2]
                        and actual["operations_returned"]
                        <= actual["operations_started"]
                        <= charged[0]
                    ):
                        raise ValueError("Actual operations exceed charged admissions")
                    record["actual_operation_counters"] = actual
                else:
                    if any(record["grant_charged"]):
                        raise ValueError("Child with an operation grant omitted actual counters")
                    record["actual_operation_counters"] = "NOT_APPLICABLE_NO_OPERATION_GRANT"
            except (ValueError, TypeError, KeyError) as error:
                parse_error = error
                record["actual_execution"] = "UNKNOWN"
                record["result_validation_error"] = {
                    "type": type(error).__name__,
                    "message": str(error),
                }
        self.persist(self.transcripts / (pending["number"] + "-completion.json"), record)
        if timed_out or not output_complete:
            raise TimeoutError("Incomplete/timeout child; parent grants remain charged")
        if process.returncode != 0 or err:
            raise AssertionError("Unexpected backup helper failure: " + record["stderr_preview"])
        if parse_error is not None:
            raise parse_error
        return result

    def invoke(self, case, location, **kwargs):
        return self.finish(self.start(case, location, **kwargs))


def worker_main(args):
    if digest(Path(__file__).read_bytes()) != args.driver_sha256:
        raise AssertionError("Rehearsal helper entry changed after parent admission")
    worker = Worker(args.location, json.loads(args.grant), args.deadline, args.image_limit)
    worker.Store = install_guards()
    if args.worker == "identity":
        import tickwitness

        result = {
            "executable": sys.executable,
            "prefix": sys.prefix,
            "base_prefix": sys.base_prefix,
            "effective_uid": os.geteuid(),
            "project_version": metadata.version("tickwitness"),
            "package_file": tickwitness.__file__,
            "native_distribution": None,
        }
    elif args.worker == "holder":
        source = args.location / "source"
        worker.tick()
        with worker.gate(source) as identity:
            ready = {**identity, "pid": os.getpid(), "source": str(source)}
            pending_ready = args.location / "holder-ready.pending.json"
            write_json(pending_ready, ready)
            os.rename(pending_ready, args.location / "holder-ready.json")
            while not (args.location / "holder-release").exists():
                worker.tick()
                time.sleep(0.01)
        result = {**ready, "released": True}
    else:
        try:
            result = worker.run(args.worker)
        except Exception as error:
            write_json(
                args.location / (args.worker + "-worker-failure.json"),
                {
                    "case_id": args.worker,
                    "error": {"type": type(error).__name__, "message": str(error)},
                    "charged": worker.used,
                    "actual": worker.actual,
                    "raw_image_bytes": worker.image_bytes,
                    "operations": worker.operations,
                },
            )
            raise
    raw = canonical(result)
    if len(raw) > MIB:
        raise ValueError("Frozen child stdout limit exceeded")
    sys.stdout.buffer.write(raw + b"\n")
    return 0


def check_prior(root):
    before = inventory(root)
    manifest = json.loads(read_file(root / "artifact-files.json", 64 * MIB))
    assert manifest == {
        name: row["sha256"]
        for name, row in before["files"].items()
        if name != "artifact-files.json"
    }
    return before


def read_prior_report(root, directory, kind):
    # Protected metadata follows the existing recovery JSON-record bound.
    # Catalog/CAS, child streams and this driver's own report retain 1MiB.
    prior = json.loads(read_file(root / directory / "report.json", PRIOR_REPORT_LIMIT))
    assert isinstance(prior, dict) and prior.get("kind") == kind and prior.get("accepted") is True
    return prior


def inventory_reference(records, name, value):
    path = records / (name + ".json")
    raw = canonical(value)
    write_json(path, value, 8 * MIB)
    return {
        "path": path.name,
        "sha256": digest(raw),
        "size_bytes": len(raw),
        "regular_files": len(value.get("files", {})),
        "directories": len(value.get("directories", [])),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=(*CASES, "identity", "B02-prepare", "holder"))
    parser.add_argument("--location", type=Path)
    parser.add_argument("--grant")
    parser.add_argument("--deadline", type=float)
    parser.add_argument("--image-limit", type=int, default=8 * MIB)
    parser.add_argument("--driver-sha256")
    for name in (
        "python",
        "report",
        "records-dir",
        "source-records",
        "retention-records",
        "fault-records",
    ):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    if args.worker:
        return worker_main(args)
    required = (
        args.python,
        args.report,
        args.records_dir,
        args.source_records,
        args.retention_records,
        args.fault_records,
    )
    if any(value is None for value in required):
        parser.error("All six outer paths are required")
    for source in (args.source_records, args.retention_records, args.fault_records):
        safe(source.lstat(), directory=True)
    sources = [
        path.resolve() for path in (args.source_records, args.retention_records, args.fault_records)
    ]
    destinations = [args.report.resolve(), args.records_dir.resolve()]
    for target in destinations:
        if target.exists() or target.is_symlink():
            raise FileExistsError("Rehearsal output destinations must be new")
        if any(
            target.is_relative_to(source) or source.is_relative_to(target) for source in sources
        ):
            raise ValueError("Outputs and protected evidence must be disjoint")
    if destinations[0].is_relative_to(destinations[1]) or destinations[1].is_relative_to(
        destinations[0]
    ):
        raise ValueError("Report and records must be disjoint")
    args.records_dir.mkdir(mode=0o700)
    cases = args.records_dir / "cases"
    cases.mkdir(mode=0o700)
    driver = Path(__file__).resolve()
    interpreter = str(args.python.parent.resolve() / args.python.name)
    supervisor = Supervisor(interpreter, args.records_dir, driver)
    before = {}
    after = {}
    observations = []
    identity = None
    failure = None
    before_references = {}
    after_references = {}
    try:
        for name, source in zip(("controls", "retention", "faults"), sources, strict=True):
            before[name] = check_prior(source)
            before_references[name] = inventory_reference(
                args.records_dir, "protected-" + name + "-before", before[name]
            )
        for source, directory, kind in zip(
            sources,
            ("job-controls-smoke", "dataset-retention-smoke", "dataset-faults-smoke"),
            (
                "installed_job_controls_acceptance_v1",
                "installed_dataset_retention_acceptance_v1",
                "installed_dataset_fault_budget_acceptance_v1",
            ),
            strict=True,
        ):
            read_prior_report(source, directory, kind)
        identity = supervisor.invoke("identity", cases)
        expected_version = tomllib.loads((driver.parents[1] / "pyproject.toml").read_text())[
            "project"
        ]["version"]
        assert (
            identity["executable"] == interpreter
            and identity["project_version"] == expected_version
        )
        assert identity["native_distribution"] is None
        for case in CASES:
            location = cases / case
            location.mkdir(mode=0o700)
            if case == "B02":
                prepared = supervisor.invoke("B02-prepare", location, image_limit=4 * MIB)
                pending = supervisor.start("holder", location, image_limit=0)
                try:
                    ready_deadline = min(time.monotonic() + 2, supervisor.started + 180)
                    ready_path = location / "holder-ready.json"
                    while not ready_path.exists():
                        if (
                            time.monotonic() >= ready_deadline
                            or pending["process"].poll() is not None
                        ):
                            raise TimeoutError("Owned holder failed bounded readiness")
                        time.sleep(0.01)
                    ready = json.loads(read_file(ready_path))
                    assert ready["pid"] == pending["process"].pid and ready["lock"] == "EX"
                    source_identity = (location / "source").stat()
                    assert (ready["device"], ready["inode"]) == (
                        source_identity.st_dev,
                        source_identity.st_ino,
                    )
                    observed = supervisor.invoke(case, location, image_limit=4 * MIB)
                    assert (
                        observed["observations"][0]["operation"]["diagnostic"] == "maintenance_busy"
                    )
                finally:
                    (location / "holder-release").touch()
                    holder = supervisor.finish(pending, wait_limit=2)
                assert holder["released"] is True
                observed.update(prepared=prepared, holder_ready=ready, holder_result=holder)
            else:
                observed = supervisor.invoke(case, location)
            write_json(location / "parent-observation.json", observed)
            observation_raw = read_file(location / "parent-observation.json")
            observations.append(
                {
                    "case_id": case,
                    "record": str(
                        (location / "parent-observation.json").relative_to(args.records_dir)
                    ),
                    "sha256": digest(observation_raw),
                    "size_bytes": len(observation_raw),
                    "charged": observed["charged"],
                    "actual": observed["actual"],
                    "raw_image_bytes": observed["raw_image_bytes"],
                }
            )
    except Exception as error:
        failure = {"type": type(error).__name__, "message": str(error)}
    finally:
        for pending in supervisor.pending:
            if not pending["finished"]:
                try:
                    supervisor.finish(pending, wait_limit=0)
                except Exception as error:
                    if failure is None:
                        failure = {"type": type(error).__name__, "message": str(error)}
        for name, source in zip(("controls", "retention", "faults"), sources, strict=True):
            try:
                after[name] = inventory(source)
                after_references[name] = inventory_reference(
                    args.records_dir, "protected-" + name + "-after", after[name]
                )
            except Exception as error:
                after[name] = {"error": str(error)}
        if after != before and failure is None:
            failure = {"type": "AssertionError", "message": "Protected evidence changed"}
    accepted = (
        failure is None
        and [entry["case_id"] for entry in observations] == list(CASES)
        and before == after
    )
    report = {
        "kind": "installed_dataset_backup_rehearsal_v1",
        "schema_version": 1,
        "accepted": accepted,
        "interpreter_identity": identity,
        "budget": {
            "children_charged": supervisor.calls,
            "grants_charged": supervisor.charged,
            "limits": {
                "children": 24,
                "operations": 32,
                "sqlite_backup": 8,
                "restore": 8,
                "child_wait_seconds": 30,
                "shared_admission_wait_seconds": 180,
            },
            "raw_image_grants_charged_bytes": supervisor.image_grants_charged,
            "transcript_bytes_charged": supervisor.transcript_bytes,
            "children": [
                {
                    "number": record["number"],
                    "pid": record["pid"],
                    "grant_charged": record["grant_charged"],
                    "actual_execution": record["actual_execution"],
                    "actual_operation_counters": record["actual_operation_counters"],
                    "exit_code": record["exit_code"],
                }
                for record in supervisor.attempts
            ],
            "elapsed_seconds": time.monotonic() - supervisor.started,
        },
        "observations": observations,
        "protected_sources_before": before_references,
        "protected_sources_after": after_references,
        "protected_sources_equal": before == after,
        "failure": failure,
        "source_driver_sha256": digest(driver.read_bytes()),
        "scope": {
            "fixture_only": True,
            "product_backup_api": False,
            "research_execution": False,
            "m1": "DISABLED",
            "external_humans": "PENDING",
            "beta": False,
        },
    }
    write_json(args.records_dir / "report.json", report)
    listed = inventory(args.records_dir)
    write_json(
        args.records_dir / "artifact-files.json",
        {name: row["sha256"] for name, row in listed["files"].items()},
        8 * MIB,
    )
    write_json(args.report, report)
    return 0 if accepted else 1


if __name__ == "__main__":
    raise SystemExit(main())
