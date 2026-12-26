"""Synthetic transport, resource and lifecycle tests; never use old DTO members."""

import base64
import copy
import errno
import gzip
import hashlib
import importlib.util
import io
import json
import os
import sys
import tarfile
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


c = load("sealed_dto_audit_custody")
q = load("qualify_sealed_dto_audit")


def pin(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def archive(members):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as target:
        for name, body, kind in members:
            entry = tarfile.TarInfo(name)
            entry.type = kind
            entry.size = len(body)
            if kind == tarfile.SYMTYPE:
                entry.linkname = "../not-followed"
            target.addfile(entry, io.BytesIO(body))
    return stream.getvalue()


def source_fixture():
    return {
        name: (ROOT / "research/spikes/source_dto_audit" / ("synthetic-" + name)).read_bytes()
        for name in q.SYNTHETIC_INPUTS
    }


@pytest.fixture
def transport(tmp_path):
    inputs = {
        "source-events.jsonl": b"synthetic-event\n",
        "dispositions.jsonl": b"synthetic-row\n",
        "input-manifest.json": b"{}",
    }
    members = [(name, body, tarfile.REGTYPE) for name, body in inputs.items()]
    target = tmp_path / "inputs"
    target.mkdir(mode=0o700)
    return inputs, members, target


def test_strict_ustar_materializes_only_exact_readonly_members(tmp_path, transport):
    inputs, members, target = transport
    path = tmp_path / "input.tar"
    path.write_bytes(archive(members))
    account = c.Scratch()
    c.extract_exact(
        path,
        target,
        {name: pin(raw) for name, raw in inputs.items()},
        account,
        time.monotonic() + 5,
    )
    assert {item.name for item in target.iterdir()} == set(inputs)
    for name, body in inputs.items():
        assert (target / name).read_bytes() == body
        assert not ((target / name).stat().st_mode & 0o222)
    assert account.stock()["files"] == 3


@pytest.mark.parametrize(
    "mode", ["link", "fifo", "path", "duplicate", "missing", "extra", "hash", "truncated"]
)
def test_archive_attacks_are_refused_without_following_links(tmp_path, transport, mode):
    inputs, original, target = transport
    members = list(original)
    if mode == "link":
        members[0] = (members[0][0], b"", tarfile.SYMTYPE)
    elif mode == "fifo":
        members[0] = (members[0][0], b"", tarfile.FIFOTYPE)
    elif mode == "path":
        members[0] = ("../source-events.jsonl", members[0][1], tarfile.REGTYPE)
    elif mode == "duplicate":
        members.append(members[0])
    elif mode == "missing":
        members.pop()
    elif mode == "extra":
        members.append(("unrequested", b"secret", tarfile.REGTYPE))
    elif mode == "hash":
        members[0] = (members[0][0], b"changed-event\n!!", tarfile.REGTYPE)
    raw = archive(members)
    if mode == "truncated":
        raw = raw[:700]
    path = tmp_path / "input.tar"
    path.write_bytes(raw)
    with pytest.raises(c.AuditHarnessError):
        c.extract_exact(
            path,
            target,
            {name: pin(body) for name, body in inputs.items()},
            c.Scratch(),
            time.monotonic() + 5,
        )
    assert not (tmp_path.parent / "source-events.jsonl").exists()


@pytest.mark.parametrize("mode", ["truncated", "trailing", "wrong_hash"])
def test_gzip_requires_complete_single_member_and_expected_tar(tmp_path, mode):
    body = b"original-synthetic-tar" * 30
    raw = gzip.compress(body, mtime=0)
    expected = pin(body)
    if mode == "truncated":
        raw = raw[:-2]
    elif mode == "trailing":
        raw += gzip.compress(b"unrequested", mtime=0)
    else:
        expected["sha256"] = "0" * 64
    source, target = tmp_path / "input.gz", tmp_path / "input.tar"
    source.write_bytes(raw)
    with pytest.raises(c.AuditHarnessError):
        c.inflate(source, target, expected, c.Scratch(), time.monotonic() + 5)


def test_scratch_counts_staging_partial_files_and_category_limits(tmp_path):
    account = c.Scratch()
    account.reserve(tmp_path / "cipher", 32 * c.MIB, "staging")
    account.reserve(tmp_path / "gzip", 24 * c.MIB, "staging")
    account.reserve(tmp_path / "tar", 24 * c.MIB, "staging")
    assert account.peak == 80 * c.MIB
    with pytest.raises(c.AuditHarnessError, match="SCRATCH_LIMIT"):
        account.reserve(tmp_path / "DTO", 24 * c.MIB, "staging")
    assert str(tmp_path / "DTO") not in account.files
    with pytest.raises(c.AuditHarnessError, match="CATEGORY_LIMIT"):
        account.reserve(tmp_path / "key", c.MIB + 1, "metadata")


def test_exclusive_write_short_write_keeps_partial_reservation(tmp_path):
    class Short:
        def write(self, raw):
            return len(raw) - 1

    path = tmp_path / "partial"
    account = c.Scratch()
    with pytest.raises(c.AuditHarnessError, match="SHORT_WRITE"):
        c.write_chunk(Short(), path, b"12345", 0, 100, account, time.monotonic() + 5, "output")
    assert account.files[str(path)] == (5, "output")
    path.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        c.new_file(path, account, "output")


def test_symlinks_fifo_and_hardlinks_never_enter_the_reader(tmp_path):
    target = tmp_path / "regular"
    target.write_bytes(b"synthetic")
    link = tmp_path / "link"
    link.symlink_to(target)
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo)
    for path in (link, fifo):
        with pytest.raises(c.AuditHarnessError, match="NOT_REGULAR"):
            c.open_read(path)
    hard = tmp_path / "hard"
    os.link(target, hard)
    with pytest.raises(c.AuditHarnessError, match="NOT_REGULAR"):
        c.open_read(target)


