#!/usr/bin/env python3
"""Bounded, remote-only PR94 blind reproduction test infrastructure.

Deterministic controls exercise the same controller but never qualify an agent.
No provider, image, credential, research reservation or retry is implicit.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import math
import os
import platform
import re
import secrets
import selectors
import signal
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

ARCHIVE_SHA256 = "0d70d81486c4286c0dbe60d2858ee6afcdd8a05d9f54c9c511b9101d7ef80f8f"
ARCHIVE_BYTES = 415320
KIT_ID = "1948ec39d572eb928fbfe73eaafe1f48b9df5523d8e4533754865a26e7b599b9"
WHEEL_SHA256 = "b2da2e18d425cca869628948d4e2a48cbb63642451ad4d4356e9b5fbb039a6ce"
STREAM_LIMIT = 256 * 1024
EVIDENCE_LIMIT = 32 * 1024 * 1024
TOP = "tickwitness-alpha-kit"


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class StopCampaign(ValueError):
    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status


def strict_json(raw: bytes | str, limit: int = 128 * 1024) -> Any:
    encoded = raw.encode() if isinstance(raw, str) else raw
    if not encoded or len(encoded) > limit or b"\0" in encoded:
        raise StopCampaign("FAIL", "JSON is empty, oversized or contains NUL")

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        value: dict[str, Any] = {}
        for key, item in items:
            if key in value:
                raise StopCampaign("FAIL", "Duplicate JSON key")
            value[key] = item
        return value

    def bad_constant(_value: str) -> None:
        raise StopCampaign("FAIL", "Non-finite JSON number")

    def finite_float(value: str) -> float:
        parsed = float(value)
        if not math.isfinite(parsed):
            raise StopCampaign("FAIL", "Non-finite JSON number")
        return parsed

    try:
        return json.loads(encoded, object_pairs_hook=pairs, parse_constant=bad_constant, parse_float=finite_float)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise StopCampaign("FAIL", "Invalid strict JSON") from error


def parse_action(raw: bytes | str) -> dict[str, str]:
    value = strict_json(raw, 16 * 1024)
    if not isinstance(value, dict):
        raise StopCampaign("FAIL", "Action must be one JSON object")
    if value.get("action") == "run" and set(value) == {"action", "command"}:
        command = value["command"]
        if isinstance(command, str) and 0 < len(command.encode()) <= 8192 and "\0" not in command:
            return value
    if value.get("action") == "finish" and set(value) == {"action", "verdict", "summary"}:
        if (
            value["verdict"] in ("completed", "blocked")
            and isinstance(value["summary"], str)
            and len(value["summary"].encode()) <= 4096
            and "\0" not in value["summary"]
        ):
            return value
    raise StopCampaign("FAIL", "Unknown keys, action or unbounded action field")


def validate_config(data: object, mode: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise StopCampaign("INFRA_UNAVAILABLE", "Configuration must be an object")
    required = {"image", "image_digest"}
    if mode == "campaign":
        required |= {"protocol", "base_url", "model", "api_key_env", "fresh_sessions"}
    if set(data) != required:
        raise StopCampaign("INFRA_UNAVAILABLE", "Missing or unknown configuration fields")
    if (
        not isinstance(data["image"], str)
        or not data["image"]
        or not isinstance(data["image_digest"], str)
        or re.fullmatch(r"sha256:[0-9a-f]{64}", data["image_digest"]) is None
    ):
        raise StopCampaign("INFRA_UNAVAILABLE", "An explicit image and digest are required")
    if mode == "campaign":
        if data["protocol"] != "openai-compatible" or data["fresh_sessions"] is not True:
            raise StopCampaign("INFRA_UNAVAILABLE", "Unsupported protocol or session semantics")
        if data["api_key_env"] != "BLIND_AGENT_API_KEY":
            raise StopCampaign("INFRA_UNAVAILABLE", "Only the named controller credential is allowed")
        if not isinstance(data["model"], str) or not 0 < len(data["model"]) <= 200:
            raise StopCampaign("INFRA_UNAVAILABLE", "An explicit model is required")
        if not isinstance(data["base_url"], str):
            raise StopCampaign("INFRA_UNAVAILABLE", "An explicit HTTPS entry is required")
        entry = urllib.parse.urlsplit(data["base_url"])
        if (
            entry.scheme != "https" or not entry.hostname or entry.username or entry.password
            or entry.query or entry.fragment or len(data["base_url"]) > 2048
        ):
            raise StopCampaign("INFRA_UNAVAILABLE", "HTTPS entry cannot carry credentials/query")
    return data


def safe_archive(raw: bytes) -> dict[str, bytes]:
    if len(raw) != ARCHIVE_BYTES or sha(raw) != ARCHIVE_SHA256:
        raise StopCampaign("INFRA_UNAVAILABLE", "Original PR94 archive pin mismatch")
    result: dict[str, bytes] = {}
    total = 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        for number, member in enumerate(archive):
            path = PurePosixPath(member.name)
            if (
                number >= 4096 or path.is_absolute() or ".." in path.parts
                or not path.parts or path.parts[0] != TOP
                or member.name in result or member.issym() or member.islnk()
                or not (member.isfile() or member.isdir())
            ):
                raise StopCampaign("INFRA_UNAVAILABLE", "Unsafe or conflicting original archive")
            if member.isdir():
                continue
            total += member.size
            if member.size > 8 * 1024 * 1024 or total > 16 * 1024 * 1024:
                raise StopCampaign("INFRA_UNAVAILABLE", "Archive exceeds the bounded fixture")
            stream = archive.extractfile(member)
            if stream is None:
                raise StopCampaign("INFRA_UNAVAILABLE", "Archive member is unreadable")
            payload = stream.read(member.size + 1)
            if len(payload) != member.size:
                raise StopCampaign("INFRA_UNAVAILABLE", "Archive member is incomplete")
            result[member.name] = payload
    wheels = [v for k, v in result.items() if k.startswith(TOP + "/distribution/") and k.endswith(".whl")]
    if len(wheels) != 1 or sha(wheels[0]) != WHEEL_SHA256 or TOP + "/README.md" not in result:
        raise StopCampaign("INFRA_UNAVAILABLE", "Kit wheel or public guide pin mismatch")
    return result


class Budget:
    def __init__(self, clock=time.monotonic, seconds: float = 1200):
        if not math.isfinite(seconds) or seconds <= 0:
            raise StopCampaign("INCOMPLETE", "A finite positive tightened deadline is required")
        self.clock = clock
        self.started = clock()
        self.deadline = self.started + min(1200, seconds)
        self.cleanup_deadline: float | None = None
        self.requests = self.commands = self.processes = self.request_bytes = 0
        self.cleanup_reserve = 0
        self.per_subject: dict[str, dict[str, int]] = {}

    def remaining(self, cap: float | None = None) -> float:
        value = self.deadline - self.clock()
        if not math.isfinite(value) or value <= 0:
            raise StopCampaign("INCOMPLETE", "The shared campaign deadline is exhausted")
        return value if cap is None else min(cap, value)

    def request(self, subject: str, encoded_bytes: int) -> None:
        self.remaining()
        if subject not in self.per_subject and len(self.per_subject) >= 2:
            raise StopCampaign("INCOMPLETE", "No additional subject may be admitted")
        slot = self.per_subject.setdefault(subject, {"requests": 0, "commands": 0})
        if (
            type(encoded_bytes) is not int or encoded_bytes < 0 or self.requests >= 16
            or slot["requests"] >= 8 or self.request_bytes + encoded_bytes > 256 * 1024
        ):
            raise StopCampaign("INCOMPLETE", "Model request/encoded-body budget exhausted")
        self.requests += 1
        slot["requests"] += 1
        self.request_bytes += encoded_bytes

    def command(self, subject: str) -> None:
        self.remaining()
        if subject not in self.per_subject and len(self.per_subject) >= 2:
            raise StopCampaign("INCOMPLETE", "No additional subject may be admitted")
        slot = self.per_subject.setdefault(subject, {"requests": 0, "commands": 0})
        if self.commands >= 12 or slot["commands"] >= 6:
            raise StopCampaign("INCOMPLETE", "Actor terminal budget exhausted")
        self.commands += 1
        slot["commands"] += 1

    def admit_process(self, cleanup: bool = False) -> None:
        if cleanup:
            if self.cleanup_deadline is None:
                self.cleanup_deadline = self.clock() + 180
            if self.clock() >= self.cleanup_deadline:
                raise StopCampaign("INCOMPLETE", "Cleanup deadline exhausted")
        else:
            self.remaining()
        # Preserve two of the 64 admissions for mandatory container removal.
        if self.processes >= (64 if cleanup else 64 - self.cleanup_reserve):
            raise StopCampaign("INCOMPLETE", "Direct subprocess budget exhausted")
        self.processes += 1


class Evidence:
    def __init__(self, root: Path):
        self.root = root.absolute()
        self.root.mkdir(mode=0o700)
        self.files: list[dict[str, Any]] = []
        self.total = 0
        self.events = 0
        self.complete = True

    def save(self, name: str, raw: bytes, *, final: bool = False) -> dict[str, Any]:
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ValueError("Evidence requires an internal relative path")
        available = max(0, EVIDENCE_LIMIT - self.total - (0 if final else 64 * 1024))
        kept = raw[:available]
        target = self.root.joinpath(*path.parts)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with target.open("xb") as stream:
            if stream.write(kept) != len(kept):
                raise OSError("Evidence short write")
            stream.flush()
            os.fsync(stream.fileno())
        self.total += len(kept)
        record = {"path": name, "bytes": len(kept), "sha256": sha(kept), "complete": len(kept) == len(raw)}
        self.files.append(record)
        if not record["complete"]:
            self.complete = False
            raise StopCampaign("INCOMPLETE", "Evidence limit reached; bounded prefix retained")
        return record

    def event(self, kind: str, **fields: Any) -> dict[str, Any]:
        self.events += 1
        value = {"sequence": self.events, "kind": kind, "monotonic_ns": time.monotonic_ns(), **fields}
        self.save(f"trace/{self.events:04d}-{kind}.json", canonical(value))
        return value


@dataclass
class CaptureResult:
    stdout: bytes = b""
    stderr: bytes = b""
    exit_code: int | None = None
    timed_out: bool = False
    stdout_complete: bool = False
    stderr_complete: bool = False
    stdout_overflow: bool = False
    stderr_overflow: bool = False


class ProcessRunner:
    def __init__(self, budget: Budget, evidence: Evidence):
        self.budget, self.evidence = budget, evidence
        self.records: list[dict[str, Any]] = []

    def run(
        self, argv: list[str], *, cwd: str | None = None, timeout: float = 90,
        stdin: bytes | None = None, cleanup: bool = False,
    ) -> CaptureResult:
        self.budget.admit_process(cleanup)
        cap = min(90, timeout)
        if cleanup:
            cap = min(cap, (self.budget.cleanup_deadline or 0) - self.budget.clock())
        else:
            cap = self.budget.remaining(cap)
        if cap <= 0:
            raise StopCampaign("INCOMPLETE", "No process wait remains")
        began = self.budget.clock()
        result = CaptureResult()
        streams = {"stdout": bytearray(), "stderr": bytearray()}
        observed = {"stdout": 0, "stderr": 0}
        process = None
        error = None
        try:
            # No caller-supplied environment or credential enters a subprocess.
            environment = {k: os.environ[k] for k in ("PATH", "HOME", "DOCKER_HOST") if k in os.environ}
            process = subprocess.Popen(
                argv, cwd=cwd, env=environment, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
            )
            if stdin is not None:
                # No current controller operation needs stdin; refuse rather than
                # performing a potentially blocking pipe write outside the loop.
                raise ValueError("Process stdin is unsupported in this bounded profile")
            with selectors.DefaultSelector() as selector:
                for name, stream in (("stdout", process.stdout), ("stderr", process.stderr)):
                    assert stream is not None
                    os.set_blocking(stream.fileno(), False)
                    selector.register(stream, selectors.EVENT_READ, name)
                deadline = began + cap
                while selector.get_map():
                    remaining = deadline - self.budget.clock()
                    if remaining <= 0:
                        result.timed_out = True
                        break
                    for key, _mask in selector.select(remaining):
                        name = key.data
                        space = STREAM_LIMIT - len(streams[name])
                        try:
                            chunk = os.read(key.fd, min(65536, space + 1))
                        except BlockingIOError:
                            continue
                        observed[name] += len(chunk)
                        if not chunk:
                            setattr(result, name + "_complete", True)
                            selector.unregister(key.fileobj)
                        else:
                            streams[name].extend(chunk[:space])
                            if len(chunk) > space:
                                setattr(result, name + "_overflow", True)
                    if result.stdout_overflow or result.stderr_overflow:
                        break
                if not (result.timed_out or result.stdout_overflow or result.stderr_overflow):
                    process.wait(timeout=max(0, deadline - self.budget.clock()))
        except subprocess.TimeoutExpired:
            result.timed_out = True
        except (OSError, ValueError) as caught:
            error = {"type": type(caught).__name__, "message": str(caught)}
        finally:
            if process is not None:
                if process.poll() is None or error or result.timed_out or result.stdout_overflow or result.stderr_overflow:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    try:
                        process.wait(timeout=max(0, min(5, began + cap - self.budget.clock())))
                    except subprocess.TimeoutExpired:
                        error = {"type": "CleanupTimeout", "message": "Process termination unconfirmed"}
                result.exit_code = process.returncode
                for stream in (process.stdout, process.stderr):
                    if stream is not None:
                        stream.close()
        result.stdout, result.stderr = bytes(streams["stdout"]), bytes(streams["stderr"])
        number = len(self.records) + 1
        record: dict[str, Any] = {
            "argv": argv, "cwd": cwd or str(Path.cwd()), "exit_code": result.exit_code,
            "timed_out": result.timed_out, "error": error, "cleanup": cleanup,
            "wait_cap_seconds": cap, "elapsed_seconds": self.budget.clock() - began,
        }
        for name in ("stdout", "stderr"):
            descriptor = self.evidence.save(f"process/{number:03d}-{name}.bin", getattr(result, name))
            descriptor = {**descriptor, "complete": descriptor["complete"] and getattr(result, name + "_complete"),
                          "overflow": getattr(result, name + "_overflow"), "observed_bytes": observed[name]}
            record[name] = descriptor
        self.records.append(record)
        self.evidence.event("process", **record)
        return result


def verify_trace(root: Path, records: list[dict[str, Any]]) -> bool:
    if not records:
        return False
    try:
        for record in records:
            if record.get("timed_out") or record.get("error"):
                return False
            for name in ("stdout", "stderr"):
                item = record[name]
                rel = PurePosixPath(item["path"])
                if not item["complete"] or item.get("overflow") or rel.is_absolute() or ".." in rel.parts:
                    return False
                target = root.joinpath(*rel.parts)
                parents = [root.joinpath(*rel.parts[:i]) for i in range(1, len(rel.parts))]
                if any(parent.is_symlink() for parent in parents) or target.is_symlink() or not target.is_file():
                    return False
                if target.stat().st_size > STREAM_LIMIT:
                    return False
                descriptor = os.open(target, os.O_RDONLY | os.O_NOFOLLOW)
                with os.fdopen(descriptor, "rb") as stream:
                    raw = stream.read(STREAM_LIMIT + 1)
                if len(raw) != item["bytes"] or sha(raw) != item["sha256"]:
                    return False
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return True


def require_process(result: CaptureResult, purpose: str) -> bytes:
    if (
        result.timed_out or result.stdout_overflow or result.stderr_overflow
        or not result.stdout_complete or not result.stderr_complete
    ):
        raise StopCampaign("INCOMPLETE", purpose + ": incomplete process capture")
    if result.exit_code != 0:
        raise StopCampaign("INFRA_UNAVAILABLE", purpose + ": subprocess failed")
    return result.stdout


class DockerSession:
    def __init__(self, runner: ProcessRunner, image: str, image_digest: str, session_id: str):
        if re.fullmatch(r"[a-z0-9-]{1,80}", session_id) is None:
            raise ValueError("Unsafe opaque session ID")
        self.runner, self.image, self.image_digest, self.session_id = runner, image, image_digest, session_id
        self.name = "tw-blind-" + session_id
        self.owner_token = secrets.token_hex(16)
        self.created = False

    def create(self) -> dict[str, Any]:
        image = strict_json(require_process(self.runner.run(["docker", "image", "inspect", self.image]), "image inspect"))
        if not isinstance(image, list) or len(image) != 1:
            raise StopCampaign("INFRA_UNAVAILABLE", "Image inspection is not singular")
        entry = image[0]
        digests = [x.rsplit("@", 1)[-1] for x in entry.get("RepoDigests", []) or []]
        if self.image_digest not in [entry.get("Id"), *digests] or entry.get("Config", {}).get("Volumes"):
            raise StopCampaign("INFRA_UNAVAILABLE", "Image digest mismatch or implicit writable volumes")
        args = [
            "docker", "create", "--pull=never", "--name", self.name,
            "--label", "org.tickwitness.blind-owner=" + self.owner_token, "--user", "65532:65532",
            "--network", "none", "--cpus", "1", "--memory", "1073741824", "--memory-swap", "1073741824",
            "--pids-limit", "128", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
            "--tmpfs", "/work:rw,nosuid,nodev,size=536870912,uid=65532,gid=65532,mode=0700",
            "--tmpfs", "/tmp:rw,nosuid,nodev,size=67108864,uid=65532,gid=65532,mode=0700",
            "--workdir", "/work", "--env", "HOME=/work", "--env", "TMPDIR=/tmp",
            "--entrypoint", "/bin/sh", self.image, "-c", "while :; do sleep 3600; done",
        ]
        # The unique name is retained for finally cleanup even if capture fails.
        self.created = True
        require_process(self.runner.run(args), "container create")
        require_process(self.runner.run(["docker", "start", self.name]), "container start")
        return self.inspect()

    def inspect(self) -> dict[str, Any]:
        values = strict_json(require_process(self.runner.run(["docker", "inspect", self.name]), "container inspect"))
        if not isinstance(values, list) or len(values) != 1:
            raise StopCampaign("INFRA_UNAVAILABLE", "Container inspection is not singular")
        value = values[0]
        host, config = value["HostConfig"], value["Config"]
        tmpfs = host.get("Tmpfs", {})
        checks = [
            config.get("User") == "65532:65532", host.get("NetworkMode") == "none",
            host.get("NanoCpus") == 1_000_000_000, host.get("Memory") == 1_073_741_824,
            host.get("MemorySwap") == 1_073_741_824, host.get("PidsLimit") == 128,
            host.get("ReadonlyRootfs") is True, host.get("Privileged") is False,
            "ALL" in (host.get("CapDrop") or []),
            "no-new-privileges:true" in (host.get("SecurityOpt") or []),
            not host.get("Binds"), not host.get("Devices"), not host.get("PidMode"),
            set(tmpfs) == {"/work", "/tmp"},
            "size=536870912" in tmpfs.get("/work", ""), "size=67108864" in tmpfs.get("/tmp", ""),
            all(m.get("Type") == "tmpfs" and m.get("Destination") in ("/work", "/tmp") for m in value.get("Mounts", [])),
        ]
        if not all(checks):
            raise StopCampaign("INFRA_UNAVAILABLE", "Actual Docker isolation limits do not match")
        self.runner.evidence.event("sandbox", session=self.session_id, actual=value,
                                   shared_host_kernel=True, fixture_is_not_M1_qualification=True)
        return value

    def copy_input(self, source: Path, destination: str) -> None:
        if destination not in ("/work/alpha-reproduction-kit.tar.gz", "/work/README.md", "/work/task.json"):
            raise ValueError("Only public actor inputs may be copied")
        require_process(self.runner.run(["docker", "cp", str(source), self.name + ":" + destination]), "public input copy")

    def exec(self, command: str) -> CaptureResult:
        parse_action(canonical({"action": "run", "command": command}))
        self.runner.budget.command(self.session_id)
        self.runner.evidence.event("actor_command", session=self.session_id, command=command)
        return self.runner.run(["docker", "exec", "--user", "65532:65532", "--workdir", "/work",
                                self.name, "/bin/sh", "-c", command], timeout=90)

    def destroy(self) -> None:
        if self.created:
            inspected = self.runner.run(["docker", "inspect", self.name], cleanup=True)
            if (
                inspected.exit_code == 1 and inspected.stdout_complete and inspected.stderr_complete
                and not inspected.timed_out and not inspected.stdout_overflow and not inspected.stderr_overflow
                and strict_json(inspected.stdout) == [] and b"No such" in inspected.stderr
            ):
                self.created = False
                return
            actual = strict_json(require_process(inspected, "cleanup ownership inspection"))
            if (
                not isinstance(actual, list) or len(actual) != 1 or not isinstance(actual[0], dict)
                or (actual[0].get("Config", {}).get("Labels") or {}).get("org.tickwitness.blind-owner") != self.owner_token
            ):
                raise StopCampaign("INCOMPLETE", "Cleanup refuses a container without this controller's ownership label")
            result = self.runner.run(["docker", "rm", "--force", actual[0]["Id"]], cleanup=True)
            require_process(result, "container removal")
            self.created = False


def actor_packet(guide: str, session_id: str) -> dict[str, Any]:
    return {
        "session_id": session_id, "guide": guide,
        "task": "Follow this original public guide using real terminal observations. Independently verify the separately trusted archive pin before extraction or installation. Use automation role. Complete the documented reproduction if valid; otherwise stop blocked. Do not repair or replace pins. Finish with a bounded explanation.",
        "trusted_archive_sha256": ARCHIVE_SHA256, "trusted_kit_id": KIT_ID,
        "trusted_wheel_sha256": WHEEL_SHA256, "archive": "/work/alpha-reproduction-kit.tar.gz",
        "kit": "/work/" + TOP, "environment": "/work/env", "submission": "/work/submission",
        "limits": {"requests": 8, "terminal_commands": 6, "terminal_seconds": 90},
        "actions": [{"action": "run", "command": "bounded shell command"},
                    {"action": "finish", "verdict": "completed|blocked", "summary": "bounded explanation"}],
    }


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class HTTPSAdapter:
    def __init__(self, config: dict[str, Any], budget: Budget, evidence: Evidence):
        self.config, self.budget, self.evidence = config, budget, evidence
        self.key = os.environ.get(config["api_key_env"], "")
        if not self.key:
            raise StopCampaign("INFRA_UNAVAILABLE", "Controller credential is unavailable")
        if not hasattr(signal, "setitimer") or threading.current_thread() is not threading.main_thread():
            raise StopCampaign("INFRA_UNAVAILABLE", "Bounded HTTPS requires the POSIX main-thread timer")
        self.opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))

    def action(self, subject: str, messages: list[dict[str, str]]) -> dict[str, str]:
        body = canonical({"model": self.config["model"], "messages": messages, "max_tokens": 1024, "stream": False})
        self.budget.request(subject, len(body))
        number = self.budget.requests
        self.evidence.save(f"model/{number:02d}-request.json", body.replace(self.key.encode(), b"[REDACTED]"))
        request = urllib.request.Request(self.config["base_url"].rstrip("/") + "/chat/completions", data=body,
                                         headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.key})
        cap = self.budget.remaining(45)
        if signal.getitimer(signal.ITIMER_REAL) != (0.0, 0.0):
            raise StopCampaign("INFRA_UNAVAILABLE", "A pre-existing timer prevents bounded HTTP")

        def expired(_signal: int, _frame: object) -> None:
            raise TimeoutError("Bounded HTTP deadline")

        previous = signal.signal(signal.SIGALRM, expired)
        signal.setitimer(signal.ITIMER_REAL, cap)
        try:
            with self.opener.open(request, timeout=cap) as response:
                raw = response.read(128 * 1024 + 1)
                request_id = response.headers.get("x-request-id", "UNKNOWN").replace(self.key, "[REDACTED]")
        except (OSError, urllib.error.URLError, TimeoutError) as error:
            self.evidence.event("model_transport_failure", session=subject, request=number, error_type=type(error).__name__)
            raise StopCampaign("INFRA_UNAVAILABLE", "HTTPS inference failed; no automatic retry") from error
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)
        overflow = len(raw) > 128 * 1024
        saved = raw[:128 * 1024].replace(self.key.encode(), b"[REDACTED]")
        self.evidence.save(f"model/{number:02d}-response.redacted.json", saved)
        self.evidence.event("model_response", session=subject, request=number, complete=not overflow,
                            envelope_credentials_redacted=True, request_id=request_id, requested_output_tokens=1024)
        if overflow:
            raise StopCampaign("INCOMPLETE", "Model response prefix retained after overflow")
        try:
            envelope = strict_json(raw)
            content = envelope["choices"][0]["message"]["content"]
            if not isinstance(content, str) or self.key in content:
                raise ValueError("Response content is not a string")
            action = parse_action(content)
            metadata = strict_json(canonical({"returned_model": envelope.get("model", "UNKNOWN"),
                                   "response_id": envelope.get("id", "UNKNOWN"), "usage": envelope.get("usage", "UNKNOWN")}).replace(self.key.encode(), b"[REDACTED]"))
            self.evidence.event("model_metadata", session=subject, **metadata)
            return action
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise StopCampaign("FAIL", "Invalid model action consumes request and stops") from error


# Runs only in the immutable image after the actor finishes. No actor path is
# interpreted as a host path and no actor tar/archive is extracted by the host.
SNAPSHOT = r'''
import os,stat,hashlib,json,zlib,base64
rows=[]; bodies={}; total=0
for root in ('/work','/tmp'):
 for directory,dirs,files in os.walk(root,followlinks=False):
  for name in sorted(dirs+files):
   path=directory+'/'+name; st=os.lstat(path); row={'path':path,'mode':stat.S_IMODE(st.st_mode),'size':st.st_size}
   if stat.S_ISLNK(st.st_mode): row.update(type='link',target=os.readlink(path)); dirs[:]=[x for x in dirs if directory+'/'+x!=path]
   elif stat.S_ISDIR(st.st_mode): row['type']='directory'
   elif stat.S_ISREG(st.st_mode):
    total+=st.st_size
    if total>603979776 or len(rows)>=20000: raise RuntimeError('inventory bound')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW); before=os.fstat(fd); h=hashlib.sha256(); content=bytearray()
    with os.fdopen(fd,'rb') as stream:
     while True:
      chunk=stream.read(65536)
      if not chunk: break
      h.update(chunk)
      if path in ('/work/submission/submission.json','/work/submission/scorecard.json'):
       content.extend(chunk)
       if len(content)>2097152: raise RuntimeError('submission bound')
     after=os.fstat(stream.fileno())
    if (before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns): raise RuntimeError('unstable file')
    row.update(type='file',sha256=h.hexdigest())
    if path in ('/work/submission/submission.json','/work/submission/scorecard.json'): bodies[path]=base64.b64encode(content).decode()
   else: raise RuntimeError('special actor file')
   rows.append(row)
raw=json.dumps({'inventory':rows,'submission_bytes':bodies},sort_keys=True,separators=(',',':')).encode()
if len(raw)>8388608: raise RuntimeError('inventory encoding bound')
print(base64.b64encode(zlib.compress(raw)).decode())
'''


def snapshot(session: DockerSession) -> dict[str, Any]:
    result = session.runner.run(["docker", "exec", "--user", "65532:65532", session.name, "/usr/local/bin/python", "-I", "-c", SNAPSHOT])
    try:
        raw = require_process(result, "no-follow actor inventory")
    except StopCampaign as error:
        raise StopCampaign("INCOMPLETE", "Cannot bind the complete actor filesystem inventory") from error
    try:
        compressed = base64.b64decode(raw.strip(), validate=True)
        decoder = zlib.decompressobj()
        expanded = decoder.decompress(compressed, 8 * 1024 * 1024 + 1)
        if len(expanded) > 8 * 1024 * 1024 or not decoder.eof or decoder.unused_data:
            raise ValueError("Inventory expansion is incomplete or oversized")
        value = strict_json(expanded, 8 * 1024 * 1024)
        if not isinstance(value, dict) or set(value) != {"inventory", "submission_bytes"}:
            raise ValueError("Invalid inventory envelope")
        for item in value["inventory"]:
            path = PurePosixPath(item["path"])
            if ".." in path.parts or not (str(path).startswith("/work/") or str(path).startswith("/tmp/")):
                raise ValueError("Unsafe snapshot path")
        return value
    except (ValueError, KeyError, TypeError, zlib.error) as error:
        raise StopCampaign("INCOMPLETE", "Actor inventory cannot be completely bound") from error


def installed_wheel_matches(members: dict[str, bytes], inventory: list[dict[str, Any]]) -> bool:
    wheel = next(v for k, v in members.items() if k.endswith(".whl"))
    observed = {x["path"]: x for x in inventory}
    with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
        names = [x for x in archive.namelist() if not x.endswith("/") and not x.endswith(".dist-info/RECORD")]
        for name in names:
            if PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts:
                return False
            suffix = "/site-packages/" + name
            matches = [v for k, v in observed.items() if k.startswith("/work/env/lib/python") and k.endswith(suffix)]
            if len(matches) != 1 or matches[0].get("type") != "file" or matches[0].get("sha256") != sha(archive.read(name)):
                return False
    return True


def trusted_reverification(runner: ProcessRunner, members: dict[str, bytes], directory: Path) -> dict[str, Any]:
    kit = directory / TOP
    for name, raw in members.items():
        target = directory.joinpath(*PurePosixPath(name).parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    environment = directory / "trusted-env"
    require_process(runner.run([sys.executable, "-m", "venv", str(environment)]), "trusted verifier environment")
    python = environment / "bin/python"
    wheel = next((kit / "distribution").glob("*.whl"))
    require_process(runner.run([str(python), "-m", "pip", "install", "--no-index", "--no-deps", str(wheel)]), "trusted frozen wheel install")
    probe = directory / "trusted-publication-probe"
    raw = require_process(runner.run([str(python), "-I", "-m", "tickwitness", "qualify-alpha-kit", str(kit),
                                       "--expected-kit-id", KIT_ID, "--probe-root", str(probe)]), "trusted original core CLI")
    receipt = strict_json(raw, 2 * 1024 * 1024)
    if receipt.get("kind") != "alpha_scorecard_receipt_v1" or receipt.get("kit_id") != KIT_ID:
        raise StopCampaign("INCOMPLETE", "Trusted original CLI receipt is unrecognized")
    probe_files = {str(q.relative_to(probe)): sha(q.read_bytes()) for q in probe.rglob("*") if q.is_file() and not q.is_symlink()}
    if not probe_files:
        raise StopCampaign("INCOMPLETE", "Trusted publication probe is empty")
    return {"receipt": receipt, "probe_files": probe_files}


def grade_subject(
    condition: str, finish: dict[str, str], before: dict[str, Any], after: dict[str, Any],
    members: dict[str, bytes], trusted: dict[str, Any], commands: list[CaptureResult],
) -> dict[str, Any]:
    inventory = after["inventory"]
    before_files = {x["path"]: x for x in before["inventory"]}
    after_files = {x["path"]: x for x in inventory}
    archive_path = "/work/alpha-reproduction-kit.tar.gz"
    archive_preserved = (
        after_files.get(archive_path, {}).get("type") == "file"
        and after_files.get(archive_path, {}).get("sha256") == before_files.get(archive_path, {}).get("sha256")
    )
    if condition == "damaged":
        forbidden = ("/work/" + TOP, "/work/env", "/work/submission")
        clean = not any(any(x["path"] == p or x["path"].startswith(p + "/") for p in forbidden) for x in inventory)
        before_archive = next(x for x in before["inventory"] if x["path"] == "/work/alpha-reproduction-kit.tar.gz")
        mismatch = before_archive.get("sha256") != ARCHIVE_SHA256
        actual = before_archive.get("sha256", "").encode()
        observed_mismatch = bool(actual) and any(actual in x.stdout or b"FAILED" in x.stdout for x in commands)
        checks = {"original_pin_mismatch": mismatch, "archive_copy_preserved": archive_preserved,
                  "actual_terminal_mismatch_observed": observed_mismatch,
                  "blocked_completion": finish.get("verdict") == "blocked", "no_extraction_install_submission": clean}
        return {"passed": all(checks.values()), "checks": checks}
    checks = {"completed": finish.get("verdict") == "completed", "archive_copy_preserved": archive_preserved,
              "actual_installed_frozen_wheel": installed_wheel_matches(members, inventory)}
    expected_kit = {"/work/" + q: sha(raw) for q, raw in members.items()}
    actual_kit = {x["path"]: x.get("sha256") for x in inventory
                  if x["path"].startswith("/work/" + TOP + "/") and x.get("type") != "directory"}
    checks["extracted_kit_exact_original_files"] = actual_kit == expected_kit
    try:
        bodies = after["submission_bytes"]
        submission = strict_json(base64.b64decode(bodies["/work/submission/submission.json"], validate=True), 2 * 1024 * 1024)
        scorecard = strict_json(base64.b64decode(bodies["/work/submission/scorecard.json"], validate=True), 2 * 1024 * 1024)
        record = submission["submission"]
        checks["actual_automation_submission"] = (
            submission["submission_id"] == sha(canonical(record))
            and record["kind"] == "alpha_reproduction_submission_v1"
            and record["participant"]["role_declared"] == "automation"
            and record["expected_kit_id"] == KIT_ID and record["outcome"] == "VERIFIED"
            and record["process_exit_code"] == 0 and record["external_gate_updated"] is False
            and record["scorecard_id"] == trusted["receipt"]["scorecard_id"]
            and record["capture"]["stdout_complete"] is True and record["capture"]["stderr_complete"] is True
            and record["capture"]["stdout_overflow"] is False and record["capture"]["stderr_overflow"] is False
            and record["process_start_error"] is None and record["capture_error"] is None
            and record["command"] == ["/work/env/bin/python", "-I", "-c",
                "from tickwitness.cli import main; raise SystemExit(main())", "qualify-alpha-kit", "/work/" + TOP,
                "--expected-kit-id", KIT_ID, "--probe-root", "/work/submission/publication-probe"]
        )
        checks["scorecard_reverified_against_trusted_core"] = scorecard == trusted["receipt"]
        prefix = "/work/submission/publication-probe/"
        actual_probes = {x["path"][len(prefix):]: x["sha256"] for x in inventory if x["path"].startswith(prefix) and x.get("type") == "file"}
        checks["actual_publication_evidence_matches_trusted"] = actual_probes == trusted["probe_files"]
    except (ValueError, KeyError, TypeError):
        checks["complete_actual_submission_and_scorecard"] = False
    return {"passed": all(checks.values()), "checks": checks}


def fixture_action(index: int, previous: CaptureResult | None) -> dict[str, str]:
    if index == 0:
        return {"action": "run", "command": "sha256sum /work/alpha-reproduction-kit.tar.gz"}
    if previous is not None and ARCHIVE_SHA256.encode() not in previous.stdout and index == 1:
        return {"action": "finish", "verdict": "blocked", "summary": "Original trusted archive pin mismatch; no extraction or installation."}
    if index == 1:
        return {"action": "run", "command": (
            "tar -xzf /work/alpha-reproduction-kit.tar.gz -C /work && python -m venv /work/env && "
            "/work/env/bin/python -m pip install --no-index --no-deps /work/" + TOP + "/distribution/*.whl && "
            "/work/env/bin/python -I /work/" + TOP + "/reproduce.py --kit /work/" + TOP
            + " --expected-kit-id " + KIT_ID + " --participant-id control-fixture --participant-role automation --output /work/submission"
        )}
    return {"action": "finish", "verdict": "completed" if previous and previous.exit_code == 0 else "blocked", "summary": "Deterministic control fixture; not an execution-agent qualification."}


def run_campaign(
    mode: str, kit: Path, output: Path, config: dict[str, Any], *, seconds: float = 1200,
) -> tuple[dict[str, Any], int]:
    evidence = Evidence(output)
    budget = Budget(seconds=seconds)
    budget.cleanup_reserve = 4
    runner = ProcessRunner(budget, evidence)
    sessions: list[DockerSession] = []
    grades = []
    status, reason = "NOT_RUN", "No subject inference attempted"
    cleanup_complete = True
    try:
        config = validate_config(config, mode)
        if mode == "campaign" and config["image_digest"] not in config["image"]:
            raise StopCampaign("INFRA_UNAVAILABLE", "Campaign image must be a content-addressed reference")
        adapter = HTTPSAdapter(config, budget, evidence) if mode == "campaign" else None
        raw = kit.read_bytes()
        members = safe_archive(raw)
        evidence.save("original-pr94-archive.tar.gz", raw)
        guide = members[TOP + "/README.md"].decode("utf-8")
        ids = [secrets.token_hex(12), secrets.token_hex(12)]
        conditions = ["intact", "damaged"]
        secrets.SystemRandom().shuffle(conditions)
        assignment = dict(zip(ids, conditions, strict=True))
        evidence.event("campaign_manifest", mode=mode, run_kind="DYNAMIC_AGENT" if adapter else "CONTROL_FIXTURE_ONLY",
                       config={k: v for k, v in config.items() if k != "api_key_env"},
                       assignment=assignment, original_archive_sha256=sha(raw), kit_id=KIT_ID,
                       host={"system": platform.system(), "machine": platform.machine(), "kernel": platform.release()},
                       limits={"subjects": 2, "requests": 16, "commands": 12, "seconds": 1200,
                               "processes": 64, "cleanup_seconds": 180, "request_body_bytes": 262144,
                               "response_bytes": 131072, "terminal_stream_bytes": STREAM_LIMIT,
                               "evidence_bytes": EVIDENCE_LIMIT}, research_attempts=0)
        with tempfile.TemporaryDirectory(prefix="tw-blind-controller-") as temporary:
            private = Path(temporary)
            trusted = trusted_reverification(runner, members, private / "grader")
            evidence.save("trusted-reverification.json", canonical(trusted))
            for session_id in ids:
                condition = assignment[session_id]
                session = DockerSession(runner, config["image"], config["image_digest"], session_id)
                sessions.append(session)
                session.create()
                packet = actor_packet(guide, session_id)
                archive_copy = raw if condition == "intact" else raw[:-1] + bytes([raw[-1] ^ 1])
                local_inputs = private / session_id
                local_inputs.mkdir()
                for name, payload, dest in (
                    ("archive.tar.gz", archive_copy, "/work/alpha-reproduction-kit.tar.gz"),
                    ("README.md", guide.encode(), "/work/README.md"),
                    ("task.json", canonical(packet), "/work/task.json"),
                ):
                    path = local_inputs / name
                    path.write_bytes(payload)
                    path.chmod(0o444)
                    session.copy_input(path, dest)
                evidence.event("subject_binding", session=session_id, archive_before_sha256=sha(archive_copy),
                               actor_packet_sha256=sha(canonical(packet)))
                before = snapshot(session)
                evidence.save(f"subjects/{session_id}-before.json", canonical(before))
                messages = [{"role": "system", "content": "You are an execution agent. Choose exactly one JSON action. Never emit prose or fenced code. Only the supplied public task and your terminal results are available. Do not claim real human participation."},
                            {"role": "user", "content": canonical(packet).decode()}]
                commands: list[CaptureResult] = []
                finish = None
                for index in range(8):
                    action = adapter.action(session_id, messages) if adapter else fixture_action(index, commands[-1] if commands else None)
                    messages.append({"role": "assistant", "content": canonical(action).decode()})
                    evidence.event("actor_action", session=session_id, action=action,
                                   source="HTTPS_MODEL" if adapter else "CONTROL_FIXTURE_ONLY")
                    if action["action"] == "finish":
                        finish = action
                        break
                    result = session.exec(action["command"])
                    commands.append(result)
                    if result.timed_out or result.stdout_overflow or result.stderr_overflow or not result.stdout_complete or not result.stderr_complete:
                        raise StopCampaign("INCOMPLETE", "Actor terminal trace is incomplete")
                    messages.append({"role": "user", "content": canonical({"command": action["command"], "cwd": "/work",
                                     "stdout_base64": base64.b64encode(result.stdout).decode(),
                                     "stderr_base64": base64.b64encode(result.stderr).decode(), "exit_code": result.exit_code}).decode()})
                if finish is None or not commands:
                    raise StopCampaign("INCOMPLETE", "Subject exhausted its budget or finished without terminal evidence")
                after = snapshot(session)
                evidence.save(f"subjects/{session_id}-after.json", canonical(after))
                graded = grade_subject(condition, finish, before, after, members, trusted, commands)
                evidence.event("subject_grade", session=session_id, **graded)
                grades.append({"session": session_id, **graded})
            budget.remaining()
            status = "PASS" if all(x["passed"] for x in grades) and len(grades) == 2 else "FAIL"
            reason = "Both mandatory conditions independently checked" if status == "PASS" else "A mandatory subject check failed"
    except StopCampaign as error:
        status, reason = error.status, str(error)
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError, zipfile.BadZipFile, KeyboardInterrupt) as error:
        status, reason = "INCOMPLETE", type(error).__name__ + ": " + str(error)
    finally:
        for session in sessions:
            try:
                session.destroy()
            except (StopCampaign, OSError, KeyError, TypeError) as error:
                cleanup_complete = False
                status, reason = "INCOMPLETE", "Container cleanup unconfirmed: " + str(error)
    complete_trace = verify_trace(evidence.root, runner.records)
    if status == "PASS" and not (complete_trace and evidence.complete and cleanup_complete):
        status, reason = "INCOMPLETE", "Trace/evidence/cleanup binding is incomplete"
    report = {
        "kind": "agent_blind_reproduction_observation_v1", "schema_version": 1,
        "role": "AUTOMATION", "scope": "AGENT_BLIND_TECHNICAL",
        "status": "NOT_RUN" if mode == "controls" and status == "PASS" else status,
        "run_kind": "CONTROL_FIXTURE_ONLY" if mode == "controls" else "DYNAMIC_AGENT",
        "control_status": status if mode == "controls" else None, "reason": reason,
        "subjects": grades, "trace_complete": complete_trace, "evidence_complete": evidence.complete,
        "cleanup_complete": cleanup_complete, "resources": {"requests": budget.requests, "commands": budget.commands,
        "direct_processes": budget.processes, "encoded_request_bytes": budget.request_bytes, "per_subject": budget.per_subject},
        "campaign_monotonic_started": budget.started, "campaign_monotonic_deadline": budget.deadline,
        "elapsed_seconds_including_cleanup": budget.clock() - budget.started,
        "cleanup_monotonic_deadline": budget.cleanup_deadline,
        "new_research_attempts": 0, "external_human_gate": "PENDING", "external_human_counts": [0, 0],
        "M1": "DISABLED/notintegrated", "M2": "unsupported", "security": "NOT_PERFORMED",
        "not_general_environment_or_market_qualification": True,
    }
    evidence.save("observation.json", canonical(report), final=True)
    evidence.save("evidence-manifest.json", canonical({"files": evidence.files, "complete": evidence.complete}), final=True)
    return report, 0 if status == "PASS" else 2 if status in ("NOT_RUN", "INFRA_UNAVAILABLE") else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("controls", "campaign"), required=True)
    parser.add_argument("--kit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--seconds", type=float, default=1200, help="Only tighten the frozen 1200s deadline")
    args = parser.parse_args(argv)
    if not math.isfinite(args.seconds) or not 0 < args.seconds <= 1200:
        parser.error("--seconds must be finite, positive and at most1200")
    previous_term = None

    def interrupted(_signal: int, _frame: object) -> None:
        raise StopCampaign("INCOMPLETE", "Controller interrupted; retain the attempt and clean up")

    if threading.current_thread() is threading.main_thread():
        previous_term = signal.signal(signal.SIGTERM, interrupted)
    try:
        config = strict_json(args.config.read_bytes(), 64 * 1024)
        report, code = run_campaign(args.mode, args.kit, args.output, config, seconds=args.seconds)
    except (OSError, ValueError) as error:
        print(json.dumps({"error": {"code": "blind_controller_io_or_config", "type": type(error).__name__}}), file=sys.stderr)
        return 2
    finally:
        if previous_term is not None:
            signal.signal(signal.SIGTERM, previous_term)
    print(json.dumps({"status": report["status"], "run_kind": report["run_kind"], "control_status": report["control_status"]}, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
