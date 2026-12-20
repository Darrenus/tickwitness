"""Private, one-shot offline engineering qualification; never market/replay access."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import resource
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "research/spikes/tardis_offline_v2/config.json"
CONFIG_SHA = "9104fd62c83bbce23cf23837c14b5276cfb21f03dea9fdc25f328986dba2bfb0"
FREEZE = "62cae803886ecbb133f1de760b6c57ecf7546c6d"
_CHUNK = 65536


class AdmissionError(ValueError):
    """An owned enum-only refusal; no source payload or key text."""


def _require(condition, reason):
    if not condition:
        raise AdmissionError(reason)


def _matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _error_code(exc):
    if isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)):
        return "DEADLINE"
    trusted = isinstance(exc, AdmissionError) or (
        type(exc).__name__ in {"TransportError", "CustodyError"}
        and type(exc).__module__ in {"tardis_private_transport", "tardis_offline_custody"}
    )
    candidate = str(exc) if trusted else ""
    return candidate if _matches(r"[A-Z][A-Z0-9_]{0,63}", candidate) else type(exc).__name__


def _alarm(*_):
    raise TimeoutError("DEADLINE")


def _cancel(*_):
    raise AdmissionError("CANCELLED")


def _remaining(deadline, reserve=0):
    remaining = deadline - time.monotonic() - reserve
    _require(remaining > 0, "DEADLINE")
    return remaining


def _pairs(pairs):
    value = {}
    for key, item in pairs:
        _require(key not in value, "DUPLICATE_JSON_KEY")
        value[key] = item
    return value


def _json(raw):
    return json.loads(raw, object_pairs_hook=_pairs)


def _read_regular(path, cap, deadline=None):
    """Bound every read and verify a stable regular descriptor, never follow links."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, "rb", buffering=0) as stream:
        initial = os.fstat(stream.fileno())
        _require(stat.S_ISREG(initial.st_mode), "NOT_REGULAR")
        _require(initial.st_size <= cap, "FILE_BYTES_LIMIT")
        data = bytearray()
        while True:
            if deadline is not None:
                _remaining(deadline)
            chunk = stream.read(min(_CHUNK, cap + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
            _require(len(data) <= cap, "FILE_BYTES_LIMIT")
        final = os.fstat(stream.fileno())
        before = (initial.st_dev, initial.st_ino, initial.st_size, initial.st_mtime_ns)
        after = (final.st_dev, final.st_ino, final.st_size, final.st_mtime_ns)
        _require(before == after, "FILE_MUTATED")
        _require(len(data) == initial.st_size, "FILE_MUTATED")
        return bytes(data)


def _stamp(value):
    _require(isinstance(value, str), "REGISTRY_TIME")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError as exc:
        raise AdmissionError("REGISTRY_TIME") from exc


def _validate_environment(config, env, *, controls=False):
    branch = config["controls_branch" if controls else "execution_branch"]
    expected = {
        "GITHUB_REPOSITORY": config["execution_repository"],
        "GITHUB_ACTOR": config["actor"],
        "GITHUB_TRIGGERING_ACTOR": config["actor"],
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/" + branch,
        "GITHUB_RUN_ATTEMPT": "1",
        "OFFLINE_EXECUTION_PRIVATE": "true",
        "GITHUB_WORKFLOW_REF": (
            config["execution_repository"] + "/" + config["workflow"] + "@refs/heads/" + branch
        ),
    }
    _require(all(env.get(key) == value for key, value in expected.items()), "ENVIRONMENT")
    public_source = env.get("OFFLINE_EXPECTED_SOURCE", "")
    harness_source = env.get("GITHUB_SHA", "")
    _require(_matches(r"[0-9a-f]{40}", public_source), "PUBLIC_SOURCE")
    _require(_matches(r"[0-9a-f]{40}", harness_source), "HARNESS_SOURCE")
    _require(env.get("OFFLINE_EXPECTED_HARNESS") == harness_source, "EXPECTED_HARNESS")
    _require(_matches(r"[1-9][0-9]{0,19}", env.get("GITHUB_RUN_ID", "")), "RUN_ID")
    return public_source, harness_source


def validate_admission(config, env, executions, controls):
    """Pure complete-registry admission with distinct public and private identities."""
    public_source, harness_source = _validate_environment(config, env)
    _require(_matches(r"[1-9][0-9]{0,19}", env.get("OFFLINE_CONTROL_RUN", "")), "CONTROL_ID")
    cipher = env.get("OFFLINE_CONTROL_CIPHER_SHA256", "")
    _require(_matches(r"[0-9a-f]{64}", cipher), "CONTROL_CIPHER")
    run_id = int(env["GITHUB_RUN_ID"])
    control_id = int(env["OFFLINE_CONTROL_RUN"])

    def registry(payload, branch):
        _require(isinstance(payload, dict), "REGISTRY_SHAPE")
        count, rows = payload.get("total_count"), payload.get("workflow_runs")
        _require(
            type(count) is int
            and isinstance(rows, list)
            and 0 <= count <= 100
            and count == len(rows),
            "REGISTRY_INCOMPLETE",
        )
        identifiers = set()
        for row in rows:
            _require(isinstance(row, dict), "REGISTRY_ROW")
            ident = row.get("id")
            _require(type(ident) is int and ident > 0 and ident not in identifiers, "REGISTRY_ID")
            identifiers.add(ident)
            _require(
                row.get("event") == "workflow_dispatch"
                and row.get("head_branch") == branch
                and row.get("path") == config["workflow"],
                "REGISTRY_SCOPE",
            )
            _require(
                isinstance(row.get("repository"), dict)
                and row["repository"].get("full_name") == config["execution_repository"],
                "REGISTRY_REPO",
            )
            _require(row["repository"].get("private") is True, "REGISTRY_PRIVATE")
            _require(
                isinstance(row.get("actor"), dict) and row["actor"].get("login") == config["actor"],
                "REGISTRY_ACTOR",
            )
            _require(
                type(row.get("run_attempt")) is int and row["run_attempt"] >= 1,
                "REGISTRY_ATTEMPT",
            )
            _require(_matches(r"[0-9a-f]{40}", row.get("head_sha")), "REGISTRY_SOURCE")
            _require(
                _stamp(row.get("created_at")) <= _stamp(row.get("updated_at")), "REGISTRY_TIME"
            )
        return rows

    runs = registry(executions, config["execution_branch"])
    prior = registry(controls, config["controls_branch"])
    _require(len(runs) == 1 and runs[0]["id"] == run_id, "CONSUMED_OR_AMBIGUOUS")
    current = runs[0]
    _require(
        current["head_sha"] == harness_source and current["run_attempt"] == 1,
        "CURRENT_SOURCE_ATTEMPT",
    )
    _require(
        current.get("status") == "in_progress" and current.get("conclusion") is None,
        "CURRENT_NOT_RUNNING",
    )
    selected = [row for row in prior if row["id"] == control_id]
    _require(len(selected) == 1, "CONTROL_NOT_FOUND")
    control = selected[0]
    _require(
        control["head_sha"] == harness_source
        and control["run_attempt"] == 1
        and control.get("status") == "completed"
        and control.get("conclusion") == "success",
        "CONTROL_NOT_QUALIFIED",
    )
    _require(
        _stamp(control["created_at"])
        <= _stamp(control["updated_at"])
        < _stamp(current["created_at"])
        and control_id != run_id,
        "CONTROL_NOT_PRIOR",
    )
    return {
        "schema": "tardis-offline-v2-admission/v1",
        "admission_id": config["admission_id"],
        "source": public_source,
        "harness_source": harness_source,
        "freeze": FREEZE,
        "config_sha256": CONFIG_SHA,
        "run_id": run_id,
        "run_attempt": 1,
        "control_run_id": control_id,
        "operator_decrypted_control_cipher_sha256": cipher,
        "decryption_attestation_basis": "trusted_operator_local_receipt_not_GitHub_conclusion",
        "original_source_run": config["original_source_run"],
        "original_result": config["original_result"],
        "original_spent_requests": config["old_original_admission_spent_requests"],
        "new_market_requests": 0,
        "research_executions": 0,
        "old_admissions_reused": False,
        "old_deadline_reopened": False,
    }


def load_config():
    raw = _read_regular(CONFIG, 65536)
    _require(hashlib.sha256(raw).hexdigest() == CONFIG_SHA, "CONFIG_PIN")
    config = _json(raw)
    for field, pin in (
        ("output_recipient", "output_recipient_sha256"),
        ("transfer_certificate", "transfer_certificate_sha256"),
        ("synthetic_packet", "synthetic_cipher_sha256"),
    ):
        data = _read_regular(ROOT / config[field], config["limits"]["input_cipher_bytes"])
        _require(hashlib.sha256(data).hexdigest() == config[pin], "PUBLIC_MATERIAL_PIN")
    _require(config["new_market_requests"] == 0 and config["interpretations"] == 2, "PROFILE")
    return config


def verify_source_manifest(config, expected_source, *, root=None):
    root = ROOT if root is None else root
    raw = _read_regular(root / config["source_manifest"], 65536)
    manifest = _json(raw)
    _require(isinstance(manifest, dict), "SOURCE_MANIFEST")
    _require(set(manifest) == {"public_source", "files"}, "SOURCE_MANIFEST")
    _require(manifest.get("public_source") == expected_source, "SOURCE_MANIFEST_SOURCE")
    entries = manifest.get("files")
    _require(isinstance(entries, list) and 1 <= len(entries) <= 64, "SOURCE_MANIFEST_FILES")
    seen = set()
    total = 0
    for entry in entries:
        _require(isinstance(entry, dict), "SOURCE_MANIFEST_ROW")
        _require(set(entry) == {"path", "sha256", "bytes"}, "SOURCE_MANIFEST_ROW")
        name, size, digest = entry["path"], entry["bytes"], entry["sha256"]
        _require(
            _matches(r"[A-Za-z0-9_./-]{1,240}", name)
            and not PurePosixPath(name).is_absolute()
            and all(part not in {"", ".", ".."} for part in name.split("/"))
            and name not in seen,
            "SOURCE_MANIFEST_PATH",
        )
        _require(type(size) is int and 0 <= size <= 4194304, "SOURCE_MANIFEST_BYTES")
        _require(_matches(r"[0-9a-f]{64}", digest), "SOURCE_MANIFEST_HASH")
        path = root / name
        _require(not any(parent.is_symlink() for parent in path.parents), "SOURCE_MANIFEST_LINK")
        data = _read_regular(path, size)
        _require(len(data) == size and hashlib.sha256(data).hexdigest() == digest, "SOURCE_PIN")
        total += size
        _require(total <= 8388608, "SOURCE_MANIFEST_TOTAL")
        seen.add(name)
    required = {
        "scripts/qualify_tardis_offline_v2.py",
        "scripts/tardis_offline_v2.py",
        "scripts/tardis_offline_custody.py",
        "scripts/tardis_sample_inspection.py",
        "scripts/tardis_private_transport.py",
        "research/spikes/tardis_offline_v2/config.json",
        config["output_recipient"],
        config["transfer_certificate"],
        config["synthetic_packet"],
        config["workflow"],
        "tests/test_tardis_offline_v2_reader.py",
        "tests/test_tardis_offline_v2_admission.py",
        "tests/test_tardis_offline_custody.py",
    }
    _require(required <= seen, "SOURCE_MANIFEST_MISSING_RUNTIME")
    workflow_root = root / ".github/workflows"
    actual = {
        path.relative_to(root).as_posix() for path in workflow_root.rglob("*") if path.is_file()
    }
    _require(actual == {config["workflow"]}, "HARNESS_WORKFLOWS")
    return {"sha256": hashlib.sha256(raw).hexdigest(), "files": len(entries), "bytes": total}


def _checkout(expected, deadline):
    actual = subprocess.run(
        [
            "git",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "core.fsmonitor=false",
            "rev-parse",
            "HEAD",
        ],
        cwd=ROOT,
        env={"PATH": "/usr/bin:/bin", "LANG": "C", "TZ": "UTC"},
        capture_output=True,
        check=True,
        timeout=min(3, _remaining(deadline, 27)),
    ).stdout
    _require(actual == (expected + "\n").encode("ascii"), "CHECKOUT")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    _require(spec is not None and spec.loader is not None, "MODULE")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _write(path, value, cap=1048576):
    data = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()
    _require(len(data) <= cap, "REPORT_LIMIT")
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb", buffering=0) as stream:
        _require(stream.write(data) == len(data), "SHORT_WRITE")
        os.fsync(stream.fileno())


def _owned_usage(output, config, *, reserve=0, extra=None):
    total = 0
    private = 0
    count = 0
    for path in output.rglob("*"):
        _require(not path.is_symlink(), "SCRATCH_LINK")
        if path.is_dir():
            continue
        info = path.stat()
        _require(stat.S_ISREG(info.st_mode), "SCRATCH_NOT_REGULAR")
        total += info.st_size
        private += info.st_size if path.is_relative_to(output / "private") else 0
        count += 1
    if extra is not None and extra.exists() and not extra.is_relative_to(output):
        info = extra.stat()
        _require(stat.S_ISREG(info.st_mode) and not extra.is_symlink(), "INPUT_NOT_REGULAR")
        total += info.st_size
        count += 1
    limits = config["limits"]
    _require(count + 4 <= limits["files"], "FILE_COUNT")
    _require(total + reserve <= limits["managed_bytes"], "MANAGED_LIMIT")
    _require(private + reserve <= limits["plaintext_bytes"], "PLAINTEXT_LIMIT")
    return {"files": count, "managed_bytes": total, "private_bytes": private}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _registry(config, branch, deadline):
    query = urllib.parse.urlencode(
        {"branch": branch, "event": "workflow_dispatch", "per_page": 100}
    )
    workflow = urllib.parse.quote(config["workflow"].rsplit("/", 1)[-1], safe="")
    url = (
        "https://api.github.com/repos/"
        + config["execution_repository"]
        + "/actions/workflows/"
        + workflow
        + "/runs?"
        + query
    )
    token = os.environ.get("GITHUB_TOKEN", "")
    _require(bool(token), "REGISTRY_CREDENTIAL")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "TickWitness-private-offline-admission",
        },
    )
    with opener.open(request, timeout=min(10, _remaining(deadline, 27))) as response:
        _require(response.status == 200 and not response.headers.get("Link"), "REGISTRY_INCOMPLETE")
        data = bytearray()
        while True:
            _remaining(deadline, 27)
            chunk = response.read(min(_CHUNK, 2097153 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
            _require(len(data) <= 2097152, "REGISTRY_LIMIT")
    return _json(data)


def _input_snapshot(root, config, deadline):
    result = []
    for entry in config["input"]["files"]:
        path = root / "inputs" / entry["name"]
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, "rb", buffering=0) as stream:
            initial = os.fstat(stream.fileno())
            _require(stat.S_ISREG(initial.st_mode), "INPUT_NOT_REGULAR")
            _require(not (initial.st_mode & 0o222), "INPUT_NOT_READ_ONLY")
            _require(initial.st_size == entry["bytes"], "INPUT_PIN")
            digest = hashlib.sha256()
            observed = 0
            while True:
                _remaining(deadline)
                chunk = stream.read(min(_CHUNK, entry["bytes"] + 1 - observed))
                if not chunk:
                    break
                observed += len(chunk)
                _require(observed <= entry["bytes"], "INPUT_PIN")
                digest.update(chunk)
            final = os.fstat(stream.fileno())
            before = (initial.st_dev, initial.st_ino, initial.st_size, initial.st_mtime_ns)
            after = (final.st_dev, final.st_ino, final.st_size, final.st_mtime_ns)
            _require(before == after, "INPUT_MUTATED")
            _require(
                observed == entry["bytes"] and digest.hexdigest() == entry["sha256"], "INPUT_PIN"
            )
            result.append({"name": entry["name"], "bytes": observed, "sha256": digest.hexdigest()})
    return result


def _validate_inspection_report(report):
    _require(isinstance(report, dict), "INSPECTION_REPORT")
    _require(report.get("status") in {"PASS", "FAIL", "PARTIAL"}, "INSPECTION_REPORT")
    _require(type(report.get("all_ten_files_parsed")) is bool, "INSPECTION_REPORT")
    for key in ("source_event_bytes", "disposition_bytes"):
        _require(type(report.get(key)) is int and report[key] >= 0, "INSPECTION_REPORT")
    for key in ("source_events_sha256", "dispositions_sha256"):
        _require(_matches(r"[0-9a-f]{64}", report.get(key)), "INSPECTION_REPORT")
    counts = report.get("counts")
    _require(isinstance(counts, dict), "INSPECTION_REPORT")
    for key in ("converted_events", "line_dispositions", "row_dispositions"):
        _require(type(counts.get(key)) is int and counts[key] >= 0, "INSPECTION_REPORT")


def _interpret_twice(root, config, deadline, reader):
    """Two fixed interpretations, one worker clock; never change profile or source."""
    limits = config["limits"]
    initial = _input_snapshot(root, config, deadline)
    metadata = _read_regular(
        root / "inputs/metadata.original.json", limits["metadata_bytes"], deadline
    )
    paths = [root / "inputs" / f"raw-{offset:02d}.ndjson" for offset in range(10)]
    reports = []
    projections = []
    state = {
        "schema": "tardis-offline-v2-determinism/v1",
        "status": "NOT_EVALUATED",
        "interpretation_limit": 2,
        "intents": 0,
        "returned": 0,
        "same_worker": True,
        "same_cpu_and_wall_budget": True,
        "input_unchanged": False,
        "projections_equal": None,
        "source_events_equal": None,
        "dispositions_equal": None,
        "new_market_requests": 0,
        "research_executions": 0,
        "error": None,
    }
    journal_path = root / "interpretations.jsonl"
    descriptor = os.open(journal_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb", buffering=0) as journal:

        def record(value):
            data = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
            _require(journal.tell() + len(data) <= limits["report_bytes"], "JOURNAL_LIMIT")
            _require(journal.write(data) == len(data), "SHORT_WRITE")
            os.fsync(journal.fileno())

        try:
            for ordinal in (1, 2):
                _remaining(deadline)
                state["intents"] += 1
                record({"kind": "intent", "ordinal": ordinal, "digest_only": ordinal == 2})
                report = reader.inspect_offline_v2(
                    paths, metadata, root, config, digest_only=ordinal == 2
                )
                _validate_inspection_report(report)
                state["returned"] += 1
                reports.append(report)
                projection = reader.deterministic_projection(report)
                _require(isinstance(projection, dict), "INSPECTION_PROJECTION")
                projections.append(projection)
                if ordinal == 2:
                    _write(root / "second-inspection.json", report, limits["report_bytes"])
                record({"kind": "return", "ordinal": ordinal, "status": report.get("status")})
                _require(_input_snapshot(root, config, deadline) == initial, "INPUT_MUTATED")
                if report.get("failure") is not None or not report.get("all_ten_files_parsed"):
                    state["status"] = "INCOMPLETE"
                    break
            state["input_unchanged"] = _input_snapshot(root, config, deadline) == initial
            _require(state["input_unchanged"], "INPUT_MUTATED")
            if len(reports) == 2:
                state["projections_equal"] = projections[0] == projections[1]
                for name, prefix in (
                    ("source_events_equal", "source_events"),
                    ("dispositions_equal", "dispositions"),
                ):
                    if prefix == "source_events":
                        keys = ("source_event_bytes", "source_events_sha256")
                    else:
                        keys = ("disposition_bytes", "dispositions_sha256")
                    state[name] = all(reports[0].get(key) == reports[1].get(key) for key in keys)
                state["source_events_equal"] = state["source_events_equal"] and (
                    reports[0]["counts"]["converted_events"]
                    == reports[1]["counts"]["converted_events"]
                )
                state["dispositions_equal"] = state["dispositions_equal"] and all(
                    reports[0]["counts"][key] == reports[1]["counts"][key]
                    for key in ("line_dispositions", "row_dispositions")
                )
                state["status"] = (
                    "PASS"
                    if all(
                        state[key]
                        for key in (
                            "projections_equal",
                            "source_events_equal",
                            "dispositions_equal",
                        )
                    )
                    else "FAIL"
                )
        except BaseException as exc:
            state["status"] = "PARTIAL"
            state["error"] = _error_code(exc)
        finally:
            _write(root / "determinism.json", state, limits["report_bytes"])
    return 0 if state["status"] == "PASS" and all(r.get("status") == "PASS" for r in reports) else 2


def _deny_worker_authority(event, arguments):
    if event.startswith("socket.") or event in {
        "subprocess.Popen",
        "os.system",
        "os.fork",
        "os.forkpty",
        "os.posix_spawn",
        "os.exec",
    }:
        raise AdmissionError("WORKER_AUTHORITY")
    if event == "import" and arguments:
        name = arguments[0]
        if isinstance(name, str) and name.split(".", 1)[0] in {
            "nautilus_trader",
            "tickwitness",
            "openai",
            "zhipuai",
        }:
            raise AdmissionError("WORKER_AUTHORITY")


def _worker(root, deadline):
    config = load_config()
    limits = config["limits"]
    _require(math.isfinite(deadline) and 0 < deadline - time.monotonic() <= 150, "WORKER_DEADLINE")
    resource.setrlimit(resource.RLIMIT_CPU, (limits["worker_cpu_seconds"],) * 2)
    resource.setrlimit(resource.RLIMIT_AS, (limits["worker_ram_bytes"],) * 2)
    resource.setrlimit(resource.RLIMIT_NOFILE, (limits["worker_fds"],) * 2)
    resource.setrlimit(resource.RLIMIT_FSIZE, (limits["worker_file_bytes"],) * 2)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGALRM, _alarm)
    signal.signal(signal.SIGTERM, _cancel)
    signal.signal(signal.SIGINT, _cancel)
    signal.setitimer(signal.ITIMER_REAL, max(0.001, deadline - time.monotonic()))
    try:
        admission = _json(_read_regular(root / "admission.json", limits["report_bytes"], deadline))
        _require(
            admission.get("admission_id") == config["admission_id"]
            and admission.get("config_sha256") == CONFIG_SHA
            and admission.get("freeze") == FREEZE,
            "WORKER_ADMISSION",
        )
        reader = _load("tardis_offline_v2")
        sys.addaudithook(_deny_worker_authority)
        return _interpret_twice(root, config, deadline, reader)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def _group_absent(pid):
    try:
        os.killpg(pid, 0)
        return False
    except ProcessLookupError:
        return True


def _capture_child(private, deadline, config, parent):
    child = subprocess.Popen(
        [
            sys.executable,
            "-I",
            str(Path(__file__).resolve()),
            "--worker",
            str(private),
            "--deadline",
            str(deadline),
        ],
        cwd=ROOT,
        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TZ": "UTC"},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
        close_fds=True,
    )
    parent["worker_started"] = True
    streams = []
    try:
        with selectors.DefaultSelector() as selector:
            for name, pipe in (("worker.stdout", child.stdout), ("worker.stderr", child.stderr)):
                stream = (private / name).open("xb", buffering=0)
                streams.append(stream)
                selector.register(pipe, selectors.EVENT_READ, [stream, 0])
            while selector.get_map():
                remaining = _remaining(deadline)
                for key, _ in selector.select(min(0.25, remaining)):
                    sink, used = key.data
                    chunk = os.read(key.fd, min(16384, config["limits"]["stdio_bytes"] - used + 1))
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    accepted = chunk[: config["limits"]["stdio_bytes"] - used]
                    _require(sink.write(accepted) == len(accepted), "SHORT_WRITE")
                    key.data[1] += len(accepted)
                    _require(len(chunk) == len(accepted), "STDIO_LIMIT")
            child.wait(timeout=_remaining(deadline))
        _require(_group_absent(child.pid), "UNEXPECTED_DESCENDANT")
        return child.returncode
    finally:
        termination_deadline = time.monotonic() + config["limits"]["termination_seconds"]
        for stream in streams:
            stream.close()
        if child.poll() is None or not _group_absent(child.pid):
            with suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGKILL)
        with suppress(subprocess.TimeoutExpired):
            child.wait(timeout=max(0.001, termination_deadline - time.monotonic()))
        while not _group_absent(child.pid) and time.monotonic() < termination_deadline:
            time.sleep(0.01)
        parent["worker_exit"] = child.returncode
        parent["process_reaped"] = child.poll() is not None
        parent["group_absent"] = _group_absent(child.pid)
        for pipe in (child.stdout, child.stderr):
            if pipe is not None:
                pipe.close()