def test_owned_port_one_pass_snapshot_and_bounded_one_byte_growth_probe(tmp_path):
    path = tmp_path / "source"
    body = b"a" * (c.CHUNK + 2)
    path.write_bytes(body)
    path.chmod(0o400)
    port = q.OwnedReadPort(path, len(body), lambda *items: items)
    try:
        assert port.initial_snapshot() == port.final_snapshot()
        path.chmod(0o600)
        with path.open("ab") as target:
            target.write(b"b" * c.CHUNK)
        path.chmod(0o400)
        chunks = list(port.chunks())
        assert [len(chunk) for chunk in chunks] == [c.CHUNK, 3]
        assert sum(map(len, chunks)) == len(body) + 1
        with pytest.raises(c.AuditHarnessError, match="SECOND_SEMANTIC_PASS"):
            list(port.chunks())
    finally:
        port.stream.close()


def test_owned_port_rejects_size_before_delivering_any_bytes(tmp_path):
    path = tmp_path / "source"
    path.write_bytes(b"ab")
    with pytest.raises(c.AuditHarnessError, match="INPUT_SIZE"):
        q.OwnedReadPort(path, 1, lambda *items: items)


def test_child_allowlist_and_role_wallet_precede_process_creation(monkeypatch):
    monkeypatch.setattr(c.subprocess, "Popen", lambda *_a, **_kw: pytest.fail("no spawn"))
    child = c.Children()
    with pytest.raises(c.AuditHarnessError, match="CHILD_ROLE"):
        child.run("shell", [], time.monotonic() + 1)
    child.used = ["git"]
    with pytest.raises(c.AuditHarnessError, match="CHILD_BUDGET"):
        child.run("git", [], time.monotonic() + 1)


def test_durable_journal_is_eight_safe_intent_return_records(tmp_path):
    child = c.Children()
    account = c.Scratch()
    path = tmp_path / "children.jsonl"
    child.attach_journal(path, account, time.monotonic() + 5)
    for ordinal, role in enumerate(("git", "decrypt", "worker", "encrypt"), 1):
        child.record({"kind": "intent", "role": role, "ordinal": ordinal})
        child.record({"kind": "return", "role": role, "ordinal": ordinal, "exit": 0})
    lines = [json.loads(line) for line in path.read_bytes().splitlines()]
    assert lines == child.journal and len(lines) == 8
    assert path.stat().st_size <= 65536
    assert account.files[str(path)][1] == "output"
    with pytest.raises(c.AuditHarnessError, match="JOURNAL_LIMIT"):
        child.record({"kind": "intent", "role": "retry"})


