"""One-shot, trusted-owner source inspection; never a product replay admission."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import resource
import selectors
import signal
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "research/spikes/tardis_sample/config.json"
CONFIG_SHA = "f03747feb070daee0b520dfd1ec909e96e44ca89d489da1713c7f5438b5024a3"
FREEZE = "c8c6597ebda47dec9d105220edd409a88e1ecea3"


class AdmissionError(ValueError):
    """A safe, fixed refusal code; never contains provider response text."""


def _require(condition, reason):
    if not condition:
        raise AdmissionError(reason)


def _error_code(exc):
    if isinstance(exc, TimeoutError):
        return "DEADLINE"
    trusted = isinstance(exc, AdmissionError) or (
        type(exc).__name__ == "TransportError"
        and type(exc).__module__ == "tardis_private_transport"
    )
    candidate = str(exc) if trusted else ""
    return candidate if re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", candidate) else type(exc).__name__


def _alarm(*_):
    raise TimeoutError("DEADLINE")


def _cancel(*_):
    raise AdmissionError("CANCELLED")


def _matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _stamp(value):
    _require(isinstance(value, str), "REGISTRY_TIME")
    try:
        result = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError as exc:
        raise AdmissionError("REGISTRY_TIME") from exc
    return result


def validate_admission(config, env, executions, controls):
    """Pure registry predicate. Both payloads must be complete bounded registries."""
    expected = {
        "GITHUB_REPOSITORY": config["repository"],
        "GITHUB_ACTOR": config["actor"],
        "GITHUB_TRIGGERING_ACTOR": config["actor"],
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/" + config["execution_branch"],
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_WORKFLOW_REF": config["repository"]
        + "/"
        + config["workflow"]
        + "@refs/heads/"
        + config["execution_branch"],
    }
    _require(all(env.get(k) == v for k, v in expected.items()), "ENVIRONMENT")
    source = env.get("GITHUB_SHA", "")
    _require(_matches(r"[0-9a-f]{40}", source), "SOURCE")
    _require(env.get("TARDIS_EXPECTED_SOURCE") == source, "EXPECTED_SOURCE")
    _require(_matches(r"[1-9][0-9]{0,19}", env.get("GITHUB_RUN_ID", "")), "RUN_ID")
    _require(_matches(r"[1-9][0-9]{0,19}", env.get("TARDIS_CONTROL_RUN", "")), "CONTROL_ID")
    _require(
        _matches(r"[0-9a-f]{64}", env.get("TARDIS_CONTROL_CIPHER_SHA256", "")), "CONTROL_CIPHER"
    )
    run_id = int(env["GITHUB_RUN_ID"])
    control_id = int(env["TARDIS_CONTROL_RUN"])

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
        ids = set()
        for row in rows:
            _require(isinstance(row, dict), "REGISTRY_ROW")
            ident = row.get("id")
            _require(type(ident) is int and ident > 0 and ident not in ids, "REGISTRY_ID")
            ids.add(ident)
            _require(
                row.get("event") == "workflow_dispatch"
                and row.get("head_branch") == branch
                and row.get("path") == config["workflow"],
                "REGISTRY_SCOPE",
            )
            _require(
                isinstance(row.get("repository"), dict)
                and row["repository"].get("full_name") == config["repository"],
                "REGISTRY_REPO",
            )
            _require(
                isinstance(row.get("actor"), dict) and row["actor"].get("login") == config["actor"],
                "REGISTRY_ACTOR",
            )
            _require(
                type(row.get("run_attempt")) is int and row["run_attempt"] >= 1, "REGISTRY_ATTEMPT"
            )
            _require(_matches(r"[0-9a-f]{40}", row.get("head_sha", "")), "REGISTRY_SOURCE")
            _require(
                _stamp(row.get("created_at")) <= _stamp(row.get("updated_at")), "REGISTRY_TIME"
            )
        return rows

    runs = registry(executions, config["execution_branch"])
    qualified = registry(controls, config["controls_branch"])
    _require(len(runs) == 1 and runs[0]["id"] == run_id, "CONSUMED_OR_AMBIGUOUS")
    current = runs[0]
    _require(
        current["head_sha"] == source and current["run_attempt"] == 1, "CURRENT_SOURCE_ATTEMPT"
    )
    _require(
        current.get("status") == "in_progress" and current.get("conclusion") is None,
        "CURRENT_NOT_RUNNING",
    )
    matches = [row for row in qualified if row["id"] == control_id]
    _require(len(matches) == 1, "CONTROL_NOT_FOUND")
    control = matches[0]
    _require(
        control["head_sha"] == source
        and control.get("status") == "completed"
        and control.get("conclusion") == "success",
        "CONTROL_NOT_QUALIFIED",
    )
    _require(
        _stamp(control["created_at"])
        <= _stamp(control["updated_at"])
        <= _stamp(current["created_at"])
        and control_id != run_id,
        "CONTROL_NOT_PRIOR",
    )
    return {
        "admission_id": config["admission_id"],
        "source": source,
        "freeze": FREEZE,
        "run_id": run_id,
        "run_attempt": 1,
        "control_run_id": control_id,
        "operator_decrypted_control_cipher_sha256": env["TARDIS_CONTROL_CIPHER_SHA256"],
        "decryption_attestation_basis": "trusted_operator_local_receipt_not_GitHub_conclusion",
        "research_executions": 0,
        "old_admissions_reused": False,
    }


def load_config():
    raw = CONFIG.read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == CONFIG_SHA, "CONFIG_PIN")
    config = json.loads(raw)
    cert = ROOT / config["private_recipient"]
    _require(
        hashlib.sha256(cert.read_bytes()).hexdigest() == config["recipient_sha256"], "RECIPIENT_PIN"
    )
    return config


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    if spec is None or spec.loader is None:
        raise AdmissionError("MODULE")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _write(path, value, cap=1048576):
    data = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()
    _require(len(data) <= cap, "REPORT_LIMIT")
    with path.open("xb") as stream:
        _require(stream.write(data) == len(data), "SHORT_WRITE")
        stream.flush()
        os.fsync(stream.fileno())


def _usage(root, config, reserve=0):
    files = [p for p in root.rglob("*") if p.is_file()]
    _require(not any(p.is_symlink() for p in root.rglob("*")), "SYMLINK")
    _require(len(files) < config["limits"]["files"], "FILE_COUNT")
    size = sum(p.stat().st_size for p in files)
    _require(size + reserve <= config["limits"]["plaintext_bytes"], "PLAINTEXT_LIMIT")
    return size


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _registry(config, branch, deadline):
    query = urllib.parse.urlencode(
        {"branch": branch, "event": "workflow_dispatch", "per_page": 100}
    )
    url = (
        "https://api.github.com/repos/"
        + config["repository"]
        + "/actions/workflows/docs.yml/runs?"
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
            "User-Agent": "TickWitness-source-admission",
        },
    )
    remaining = deadline - time.monotonic()
    _require(remaining > 27, "DEADLINE")
    with opener.open(request, timeout=min(10, remaining - 27)) as response:
        _require(response.status == 200 and not response.headers.get("Link"), "REGISTRY_INCOMPLETE")
        raw = response.read(2097153)
    _require(len(raw) <= 2097152, "REGISTRY_LIMIT")
    return json.loads(raw)


def _worker(root, deadline):
    config = load_config()
    limits = config["limits"]
    resource.setrlimit(resource.RLIMIT_CPU, (limits["worker_cpu_seconds"],) * 2)
    resource.setrlimit(resource.RLIMIT_AS, (limits["worker_ram_bytes"],) * 2)
    resource.setrlimit(resource.RLIMIT_NOFILE, (limits["worker_fds"],) * 2)
    resource.setrlimit(resource.RLIMIT_FSIZE, (limits["worker_file_bytes"],) * 2)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, max(0.001, deadline - time.monotonic()))
    transport = _load("tardis_private_transport")
    inspector = _load("tardis_sample_inspection")
    state = {
        "status": "PARTIAL",
        "requests": 0,
        "raw_responses": 0,
        "http_raw_responses": 0,
        "metadata": "NOT_ACQUIRED",
        "converted": "NOT_EVALUATED",
        "error": None,
    }
    compressed = 0
    decoded = 0
    paths = []
    try:
        with (root / "requests.jsonl").open("xb", buffering=0) as journal:

            def fetch(url, path, cap, encoding):
                _require(state["requests"] < limits["market_requests"], "REQUEST_LIMIT")
                _require(time.monotonic() < deadline, "DEADLINE")
                _usage(root, config, cap)
                state["requests"] += 1
                intent = {
                    "ordinal": state["requests"],
                    "url": url,
                    "download_wall_ns": time.time_ns(),
                    "download_monotonic_ns": time.monotonic_ns(),
                }
                data = (json.dumps({"intent": intent}) + "\n").encode()
                _require(journal.write(data) == len(data), "SHORT_WRITE")
                os.fsync(journal.fileno())
                result = transport.fetch_bounded(
                    url, path, cap, deadline, limits["request_seconds"], encoding
                )
                data = (
                    json.dumps({"ordinal": state["requests"], "result": result}) + "\n"
                ).encode()
                _require(journal.write(data) == len(data), "SHORT_WRITE")
                os.fsync(journal.fileno())
                _require(result.get("completed") is True, "FETCH_FAILED")
                return result

            metadata_path = root / "metadata.original.json"
            fetch(
                config["metadata_url"],
                metadata_path,
                limits["metadata_bytes"],
                config["metadata_encoding"],
            )
            metadata = metadata_path.read_bytes()
            _require(
                hashlib.sha256(metadata).hexdigest() == config["metadata_expected_sha256"],
                "METADATA_CHANGED",
            )
            state["metadata"] = "PIN_MATCH"
            for offset in config["offsets"]:
                query = urllib.parse.urlencode(
                    {
                        "from": config["from"],
                        "offset": offset,
                        "sliceSize": config["slice_size"],
                        "filters": json.dumps(config["filters"], separators=(",", ":")),
                    }
                )
                source = root / f"raw-{offset:02d}.gz"
                target = root / f"raw-{offset:02d}.ndjson"
                cap = min(
                    limits["compressed_body_bytes"], limits["total_compressed_bytes"] - compressed
                )
                _require(cap > 0, "COMPRESSED_LIMIT")
                result = fetch(config["data_url"] + "?" + query, source, cap, "gzip")
                state["http_raw_responses"] += 1
                compressed += result["bytes"]
                cap = min(limits["decoded_body_bytes"], limits["total_decoded_bytes"] - decoded)
                _require(cap > 0, "DECODED_LIMIT")
                _usage(root, config, cap)
                decoded += transport.decode_gzip(source, target, cap, deadline)
                paths.append(target)
                state["raw_responses"] += 1
            _usage(
                root,
                config,
                limits["converted_bytes"] + limits["dispositions_bytes"] + limits["report_bytes"],
            )
            inspected = inspector.inspect_sample(paths, metadata, root, config)
            state["converted"] = inspected.get("status", "UNKNOWN")
            state["status"] = "PASS" if state["converted"] == "PASS" else "PARTIAL"
    except BaseException as exc:
        state["error"] = _error_code(exc)
        state["status"] = "PARTIAL" if state["requests"] else "FAIL"
    state["compressed_complete_bytes"] = compressed
    state["decoded_complete_bytes"] = decoded
    state["compressed_bytes"] = sum(
        (root / f"raw-{i:02d}.gz").stat().st_size
        for i in range(10)
        if (root / f"raw-{i:02d}.gz").exists()
    )
    state["decoded_bytes"] = sum(
        (root / f"raw-{i:02d}.ndjson").stat().st_size
        for i in range(10)
        if (root / f"raw-{i:02d}.ndjson").exists()
    )
    state["byte_count_basis"] = "retained_complete_and_partial_prefixes"
    state["applied_limits"] = limits
    state["download_finished_wall_ns"] = time.time_ns()
    _write(root / "acquisition.json", state)
    return 0 if state["status"] == "PASS" else 2


def _safe_summary(private, parent):
    result = {
        "schema": "tardis-source-safe-summary/v1",
        "parent": parent,
        "flags": {
            "product_spot_profile_ready": False,
            "replay_qualified": False,
            "protocol_admitted": False,
            "model_access": False,
            "M1_enabled": False,
            "external_human_complete": False,
        },
    }
    path = private / "acquisition.json"
    if path.exists():
        source = json.loads(path.read_bytes())
        result["acquisition"] = {
            k: source.get(k)
            for k in (
                "status",
                "requests",
                "raw_responses",
                "http_raw_responses",
                "metadata",
                "converted",
                "error",
                "compressed_bytes",
                "decoded_bytes",
            )
        }
    path = private / "inspection.json"
    if path.exists():
        source = json.loads(path.read_bytes())
        result["inspection_status"] = source.get("status", "UNKNOWN")
        result["inspection_counts"] = {
            k: v for k, v in source.get("counts", {}).items() if type(v) is int and v >= 0
        }
    result["clock_accuracy"] = "UNKNOWN"
    result["capture_completeness"] = "UNKNOWN"
    result["min_notional"] = "UNKNOWN"
    result["live_capture"] = "NOT_PERFORMED"
    return result


def execute(output, controls=False):
    start = time.monotonic()
    config = load_config()
    deadline = start + config["limits"]["total_wall_seconds"]
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    private, public = output / "private", output / "public"
    private.mkdir(mode=0o700)
    public.mkdir()
    parent = {
        "status": "UNKNOWN",
        "controls": controls,
        "worker_started": False,
        "worker_exit": None,
        "process_reaped": False,
        "group_absent": None,
        "error": None,
        "source": os.environ.get("GITHUB_SHA", "UNKNOWN"),
        "freeze": FREEZE,
    }
    transport = _load("tardis_private_transport")
    signal.signal(signal.SIGALRM, _alarm)
    signal.signal(signal.SIGTERM, _cancel)
    signal.signal(signal.SIGINT, _cancel)
    signal.setitimer(signal.ITIMER_REAL, max(0.001, start + 150 - time.monotonic()))
    try:
        if controls:
            (private / "synthetic.txt").write_bytes(b"TickWitness synthetic custody probe v1\n")
            parent["status"] = "SYNTHETIC_ONLY"
        else:
            _require(os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch", "ENVIRONMENT")
            executions = _registry(config, config["execution_branch"], deadline)
            controls_registry = _registry(config, config["controls_branch"], deadline)
            admission = validate_admission(config, os.environ, executions, controls_registry)
            checkout = (
                subprocess.run(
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
                    env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")},
                    capture_output=True,
                    check=True,
                    timeout=3,
                )
                .stdout.decode()
                .strip()
            )
            _require(checkout == admission["source"], "CHECKOUT")
            _write(private / "admission.json", admission)
            _write(
                private / "registries.json",
                {"executions": executions, "controls": controls_registry},
                4194304,
            )
            child_deadline = min(start + config["limits"]["worker_wall_seconds"], deadline - 27)
            _require(child_deadline > time.monotonic(), "DEADLINE")
            child = subprocess.Popen(
                [
                    sys.executable,
                    "-I",
                    str(Path(__file__).resolve()),
                    "--worker",
                    str(private),
                    "--deadline",
                    str(child_deadline),
                ],
                cwd=ROOT,
                env={
                    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                    "LANG": "C.UTF-8",
                    "TZ": "UTC",
                },
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
            parent["worker_started"] = True
            try:
                with selectors.DefaultSelector() as selector:
                    streams = []
                    try:
                        for name, pipe in (
                            ("worker.stdout", child.stdout),
                            ("worker.stderr", child.stderr),
                        ):
                            sink = (private / name).open("xb")
                            streams.append(sink)
                            selector.register(pipe, selectors.EVENT_READ, [sink, 0])
                        while selector.get_map():
                            remaining = child_deadline - time.monotonic()
                            _require(remaining > 0, "DEADLINE")
                            for key, _ in selector.select(min(0.25, remaining)):
                                sink, used = key.data
                                chunk = os.read(
                                    key.fd, min(16384, config["limits"]["stdio_bytes"] - used + 1)
                                )
                                if not chunk:
                                    selector.unregister(key.fileobj)
                                    continue
                                accepted = chunk[: config["limits"]["stdio_bytes"] - used]
                                _require(sink.write(accepted) == len(accepted), "SHORT_WRITE")
                                key.data[1] += len(accepted)
                                _require(len(chunk) == len(accepted), "STDIO_LIMIT")
                        child.wait(timeout=max(0.001, child_deadline - time.monotonic()))
                    finally:
                        for stream in streams:
                            stream.close()
                parent["worker_exit"] = child.returncode
                parent["process_reaped"] = child.poll() is not None
                try:
                    os.killpg(child.pid, 0)
                    parent["group_absent"] = False
                except ProcessLookupError:
                    parent["group_absent"] = True
                if parent["group_absent"] is False:
                    with suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGKILL)
                    end = min(
                        deadline - 25, time.monotonic() + config["limits"]["termination_seconds"]
                    )
                    while time.monotonic() < end:
                        try:
                            os.killpg(child.pid, 0)
                        except ProcessLookupError:
                            parent["group_absent"] = True
                            break
                        time.sleep(0.01)
                    raise AdmissionError("UNEXPECTED_DESCENDANT")
                parent["status"] = "PASS" if child.returncode == 0 else "PARTIAL"
            finally:
                if child.poll() is None:
                    with suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGKILL)
                    child.wait(timeout=config["limits"]["termination_seconds"])
                parent["worker_exit"] = child.returncode
                parent["process_reaped"] = child.poll() is not None
                try:
                    os.killpg(child.pid, 0)
                    parent["group_absent"] = False
                except ProcessLookupError:
                    parent["group_absent"] = True
                child.stdout.close()
                child.stderr.close()
            _require(
                all(
                    (private / name).stat().st_size <= config["limits"]["stdio_bytes"]
                    for name in ("worker.stdout", "worker.stderr")
                ),
                "STDIO_LIMIT",
            )
    except BaseException as exc:
        parent["error"] = _error_code(exc)
        parent["status"] = "REFUSED_OR_PARTIAL"
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    signal.setitimer(signal.ITIMER_REAL, max(0.001, deadline - time.monotonic()))
    parent["elapsed_before_seal_seconds"] = time.monotonic() - start
    try:
        try:
            _write(private / "parent.json", parent)
            summary = _safe_summary(private, parent)
        except BaseException as exc:
            parent["status"] = "PARTIAL"
            parent["error"] = _error_code(exc)
            summary = {"status": "PARTIAL", "parent": parent, "data_ready": False}
        try:
            _write(public / "summary.json", summary)
        finally:
            sealed = transport.seal_evidence(
                private,
                public,
                ROOT / config["private_recipient"],
                config["limits"],
                min(deadline, time.monotonic() + 25),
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
    parser.add_argument("--deadline", type=float)
    args = parser.parse_args()
    try:
        if args.worker is not None:
            _require(args.deadline is not None, "DEADLINE")
            return _worker(args.worker, args.deadline)
        return execute(args.controls or args.run, controls=args.controls is not None)
    except BaseException as exc:
        print(json.dumps({"status": "FAIL", "error": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