def _cleanup_staging(key_root):
    if key_root.is_symlink():
        key_root.unlink()
    elif key_root.exists():
        shutil.rmtree(key_root)
    _require(not key_root.exists() and not key_root.is_symlink(), "STAGING_CLEANUP")


def _require_custody(receipt, config, *, synthetic=False):
    _require(isinstance(receipt, dict), "CUSTODY_RECEIPT")
    _require(
        all(
            receipt.get(key) is True
            for key in (
                "completed",
                "authenticated",
                "process_reaped",
                "key_removed",
                "staging_removed",
            )
        )
        and type(receipt.get("openssl_exit")) is int
        and receipt["openssl_exit"] == 0
        and receipt.get("error") is None,
        "CUSTODY_NOT_COMPLETED",
    )
    if synthetic:
        _require(receipt.get("synthetic_match") is True, "SYNTHETIC_NOT_VERIFIED")
    else:
        _require(
            type(receipt.get("materialized_files")) is int
            and receipt["materialized_files"] == config["limits"]["input_members"],
            "INPUT_MEMBERS_INCOMPLETE",
        )


def _safe_summary(private, parent, config):
    result = {
        "schema": "tardis-offline-v2-safe-summary/v1",
        "parent": parent,
        "flags": config["flags"],
        "data_ready": False,
        "new_market_requests": 0,
        "research_executions": 0,
        "original_result_unchanged": True,
        "original_result": config["original_result"],
    }
    for file, name in (("inspection.json", "inspection"), ("determinism.json", "determinism")):
        path = private / file
        if not path.exists():
            result[name + "_status"] = "NOT_EVALUATED"
            continue
        report = _json(_read_regular(path, config["limits"]["report_bytes"]))
        status = report.get("status")
        result[name + "_status"] = (
            status
            if status in {"PASS", "FAIL", "PARTIAL", "INCOMPLETE", "NOT_EVALUATED"}
            else "UNKNOWN"
        )
        if name == "inspection":
            result["inspection_counts"] = {
                key: value
                for key, value in report.get("counts", {}).items()
                if _matches(r"[a-z][a-z0-9_]{0,63}", key) and type(value) is int and value >= 0
            }
        else:
            result["determinism_returned"] = report.get("returned")
            result["determinism_input_unchanged"] = report.get("input_unchanged") is True
    return result