@pytest.mark.parametrize("channel", ["stdout", "stderr"])
def test_diagnostic_budget_is_shared_across_real_child_pipe_reads(tmp_path, monkeypatch, channel):
    class PipeProcess:
        def __init__(self, body):
            self.returncode = 0
            self.threads = []
            self.stdout = self.pipe(body if channel == "stdout" else b"")
            self.stderr = self.pipe(body if channel == "stderr" else b"")

        def pipe(self, body):
            reader, writer = os.pipe()

            def feed():
                try:
                    for start in range(0, len(body), 4096):
                        os.write(writer, body[start : start + 4096])
                except BrokenPipeError:
                    pass
                finally:
                    os.close(writer)

            thread = threading.Thread(target=feed, daemon=True)
            self.threads.append(thread)
            thread.start()
            return os.fdopen(reader, "rb", buffering=0)

        def wait(self, timeout=None):
            return self.returncode

        def poll(self):
            return self.returncode

    # Each producer remains below its own 64KiB cap. Only their shared
    # operation budget refuses; the last pipe read is clipped to one probe byte.
    bodies = (
        [b"b" * 40 + b"\n", b"w" * 65536]
        if channel == "stdout"
        else [b"e" * 20000] * 3 + [b"e" * 6000]
    )
    roles = ["git", "worker"] if channel == "stdout" else ["git", "decrypt", "worker", "encrypt"]
    processes = []

    def spawn(*_args, **_kwargs):
        process = PipeProcess(bodies[len(processes)])
        processes.append(process)
        return process

    monkeypatch.setattr(c.subprocess, "Popen", spawn)
    monkeypatch.setattr(c, "kill_group", lambda _process, _deadline: True)
    account = c.Scratch()
    child = c.Children()
    child.attach_journal(tmp_path / "children.jsonl", account, time.monotonic() + 10)
    try:
        for role in roles[:-1]:
            child.run(role, ["synthetic-only"], time.monotonic() + 3)
        with pytest.raises(c.AuditHarnessError, match="OPERATION_STDIO_LIMIT"):
            child.run(roles[-1], ["synthetic-only"], time.monotonic() + 3)
        assert account.diagnostic_bytes[channel] == 65537
        assert all(row[channel] <= 65536 for row in child.receipts)
        assert len(child.used) == len(roles) <= 4
        assert child.journal[-1]["error"] == "OPERATION_STDIO_LIMIT"
        if channel == "stderr":
            observed = child.receipts[-1]["stderr"]
            assert (
                child.receipts[-1]["stderr_sha256"] == hashlib.sha256(b"e" * observed).hexdigest()
            )
    finally:
        for process in processes:
            for stream in (process.stdout, process.stderr):
                if not stream.closed:
                    stream.close()
            for thread in process.threads:
                thread.join(timeout=1)
                assert not thread.is_alive()


def test_directed_crypto_payload_is_separate_from_diagnostic_channel(tmp_path):
    account = c.Scratch()
    account.consume_stdio(65536, "stderr")
    # Directed transport data reserves its independent staging/return category;
    # it neither consumes another diagnostic byte nor bypasses managed scratch.
    account.reserve(tmp_path / "authenticated.gz", 24 * c.MIB, "staging")
    account.reserve(tmp_path / "return.cms", 8 * c.MIB, "return")
    assert account.diagnostic_bytes == {"stdout": 0, "stderr": 65536}
    assert account.stdio_output_bytes == 65536


