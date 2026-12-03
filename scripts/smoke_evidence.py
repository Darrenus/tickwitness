#!/usr/bin/env python3
"""Exercise versioned experiments with an installed wheel, never source-path imports."""

import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from smoke_inspection_diagnostics import inspection_diagnostics

_OFFLINE_GUARD = """
import importlib.abc
import socket
import sqlite3
import subprocess
import sys

attempted = []
class NoNative(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith('nautilus_trader'):
            attempted.append('native:' + fullname)
            raise AssertionError('Offline baseline verification cannot import native')

def forbidden(*args, **kwargs):
    attempted.append('database/network/worker')
    raise AssertionError('Offline baseline verification cannot use database, network or worker')

class NoWorker(subprocess.Popen):
    def __new__(cls, *args, **kwargs):
        return forbidden(*args, **kwargs)

class NoSocket(socket.socket):
    def __new__(cls, *args, **kwargs):
        return forbidden(*args, **kwargs)

sys.meta_path.insert(0, NoNative())
sqlite3.connect = forbidden
sqlite3.dbapi2.connect = forbidden
socket.socket = NoSocket
socket.create_connection = forbidden
socket.socketpair = forbidden
subprocess.Popen = NoWorker
try:
    from tickwitness.cli import main
    status = main(sys.argv[1:])
finally:
    assert not attempted, attempted
raise SystemExit(status)
"""

_LEGACY_BUNDLE_ID = "bf48709c9ff299666bf5962bc43091bbe0feb27242ec7cf16372cdcf77c5a08f"
_SAMPLE_LIMIT = 8 * 1024 * 1024
_RECORD_LIMIT = 16 * 1024 * 1024
_REPORT_LIMIT = 1024 * 1024
_CONTROL_RESERVE = 64 * 1024


def _json_bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")