def execute(output, *, controls=False, input_path=None):
    start = time.monotonic()
    config = load_config()
    deadline = start + config["limits"]["total_wall_seconds"]
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    private, public, key_root = output / "private", output / "public", output / "transfer-staging"
    private.mkdir(mode=0o700)
    public.mkdir(mode=0o700)
    key_root.mkdir(mode=0o700)
    parent = {
        "status": "UNKNOWN",
        "controls": controls,
        "worker_started": False,
        "worker_exit": None,
        "process_reaped": False,
        "group_absent": None,
        "staging_removed": False,
        "error": None,
        "freeze": FREEZE,
        "public_source": "UNKNOWN",
        "harness_source": "UNKNOWN",
        "new_market_requests": 0,
        "old_deadline_reopened": False,
    }
    key_text = os.environ.pop("OFFLINE_TRANSFER_KEY", "")
    transport = _load("tardis_offline_custody")
    custody = _load("tardis_private_transport")
    signal.signal(signal.SIGALRM, _alarm)
    signal.signal(signal.SIGTERM, _cancel)
    signal.signal(signal.SIGINT, _cancel)
    signal.setitimer(signal.ITIMER_REAL, max(0.001, deadline - 27 - time.monotonic()))
    try:
        source, harness = _validate_environment(config, os.environ, controls=controls)
        parent["public_source"], parent["harness_source"] = source, harness
        manifest = verify_source_manifest(config, source)
        _checkout(harness, deadline)
        _write(private / "source-manifest-receipt.json", manifest)
        _require(bool(key_text), "TRANSFER_CREDENTIAL")
        _require(
            datetime.now(UTC) < _stamp(config["transfer_secret_not_after"]), "TRANSFER_EXPIRED"
        )
        if controls:
            probe = transport.synthetic_transfer_probe(
                ROOT / config["synthetic_packet"], key_root, config, key_text, deadline - 27
            )
            _write(private / "synthetic-transfer.json", probe)
            _require_custody(probe, config, synthetic=True)
            synthetic = private / "synthetic.txt"
            with synthetic.open("xb") as stream:
                payload = b"TickWitness offline custody probe v2\n"
                _require(stream.write(payload) == len(payload), "SHORT_WRITE")
            parent["status"] = "SYNTHETIC_ONLY"
        else:
            executions = _registry(config, config["execution_branch"], deadline)
            controls_registry = _registry(config, config["controls_branch"], deadline)
            admission = validate_admission(config, os.environ, executions, controls_registry)
            _write(private / "admission.json", admission)
            _write(
                private / "registries.json",
                {"executions": executions, "controls": controls_registry},
                4194304,
            )
            _require(input_path is not None, "INPUT_REQUIRED")
            _owned_usage(output, config, reserve=12582912, extra=input_path)
            inputs = private / "inputs"
            inputs.mkdir(mode=0o700)
            transfer = transport.authenticate_and_materialize(
                input_path, inputs, key_root, config, key_text, deadline - 27
            )
            _write(private / "transfer-receipt.json", transfer)
            _require_custody(transfer, config)
            _cleanup_staging(key_root)
            parent["staging_removed"] = True
            key_text = ""
            _input_snapshot(private, config, deadline - 27)
            _owned_usage(output, config, reserve=31457280, extra=input_path)
            child_deadline = min(start + config["limits"]["worker_wall_seconds"], deadline - 27)
            _require(child_deadline > time.monotonic(), "DEADLINE")
            code = _capture_child(private, child_deadline, config, parent)
            _owned_usage(output, config, extra=input_path)
            parent["status"] = "PASS" if code == 0 else "PARTIAL"
    except BaseException as exc:
        parent["status"] = "REFUSED_OR_PARTIAL"
        parent["error"] = _error_code(exc)
    finally:
        key_text = ""
        with suppress(Exception):
            _cleanup_staging(key_root)
        parent["staging_removed"] = not key_root.exists() and not key_root.is_symlink()
        if not parent["staging_removed"]:
            parent["status"] = "REFUSED_OR_PARTIAL"
            parent["error"] = "STAGING_CLEANUP"
        signal.setitimer(signal.ITIMER_REAL, 0)
    parent["elapsed_before_seal_seconds"] = time.monotonic() - start
    signal.setitimer(signal.ITIMER_REAL, max(0.001, deadline - time.monotonic()))
    try:
        try:
            _write(private / "parent.json", parent)
            summary = _safe_summary(private, parent, config)
        except BaseException as exc:
            parent["status"] = "PARTIAL"
            parent["error"] = _error_code(exc)
            summary = {"status": "PARTIAL", "parent": parent, "data_ready": False}
        try:
            _write(public / "summary.json", summary)
        finally:
            sealed = custody.seal_evidence(
                private,
                public,
                ROOT / config["output_recipient"],
                config["limits"],
                min(deadline, time.monotonic() + config["limits"]["seal_seconds"]),
            )
        _require(sealed.get("completed") is True, "ENCRYPTED_RETURN_FAILED")
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    return 0 if parent["status"] in {"PASS", "SYNTHETIC_ONLY"} else 2


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--controls", type=Path)
    group.add_argument("--run", type=Path)
    group.add_argument("--worker", type=Path)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--deadline", type=float)
    args = parser.parse_args()
    try:
        if args.worker is not None:
            _require(args.deadline is not None and args.input is None, "DEADLINE")
            return _worker(args.worker, args.deadline)
        _require(args.deadline is None, "DEADLINE_OVERRIDE")
        _require(args.controls is None or args.input is None, "CONTROLS_INPUT_FORBIDDEN")
        return execute(
            args.controls or args.run, controls=args.controls is not None, input_path=args.input
        )
    except BaseException as exc:
        print(json.dumps({"status": "FAIL", "error": _error_code(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