def test_short_write_and_enospc_reconcile_actual_partial_size(tmp_path):
    path = tmp_path / "partial"
    account = c.Scratch()

    class NoSpace:
        def write(self, raw):
            path.write_bytes(raw[:3])
            raise OSError(errno.ENOSPC, "private-payload-marker")

    with pytest.raises(c.AuditHarnessError, match="WRITE_NO_SPACE"):
        c.write_chunk(NoSpace(), path, b"123456", 0, 100, account, time.monotonic() + 5, "output")
    assert account.write_failures[-1] == {
        "category": "output",
        "requested_bytes": 6,
        "returned_bytes": None,
        "observed_size_bytes": 3,
        "error": "WRITE_NO_SPACE",
    }
    assert account.observed_peak == 3 and account.peak == 6
    assert "private-payload-marker" not in json.dumps(account.write_failures)


def test_return_inventory_retains_exact_safe_report_bytes(tmp_path):
    path = tmp_path / "audit.json"
    raw = b'{"a":"synthetic-safe-report","n":12345678901234567890123456789}'
    path.write_bytes(raw)
    account = c.Scratch()
    account.reserve(path, len(raw), "output")
    target = tmp_path / "inventory.json"
    c.pack_reports([path], target, account, time.monotonic() + 5)
    entry = json.loads(target.read_bytes())["files"][0]
    assert set(entry) == {"name", "bytes", "sha256", "data_base64"}
    assert base64.b64decode(entry["data_base64"], validate=True) == raw
    assert entry["sha256"] == hashlib.sha256(raw).hexdigest()


def test_original_job_window_is_not_restarted_after_setup(monkeypatch):
    monkeypatch.setattr(q.time, "time", lambda: 1800000060.0)
    monkeypatch.setattr(q.time, "monotonic", lambda: 50.0)
    deadline, job_end, evidence = q.job_window({"TW_AUDIT_JOB_STARTED_EPOCH": "1800000000"}, 50.0)
    assert deadline == 290.0 and job_end == 350.0
    assert evidence["job_remaining_milliseconds_at_entry"] == 300000
    monkeypatch.setattr(q.time, "time", lambda: 1800000120.0)
    deadline, job_end, _evidence = q.job_window({"TW_AUDIT_JOB_STARTED_EPOCH": "1800000000"}, 50.0)
    assert deadline == 260.0 and job_end == 290.0
    for value in ("missing", "1800000200", "1799999000"):
        with pytest.raises(c.AuditHarnessError, match="JOB_START_CLOCK"):
            q.job_window({"TW_AUDIT_JOB_STARTED_EPOCH": value}, 50.0)