class CompatibilityObservation:
    """Observe existing calls; never confer research or interpreter authority."""

    def __init__(self, report: Path, records: Path, blocked=()):
        for path in (report, records):
            if path.exists() or path.is_symlink():
                raise FileExistsError("Compatibility destinations must be new")
            if not path.parent.is_dir():
                raise ValueError("Compatibility output parents must already exist")
        self.report = report.resolve()
        self.records = records.resolve()
        self._disjoint(self.report, self.records)
        for root in blocked:
            if root is not None:
                self._disjoint(self.report, root.resolve())
                self._disjoint(self.records, root.resolve())
        self.records.mkdir(mode=0o700)
        self.charged_bytes = 0
        self.files = {}
        self.deadline = None
        self.diagnostics_complete = False
        self.calls = 0
        self.invocations = 0
        self.max_calls = None
        self.actual_pin = None
        self.first_call = None
        self.requested_interpreter = None
        self.receipt = None
        self.sample_copy = None
        self.sample = None
        self.source_original = None
        self.after_failure = None
        self.failure = None
        self.report_created = False

    @staticmethod
    def _disjoint(left, right):
        if left.is_relative_to(right) or right.is_relative_to(left):
            raise ValueError("Compatibility evidence must be disjoint from inputs and outputs")

    def _tick(self):
        if self.deadline is not None and time.monotonic() >= self.deadline:
            raise TimeoutError("Existing offline diagnostic deadline exhausted")

    def _write(self, name, raw, *, control=False, replace_owned=False):
        if not isinstance(raw, bytes):
            raise TypeError("Compatibility evidence requires original binary bytes")
        limit = _RECORD_LIMIT if control else _RECORD_LIMIT - _CONTROL_RESERVE
        available = max(0, limit - self.charged_bytes)
        payload = raw[:available]
        self.charged_bytes += len(payload)
        target = self.records / name
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            mode = "wb" if replace_owned and name in self.files else "xb"
            with target.open(mode) as stream:
                if stream.write(payload) != len(payload):
                    raise OSError("Incomplete compatibility evidence write")
        finally:
            if target.is_file():
                actual = target.read_bytes()
                self.files[name] = {
                    "sha256": hashlib.sha256(actual).hexdigest(),
                    "size_bytes": len(actual),
                    "complete": len(actual) == len(raw),
                }
                if actual != payload:
                    self.files[name]["complete"] = False
                    raise OSError("Compatibility evidence readback mismatch")
        if len(payload) != len(raw):
            raise ValueError("Compatibility records limit; only the known prefix was retained")
        return {"path": name, **self.files[name]}

    @staticmethod
    def _read(path, maximum):
        def stable(info):
            return (
                info.st_dev,
                info.st_ino,
                info.st_mode,
                info.st_uid,
                info.st_gid,
                info.st_nlink,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            )

        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or before.st_size > maximum:
            raise ValueError("Compatibility sample is unsafe or exceeds its byte limit")
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if not stat.S_ISREG(opened.st_mode) or stable(opened) != stable(before):
                raise ValueError("Compatibility sample changed before its read")
            raw = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
        # Reads may change atime; compare the existing stable inventory fields.
        if (
            len(raw) > maximum
            or stable(before) != stable(after)
            or stable(after) != stable(path.lstat())
        ):
            raise ValueError("Compatibility sample changed during its read")
        return raw

    def prepare(self, sample, directory, interpreter, deadline):
        self.deadline = deadline
        self.requested_interpreter = interpreter
        self.sample = sample
        self._disjoint(self.records, directory.resolve())
        self._disjoint(self.report, directory.resolve())
        self._disjoint(self.records, sample.resolve())
        self._disjoint(self.report, sample.resolve())
        self._tick()
        manifest = self._read(sample / "manifest.json", 64 * 1024)
        self._write("sample-manifest.bin", manifest)
        self.actual_pin = hashlib.sha256(manifest).hexdigest()
        if self.actual_pin != _LEGACY_BUNDLE_ID:
            raise ValueError("Released baseline bundle pin mismatch")
        total = 0
        entries = 0
        files = 0

        def copy(directory_path):
            nonlocal total, entries, files
            if not stat.S_ISDIR(directory_path.lstat().st_mode):
                raise ValueError("Compatibility sample directories must not be symlinks")
            (self.records / "sample" / directory_path.relative_to(sample)).mkdir(
                parents=True, exist_ok=True
            )
            with os.scandir(directory_path) as children:
                for child in children:
                    self._tick()
                    entries += 1
                    if entries > 128:
                        raise ValueError("Compatibility sample entry limit exceeded")
                    path = Path(child.path)
                    info = path.lstat()
                    if stat.S_ISDIR(info.st_mode):
                        copy(path)
                    else:
                        files += 1
                        if files > 32:
                            raise ValueError("Compatibility sample file limit exceeded")
                        raw = self._read(path, _SAMPLE_LIMIT - total)
                        total += len(raw)
                        self._write("sample/" + path.relative_to(sample).as_posix(), raw)

        copy(sample)
        self.sample_copy = _inventory(self.records / "sample")
        self._write("sample-copy-inventory.json", _json_bytes(self.sample_copy))
        self._tick()

    def before(self, original, max_calls):
        self.max_calls = max_calls
        self.source_original = original
        self._write("source-before.json", _json_bytes(original))
        if {name: row[-1] for name, row in original.items()} != {
            name: row[-1] for name, row in self.sample_copy.items()
        }:
            raise AssertionError("Compatibility sample copy does not match actual source bytes")

    def admit(self, calls, argv, cwd):
        self.calls = calls
        if calls == 1:
            self.first_call = {
                "argv": argv,
                "entry": ["-c", _OFFLINE_GUARD],
                "cwd": str(cwd),
                "requested_interpreter": argv[0],
                "child_pid": "UNKNOWN",
                "child_version": "UNKNOWN",
                "installed_package_identity": "UNKNOWN",
                "process_observation": "NOT_RETURNED",
                "subprocess_api_invoked": False,
                "exit_code": None,
                "stdout": None,
                "stderr": None,
            }

    def invoked(self, calls):
        self.invocations += 1
        if calls == 1:
            self.first_call["subprocess_api_invoked"] = True

    def capture(self, result=None, error=None, timeout=None):
        call = self.first_call
        if call is None:
            return
        call["timeout_seconds"] = timeout
        if result is not None:
            call["exit_code"] = result.returncode
            call["process_observation"] = "RETURNED"
            streams = (result.stdout, result.stderr)
        else:
            call["process_observation"] = "UNKNOWN"
            call["exception"] = {
                "type": type(error).__name__,
                "message": str(error)[:4096],
                "message_truncated": len(str(error)) > 4096,
            }
            streams = (getattr(error, "stdout", None), getattr(error, "stderr", None))
        for label, raw in zip(("stdout", "stderr"), streams, strict=True):
            if raw is not None:
                name = "first." + label + ".bin"
                try:
                    call[label] = self._write(name, raw)
                finally:
                    if name in self.files:
                        call[label] = {"path": name, **self.files[name]}
                        call[label]["process_stream_complete"] = result is not None
        self._write("first-call.json", _json_bytes(call))

    def observed_receipt(self, receipt):
        self.receipt = receipt
        self._write("receipt.json", _json_bytes(receipt))
        if not isinstance(receipt, dict) or receipt.get("bundle_id") != _LEGACY_BUNDLE_ID:
            raise AssertionError("Guarded receipt does not match the released baseline pin")

    def completed(self, calls, original, sample):
        self.calls = calls
        after = _inventory(sample)
        self._write("source-after.json", _json_bytes(after))
        if after != original:
            raise AssertionError("Compatibility source changed")
        copied = _inventory(self.records / "sample")
        if copied != self.sample_copy:
            raise AssertionError("Compatibility sample copy changed")
        self._write("sample-copy-after.json", _json_bytes(copied))
        self._tick()
        self.diagnostics_complete = True

    def finish(self, error=None):
        if error is not None:
            self.failure = {
                "type": type(error).__name__,
                "message": str(error)[:4096],
                "message_truncated": len(str(error)) > 4096,
            }
            self._write("failure.json", _json_bytes(self.failure), control=True)
            if self.source_original is not None and "source-after.json" not in self.files:
                try:
                    self._tick()
                    after = self._failure_inventory()
                    self._write("source-after.json", _json_bytes(after), control=True)
                    self.after_failure = {
                        "complete": True,
                        "unchanged": after == self.source_original,
                    }
                except Exception as after_error:
                    self.after_failure = {"complete": False, "reason": str(after_error)[:4096]}
        success = error is None and self.diagnostics_complete
        if success:
            self._tick()
        summary = {
            "diagnostics_complete": self.diagnostics_complete,
            "calls": self.calls,
            "max_calls": self.max_calls,
            "subprocess_api_invocations": self.invocations,
            "failure": self.failure,
        }
        self._write("completion.json", _json_bytes(summary), control=True, replace_owned=True)
        actual = _inventory(self.records)
        manifest = {
            name: row[-1]
            for name, row in actual.items()
            if row[-1] is not None and name != "artifact-files.json"
        }
        self._write("artifact-files.json", _json_bytes(manifest), control=True, replace_owned=True)
        report = {
            "kind": "installed_legacy_compatibility_observation_v1",
            "schema_version": 1,
            "status": "PASS" if success else "FAILURE",
            "accepted": success,
            "expected_bundle_id": _LEGACY_BUNDLE_ID,
            "actual_bundle_id": self.actual_pin,
            "requested_interpreter": self.requested_interpreter,
            "first_call": self.first_call,
            "failure_source_observation": self.after_failure,
            "receipt": {"path": "receipt.json", **self.files["receipt.json"]}
            if "receipt.json" in self.files
            else None,
            "receipt_representation": "Parsed JSON view; original bytes are first.stdout.bin",
            "available_records": self.files,
            "diagnostics": summary,
            "budget": {
                "max_calls": self.max_calls,
                "calls": self.calls,
                "shared_seconds": 90,
                "per_call_seconds": 15,
                "sample_max_bytes": _SAMPLE_LIMIT,
                "records_max_bytes": _RECORD_LIMIT,
                "record_bytes_charged": self.charged_bytes,
                "report_max_bytes": _REPORT_LIMIT,
            },
            "records_manifest": {
                "path": "artifact-files.json",
                **self.files["artifact-files.json"],
            },
            "source_driver_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "scope": {
                "portable_baseline_v1_only": True,
                "extra_cli_calls": 0,
                "database_migration": False,
                "native_replayed": False,
                "historical_producer_is_installed_identity": False,
                "external_human_gate": "PENDING",
                "product_m1": "DISABLED",
            },
        }
        raw = _json_bytes(report)
        if len(raw) > _REPORT_LIMIT:
            raise ValueError("Compatibility report limit exceeded")
        if success:
            self._tick()
        with self.report.open("wb" if self.report_created else "xb") as stream:
            self.report_created = True
            if stream.write(raw) != len(raw):
                raise OSError("Incomplete compatibility report write")

    def _failure_inventory(self):
        """Best-effort failure evidence remains bounded, even if input changed."""
        result = {}
        entries = 0
        total = 0

        def walk(path):
            nonlocal entries, total
            self._tick()
            entries += 1
            if entries > 128:
                raise ValueError("Failure inventory entry limit exceeded")
            info = path.lstat()
            content = None
            if stat.S_ISREG(info.st_mode):
                raw = self._read(path, _SAMPLE_LIMIT - total)
                total += len(raw)
                content = hashlib.sha256(raw).hexdigest()
            elif not stat.S_ISDIR(info.st_mode):
                raise ValueError("Failure inventory encountered an unsafe entry")
            result[str(path.relative_to(self.sample))] = (
                info.st_dev,
                info.st_ino,
                info.st_mode,
                info.st_uid,
                info.st_gid,
                info.st_nlink,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
                content,
            )
            if stat.S_ISDIR(info.st_mode):
                with os.scandir(path) as children:
                    for child in children:
                        walk(Path(child.path))

        walk(self.sample)
        return result