def test_admission_parsing_consumes_original_main_clock(monkeypatch, tmp_path):
    clock = [10.0]
    monkeypatch.setattr(q.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(q, "job_window", lambda _env, started: (started + 240, started + 360, {}))
    monkeypatch.setenv("TW_AUDIT_ADMISSION_JSON", "synthetic-metadata-only")
    monkeypatch.setenv("TW_AUDIT_ADMISSION_SHA256", "a" * 64)

    def parse(_raw, _digest):
        clock[0] += 37
        return {"mode": "controls"}

    def inspect(_output, _input, _admission, _sha, _env, *, started, window):
        assert started == 10.0
        assert window[0] == 250.0
        assert window[0] - q.time.monotonic() == 203.0
        return 0

    monkeypatch.setattr(q, "parse_admission", parse)
    monkeypatch.setattr(q, "supervise", inspect)
    assert (
        q.main(["--output", str(tmp_path / "output"), "--input", str(tmp_path / "input.cms")]) == 0
    )


def test_late_parse_cannot_reopen_worker_clock(tmp_path, monkeypatch):
    monkeypatch.setattr(q.time, "monotonic", lambda: 251.0)
    monkeypatch.setattr(q, "Children", lambda: pytest.fail("expired admission spawned child"))
    with pytest.raises(c.AuditHarnessError, match="DEADLINE"):
        q.supervise(
            tmp_path / "output",
            tmp_path / "input.cms",
            {},
            "a" * 64,
            {},
            started=10.0,
            window=(250.0, 370.0, {}),
        )


def test_at_credential_cutoff_admission_and_worker_cannot_start(tmp_path, monkeypatch, capsys):
    class AtCutoff(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 27, 19, 0, tzinfo=UTC)

    monkeypatch.setattr(q, "datetime", AtCutoff)
    monkeypatch.setattr(q.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(q, "reference_environment", lambda: True)
    monkeypatch.setattr(q, "environment", lambda *_: 2)
    monkeypatch.setattr(
        c.Children, "run", lambda *_args, **_kwargs: pytest.fail("cutoff spawned child")
    )
    result = q.supervise(
        tmp_path / "output",
        tmp_path / "input.cms",
        {"mode": "actual"},
        "a" * 64,
        {},
        started=100.0,
        window=(340.0, 460.0, {}),
    )
    assert result == 2 and not (tmp_path / "output").exists()
    assert json.loads(capsys.readouterr().out)["error"] == "DEADLINE"
    monkeypatch.setattr(q, "worker_limits", lambda: {})
    monkeypatch.setattr(
        q, "install_worker_guard", lambda *_: pytest.fail("expired worker imported")
    )
    with pytest.raises(c.AuditHarnessError, match="DEADLINE"):
        q.worker(tmp_path, 100.0, "a" * 64, "controls")


def test_public_resource_canaries_are_bounded_and_clean(tmp_path):
    result = q.run_public_synthetic_canaries(tmp_path)
    if sys.platform != "linux":
        assert result == {"status": "UNSUPPORTED_PLATFORM", "children": 0, "cases": []}
        return
    assert result["status"] == "PASS", result
    assert 0 < result["children"] <= 16
    assert all(item["passed"] for item in result["cases"])
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("failure", [None, "decrypt", "worker", "encrypt", "credential"])
def test_synthetic_supervisor_returns_after_cleanup_without_reinterpreting(
    tmp_path, monkeypatch, capsys, failure
):
    # Children are mocked here. Real cryptographic/resource qualification is a
    # separate private same-harness control, never inferred from this test.
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            if failure == "credential":
                return cls(2026, 12, 27, 18, 59, 59, tzinfo=UTC)
            return cls(2026, 12, 26, 20, 0, tzinfo=UTC)

    clock = [100.0]
    if failure == "credential":
        monkeypatch.setattr(q.time, "monotonic", lambda: clock[0])

    value = {
        "schema": "tickwitness.sealed-dto-audit-admission/v1",
        "mode": "controls",
        "contract_sha256": q.CONTRACT_SHA256,
        "public_source": "a" * 40,
        "harness_source": "b" * 40,
        "source_manifest_sha256": "c" * 64,
        "old_delivery_manifest_sha256": q.OLD_MANIFEST_SHA256,
        "input_profile": q.SYNTHETIC_PROFILE,
        "inputs": copy.deepcopy(q.SYNTHETIC_INPUTS),
        "control": None,
        "credential_cutoff_utc": q.CUTOFF,
    }
    sources = source_fixture()
    manifest = c.canonical(q.input_manifest(value))
    tar = archive(
        [
            (name, body, tarfile.REGTYPE)
            for name, body in {**sources, "input-manifest.json": manifest}.items()
        ]
    )
    compressed = gzip.compress(tar, mtime=0)
    packet_root = tmp_path / "packet"
    packet_root.mkdir()
    (packet_root / ".git").mkdir()
    (packet_root / ".git/HEAD").write_text("f" * 40 + "\n")
    cipher = packet_root / "input.cms"
    cipher.write_bytes(b"synthetic-envelope")
    blob = hashlib.sha1(
        b"blob " + str(cipher.stat().st_size).encode() + b"\x00" + cipher.read_bytes(),
        usedforsecurity=False,
    ).hexdigest()
    value["packet"] = {
        "commit": "f" * 40,
        "blob": blob,
        "path": "input.cms",
        **{
            prefix + "_" + key: field
            for prefix, body in (
                ("cipher", cipher.read_bytes()),
                ("gzip", compressed),
                ("tar", tar),
                ("manifest", manifest),
            )
            for key, field in pin(body).items()
        },
    }
    request_sha = hashlib.sha256(c.canonical(value)).hexdigest()
    output = tmp_path / "result"
    calls = []

    class FakeChildren:
        def __init__(self):
            self.receipts = []
            self.journal = []
            self.journal_path = None

        def attach_journal(self, *_args):
            pass

        def run(self, role, _argv, _deadline, **kwargs):
            calls.append(role)
            self.receipts.append(
                {
                    "role": role,
                    "exit": 1 if failure == role else 0,
                    "reaped": True,
                    "group_absent": True,
                }
            )
            if role == "worker" and failure == "credential":
                assert float(_argv[_argv.index("--stop") + 1]) == 101.0
                clock[0] = 101.0
                self.receipts[-1]["exit"] = 124
                raise c.AuditHarnessError("DEADLINE")
            if failure == role:
                raise c.AuditHarnessError("CANCELLED" if role == "worker" else "CHILD_FAILED")
            if role == "git":
                return b"b" * 40 + b"\n"
            if role in {"decrypt", "encrypt"}:
                stream, path, category = kwargs["target"]
                raw = compressed if role == "decrypt" else b"synthetic-return-cipher"
                c.write_chunk(
                    stream, path, raw, 0, kwargs["cap"], kwargs["account"], _deadline, category
                )
            if role == "worker":
                report = {
                    "format_id": "tickwitness.sealed-spot-dto-audit.v1",
                    "completion": "COMPLETE",
                    "contract_sha256": q.CONTRACT_SHA256,
                    "request_sha256": request_sha,
                    "input_profile": q.SYNTHETIC_PROFILE,
                    "input_immutability": {"status": "VERIFIED"},
                }
                raw = c.canonical(report)
                (output / "private/audit.json").write_bytes(raw)
                limits = {
                    "limits": q.EXPECTED_LIMITS,
                    "mode": "controls",
                    "completion": "COMPLETE",
                    "inspection_id": hashlib.sha256(raw).hexdigest(),
                }
                (output / "private/effective-limits.json").write_bytes(c.canonical(limits))
            return b""

    monkeypatch.setattr(q, "datetime", Frozen)
    monkeypatch.setattr(q, "Children", FakeChildren)
    monkeypatch.setattr(q, "verify_source_manifest", lambda *_: {"files": 1, "bytes": 1})
    monkeypatch.setattr(q, "require_authenticated_cms", lambda *_: None)
    monkeypatch.setattr(q, "environment", lambda *_: 2)
    monkeypatch.setattr(q, "registry", lambda *_: ({}, {"bytes": 2, "sha256": "0" * 64}))
    monkeypatch.setattr(q, "validate_registries", lambda *_: {"run_id": 2})
    # Reference platform is simulated only around this mocked transport test.
    monkeypatch.setattr(q, "reference_environment", lambda: True)
    monkeypatch.setattr(q, "job_window", lambda _env, started: (started + 240, started + 360, {}))
    result = q.supervise(
        output,
        cipher,
        value,
        request_sha,
        {"TW_AUDIT_TRANSFER_KEY": "SYNTHETIC_KEY_ONLY"},
        started=time.monotonic(),
    )
    captured = capsys.readouterr()
    assert "SYNTHETIC_KEY_ONLY" not in captured.out + captured.err
    assert len(calls) == len(set(calls)) <= 4
    assert calls.count("worker") <= 1
    assert not cipher.exists()
    assert not any((output / "inputs").iterdir())
    assert not (output / "transfer.key.pem").exists()
    if failure == "encrypt":
        assert result == 2
        assert not (output / "public/finalizer.json").exists()
    else:
        finalizer = json.loads((output / "public/finalizer.json").read_bytes())
        assert finalizer["cleanup_complete"]
        assert finalizer["ACK"] == "PENDING"
        assert finalizer["all_children_reaped_and_groups_absent"]
        assert not any((output / "private").iterdir())
        assert result == (0 if failure is None else 2)
        if failure == "credential":
            assert calls == ["git", "decrypt", "worker", "encrypt"]
            assert finalizer["input_unchanged"] == "UNKNOWN"
            assert finalizer["cleanup_complete"]