def _inventory(root: Path) -> dict[str, tuple[object, ...]]:
    """Compare fixture names, bytes and stable metadata, deliberately excluding atime."""
    result: dict[str, tuple[object, ...]] = {}
    for path in (root, *sorted(root.rglob("*"))):
        info = path.lstat()
        content: str | None
        if stat.S_ISREG(info.st_mode):
            content = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            assert stat.S_ISDIR(info.st_mode), "Offline fixtures require regular files/directories"
            content = None
        result[str(path.relative_to(root))] = (
            info.st_dev,
            info.st_ino,
            info.st_mode,
            info.st_uid,
            info.st_gid,
            info.st_nlink,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
            content,
        )
    return result


def _offline_diagnostics(
    interpreter: str, sample: Path, directory: Path, *, compatibility=None
) -> None:
    """Use only disposable copies of the existing sample, never new research authority."""
    deadline = time.monotonic() + 90
    if compatibility is not None:
        compatibility.prepare(sample, directory, interpreter, deadline)
    original = _inventory(sample)
    manifest_bytes = (sample / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    roles = manifest["roles"]
    assert len(roles) == 8
    object_roles: dict[str, list[str]] = {}
    for role, reference in roles.items():
        digest = reference["sha256"]
        assert len(digest) == 64 and all(character in "0123456789abcdef" for character in digest)
        assert reference["ref"] == f"objects/sha256/{digest}"
        object_roles.setdefault(digest, []).append(role)
    assert 2 <= len(object_roles) <= 8
    if compatibility is not None:
        compatibility.before(original, len(object_roles) + 9)
    directory.mkdir()
    calls = 0

    def verify(bundle: Path, *, expected: int = 0):
        nonlocal calls
        calls += 1
        assert calls <= len(object_roles) + 9
        argv = [interpreter, "-I", "-c", _OFFLINE_GUARD, "verify-evidence", str(bundle)]
        if compatibility is not None:
            compatibility.admit(calls, argv, directory)
        before = _inventory(directory)
        assert _inventory(sample) == original
        remaining = deadline - time.monotonic()
        assert remaining > 0, "Installed offline diagnostic deadline exhausted"
        timeout = min(15, remaining)
        try:
            if compatibility is not None:
                compatibility.invoked(calls)
            result = subprocess.run(
                argv,
                cwd=directory,
                text=compatibility is None,
                capture_output=True,
                check=False,
                timeout=timeout,
            )
        except BaseException as error:
            if compatibility is not None and calls == 1:
                compatibility.capture(error=error, timeout=timeout)
            raise
        if compatibility is not None and calls == 1:
            compatibility.capture(result=result, timeout=timeout)
        stdout = result.stdout if isinstance(result.stdout, str) else result.stdout.decode("utf-8")
        stderr = result.stderr if isinstance(result.stderr, str) else result.stderr.decode("utf-8")
        assert _inventory(directory) == before, "Offline CLI changed disposable fixture evidence"
        assert _inventory(sample) == original, "Offline CLI changed the original sample"
        if result.returncode != expected or (expected and stdout):
            raise RuntimeError(
                f"Guarded installed baseline CLI exited {result.returncode}: {stdout}\n{stderr}"
            )
        receipt = json.loads(stdout if expected == 0 else stderr)
        if compatibility is not None and calls == 1:
            compatibility.observed_receipt(receipt)
        return receipt

    def missing(bundle: Path, digest: str, aliases: list[str]) -> None:
        error = verify(bundle, expected=3)["error"]
        assert set(error) == {"code", "message", "reason", "role", "roles", "sha256"}
        assert error["code"] == "research_store_integrity_or_io_failure"
        assert error["reason"] == "bundle_object_missing"
        assert error["roles"] == sorted(aliases) and error["role"] == sorted(aliases)[0]
        assert error["sha256"] == digest

    expected = verify(sample)
    assert expected["bundle_id"] == hashlib.sha256(manifest_bytes).hexdigest()
    assert expected["accounting_verified"] is True and expected["native_replayed"] is False
    relocated = directory / "relocated"
    shutil.copytree(sample, relocated)
    assert verify(relocated) == expected
    for number, (digest, aliases) in enumerate(sorted(object_roles.items())):
        copied = directory / f"missing-object-{number:02}"
        shutil.copytree(sample, copied)
        (copied / "objects" / "sha256" / digest).unlink()
        missing(copied, digest, aliases)

    multiple = directory / "multiple-missing"
    shutil.copytree(sample, multiple)
    first, second = sorted(object_roles)[:2]
    for digest in (second, first):
        (multiple / "objects" / "sha256" / digest).unlink()
    missing(multiple, first, object_roles[first])

    aliased = directory / "missing-aliases"
    shutil.copytree(sample, aliased)
    alias_manifest = json.loads((aliased / "manifest.json").read_bytes())
    alias_roles = alias_manifest["roles"]
    old_digest = alias_roles["normalized"]["sha256"]
    digest = alias_roles["raw"]["sha256"]
    assert old_digest != digest
    alias_roles["normalized"] = dict(alias_roles["raw"])
    (aliased / "manifest.json").write_bytes(
        json.dumps(
            alias_manifest,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    if not any(reference["sha256"] == old_digest for reference in alias_roles.values()):
        (aliased / "objects" / "sha256" / old_digest).unlink()
    (aliased / "objects" / "sha256" / digest).unlink()
    aliases = [role for role, reference in alias_roles.items() if reference["sha256"] == digest]
    # Only structural absence is tested; this rewritten manifest is never a valid research receipt.
    missing(aliased, digest, aliases)

    absent = directory / "never-created-root"
    error = verify(absent, expected=4)["error"]
    assert error["code"] == "research_evidence_not_found" and set(error) == {"code", "message"}
    assert not absent.exists()
    for name, relative in (
        ("manifest", "manifest.json"),
        ("invalid-manifest", "manifest.json"),
        ("objects", "objects"),
        ("sha256-container", "objects/sha256"),
    ):
        copied = directory / f"generic-{name}"
        shutil.copytree(sample, copied)
        target = copied / relative
        if name == "invalid-manifest":
            target.write_bytes(b"{}")
        elif target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        error = verify(copied, expected=3)["error"]
        assert error["code"] == "research_store_integrity_or_io_failure"
        assert set(error) == {"code", "message"}, "Structural failure invented object context"
    assert calls == len(object_roles) + 9
    assert _inventory(sample) == original
    if compatibility is not None:
        compatibility.completed(calls, original, sample)
    assert time.monotonic() <= deadline, "Installed offline diagnostic deadline exhausted"
    print(
        "Installed baseline diagnostics: guarded relocated verification, declared missing "
        "objects/aliases and unchanged generic refusals passed without new research."
    )


def _main(arguments, compatibility=None) -> None:
    interpreter = str(arguments.python.absolute())
    examples = Path(__file__).resolve().parents[1] / "examples"
    with TemporaryDirectory(prefix="tickwitness-evidence-wheel-") as temporary:
        directory = Path(temporary)
        store, registry, runs = (directory / name for name in ("data", "registry", "runs"))

        def run(*command: str, expected: int = 0):
            result = subprocess.run(
                [interpreter, "-I", "-m", "tickwitness", *command],
                cwd=directory,
                text=True,
                capture_output=True,
                check=False,
            )
            if result.returncode != expected or (expected and result.stdout):
                raise RuntimeError(
                    f"Installed evidence CLI failed: {result.stdout}\n{result.stderr}"
                )
            return json.loads(result.stdout if expected == 0 else result.stderr)

        ids = []
        for name in ("replay-partials.jsonl", "replay-confirmation.jsonl"):
            receipt = run(
                "import-events", name, "--input-root", str(examples), "--store", str(store)
            )
            ids.append(receipt["dataset_id"])
        frozen = run(
            "freeze-experiment",
            "experiment-request.json",
            "--input-root",
            str(examples),
            "--development-dataset",
            ids[0],
            "--confirmation-dataset",
            ids[1],
            "--store",
            str(store),
            "--registry",
            str(registry),
        )
        repeated = run(
            "freeze-experiment",
            "experiment-request.json",
            "--input-root",
            str(examples),
            "--development-dataset",
            ids[0],
            "--confirmation-dataset",
            ids[1],
            "--store",
            str(store),
            "--registry",
            str(registry),
        )
        assert repeated["protocol_id"] == frozen["protocol_id"] and repeated["created"] is False
        protocol_id = frozen["protocol_id"]
        scenario_command = (
            "validate-scenario",
            protocol_id,
            "assumption-request.json",
            "scenario-request.json",
            "--input-root",
            str(examples),
            "--store",
            str(store),
            "--registry",
            str(registry),
        )
        scenario = run(*scenario_command)
        assert run(*scenario_command) == scenario
        assert scenario["validation"]["source_bindings_verified"] is True
        assert scenario["validation"]["input_constraints_verified"] is True
        assert scenario["validation"]["execution_approved"] is False
        assert scenario["validation"]["calibration_status"] == "uncalibrated"
        assert scenario["validation"]["bindings"]["protocol_id"] == protocol_id
        assert scenario["validation"]["additional_delay"] == {"unit": "ns", "value": 20_000_000}
        assert not runs.exists()
        missing = directory / "never-created"
        scenario_denied = run(
            "validate-scenario",
            protocol_id,
            "absent-assumptions.json",
            "absent-scenario.json",
            "--input-root",
            str(missing / "inputs"),
            "--split",
            "confirmation",
            "--store",
            str(missing / "data"),
            "--registry",
            str(missing / "registry"),
            expected=5,
        )
        assert scenario_denied["error"]["code"] == "confirmation_access_denied"
        assert not missing.exists()
        denied = run(
            "replay-protocol",
            protocol_id,
            "--split",
            "confirmation",
            "--store",
            str(missing / "data"),
            "--registry",
            str(missing / "registry"),
            "--runs",
            str(missing / "runs"),
            expected=5,
        )
        assert denied["error"]["code"] == "confirmation_access_denied" and not missing.exists()
        command = (
            "replay-protocol",
            protocol_id,
            "--store",
            str(store),
            "--registry",
            str(registry),
            "--runs",
            str(runs),
        )
        result = run(*command, expected=0 if arguments.native else 6)
        inspection_diagnostics(
            interpreter,
            store,
            registry,
            runs,
            protocol_id,
            result["attempt_id"] if arguments.native else result["error"]["attempt_id"],
            directory / "inspection-copies",
        )
        if arguments.native:
            observation = result["evaluation"]["claim_observation"]
            assert observation["eligible"] is True and observation["value"] == "-2"
            assert observation["satisfied"] is False
            destination = directory / "exported"
            exported = run(
                "export-evidence",
                result["run_id"],
                str(destination),
                "--store",
                str(store),
                "--registry",
                str(registry),
                "--runs",
                str(runs),
            )
            assert exported["native_replayed"] is False and exported["accounting_verified"] is True
            relocated = directory / "relocated"
            destination.rename(relocated)
            for path in (store, registry, runs):
                shutil.rmtree(path)
            verified = run("verify-evidence", str(relocated))
            assert verified == exported
            if arguments.save_sample is not None:
                if arguments.save_sample.exists():
                    raise RuntimeError("Sample destination already exists")
                shutil.copytree(relocated, arguments.save_sample)
            manifest = json.loads((relocated / "manifest.json").read_bytes())
            victim = relocated / manifest["roles"]["replay_result"]["ref"]
            victim.write_bytes(b"tampered")
            assert (
                run("verify-evidence", str(relocated), expected=3)["error"]["code"]
                == "research_store_integrity_or_io_failure"
            )
        else:
            failure = result["error"]
            assert failure["budget_consumed"] is True
            attempt = run("inspect-attempt", failure["attempt_id"], "--runs", str(runs))
            assert (
                attempt["state"] == "finalized"
                and attempt["outcome"]["kind"] == "replay_attempt_failure_v1"
            )
            sample = examples / "evidence-demo"
            verified = run("verify-evidence", str(sample))
            assert verified["accounting_verified"] is True and verified["native_replayed"] is False
        _offline_diagnostics(
            interpreter,
            examples / "evidence-demo",
            directory / "offline-copies",
            compatibility=compatibility,
        )
    print(
        "Installed evidence workflow: versioned freeze, read-only stress-contract checks, "
        "budgeted replay, portable offline verification passed."
    )


def main(argv=None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--native", action="store_true")
    parser.add_argument("--save-sample", type=Path)
    parser.add_argument("--compatibility-report", type=Path)
    parser.add_argument("--compatibility-records", type=Path)
    arguments = parser.parse_args(argv)
    if (arguments.compatibility_report is None) != (arguments.compatibility_records is None):
        parser.error("--compatibility-report and --compatibility-records must be supplied together")
    compatibility = None
    if arguments.compatibility_report is not None:
        compatibility = CompatibilityObservation(
            arguments.compatibility_report,
            arguments.compatibility_records,
            (Path(__file__).resolve().parents[1] / "examples", arguments.save_sample),
        )
    try:
        _main(arguments, compatibility)
        if compatibility is not None:
            compatibility.finish()
    except BaseException as error:
        if compatibility is not None:
            try:
                compatibility.finish(error)
            except BaseException as persistence_error:
                error.add_note(
                    "Compatibility failure evidence could not be completed: "
                    + str(persistence_error)
                )
        raise


if __name__ == "__main__":
    main()
