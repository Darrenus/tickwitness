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
import shlex
import signal
import ssl
import stat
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
from contextlib import suppress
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


def execution_hold_report() -> dict[str, Any]:
    """Refuse an invocation without creating a campaign or inspecting its inputs."""
    return {
        "kind": "agent_blind_execution_hold_v1",
        "schema_version": 1,
        "status": "NOT_RUN",
        "run_kind": "PREFLIGHT_REFUSAL",
        "reason_code": "blind_campaign_paused",
        "invocation_admitted": False,
        "original_campaign_run": 47166999241,
        "original_campaign_attempt": 1,
        "original_campaign_status": "FAIL",
    }


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class StopCampaign(ValueError):
    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status


class ModelValidationError(StopCampaign):
    """Closed diagnostics; no provider text or exception document is retained."""

    def __init__(
        self,
        stage: str,
        code: str,
        location: dict[str, int | str] | None = None,
        *,
        status: str = "FAIL",
    ):
        super().__init__(status, f"Model validation rejected at {stage}: {code}")
        self.stage, self.code, self.location = stage, code, location


def strict_json(raw: bytes | str, limit: int = 128 * 1024) -> Any:
    try:
        encoded = raw.encode() if isinstance(raw, str) else raw
    except UnicodeError:
        raise ModelValidationError("json", "json_encoding") from None
    if not encoded:
        raise ModelValidationError("json", "json_empty")
    if len(encoded) > limit:
        raise ModelValidationError("json", "json_too_large")
    if b"\0" in encoded:
        raise ModelValidationError("json", "json_nul")

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        value: dict[str, Any] = {}
        for key, item in items:
            if key in value:
                raise ModelValidationError("json", "json_duplicate_key")
            value[key] = item
        return value

    def bad_constant(_value: str) -> None:
        raise ModelValidationError("json", "json_nonfinite")

    def finite_float(value: str) -> float:
        parsed = float(value)
        if not math.isfinite(parsed):
            raise ModelValidationError("json", "json_nonfinite")
        return parsed

    try:
        encoded.decode("utf-8")
        value = json.loads(
            encoded, object_pairs_hook=pairs, parse_constant=bad_constant, parse_float=finite_float
        )
        pending = [value]
        while pending:
            item = pending.pop()
            if isinstance(item, str):
                item.encode("utf-8")
            elif isinstance(item, dict):
                pending.extend(item)
                pending.extend(item.values())
            elif isinstance(item, list):
                pending.extend(item)
        return value
    except ModelValidationError:
        raise
    except json.JSONDecodeError as error:
        raise ModelValidationError(
            "json",
            "json_syntax",
            {
                "character_offset": error.pos,
                "line": error.lineno,
                "column": error.colno,
            },
        ) from None
    except UnicodeError:
        raise ModelValidationError("json", "json_encoding") from None
    except RecursionError:
        raise ModelValidationError("json", "json_nesting") from None
    except ValueError:
        raise ModelValidationError("json", "json_number") from None


def scoped_json(raw: bytes | str, scope: str, limit: int = 128 * 1024) -> Any:
    try:
        return strict_json(raw, limit)
    except ModelValidationError as error:
        location = {"scope": scope, **error.location} if error.location is not None else None
        raise ModelValidationError(scope, error.code, location) from None


def parse_action(raw: bytes | str) -> dict[str, str]:
    return validate_action(scoped_json(raw, "action_json", 16 * 1024))


def validate_action(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ModelValidationError("action_schema", "action_object_required")
    if "action" not in value:
        raise ModelValidationError("action_schema", "action_missing_fields")
    if not isinstance(value.get("action"), str):
        raise ModelValidationError("action_schema", "action_type")
    kind = value["action"]
    if kind not in ("run", "finish"):
        raise ModelValidationError("action_schema", "action_unknown")
    required = {"action", "command"} if kind == "run" else {"action", "verdict", "summary"}
    if required - value.keys():
        raise ModelValidationError("action_schema", "action_missing_fields")
    if value.keys() - required:
        raise ModelValidationError("action_schema", "action_unknown_fields")
    field, maximum = ("command", 8192) if kind == "run" else ("summary", 4096)
    text = value[field]
    if not isinstance(text, str):
        raise ModelValidationError("action_schema", f"{field}_type")
    try:
        length = len(text.encode())
    except UnicodeError:
        raise ModelValidationError("action_schema", f"{field}_encoding") from None
    if kind == "run" and not length:
        raise ModelValidationError("action_schema", "command_empty")
    if length > maximum:
        raise ModelValidationError("action_schema", f"{field}_length")
    if "\0" in text:
        raise ModelValidationError("action_schema", f"{field}_nul")
    if kind == "finish":
        if not isinstance(value["verdict"], str):
            raise ModelValidationError("action_schema", "verdict_type")
        if value["verdict"] not in ("completed", "blocked"):
            raise ModelValidationError("action_schema", "verdict_value")
    return value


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
            raise StopCampaign(
                "INFRA_UNAVAILABLE", "Only the named controller credential is allowed"
            )
        if not isinstance(data["model"], str) or not 0 < len(data["model"]) <= 200:
            raise StopCampaign("INFRA_UNAVAILABLE", "An explicit model is required")
        if not isinstance(data["base_url"], str):
            raise StopCampaign("INFRA_UNAVAILABLE", "An explicit HTTPS entry is required")
        entry = urllib.parse.urlsplit(data["base_url"])
        if (
            entry.scheme != "https"
            or not entry.hostname
            or entry.username
            or entry.password
            or entry.query
            or entry.fragment
            or len(data["base_url"]) > 2048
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
                number >= 4096
                or path.is_absolute()
                or ".." in path.parts
                or not path.parts
                or path.parts[0] != TOP
                or member.name in result
                or member.issym()
                or member.islnk()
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
    wheels = [
        v for k, v in result.items() if k.startswith(TOP + "/distribution/") and k.endswith(".whl")
    ]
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
            type(encoded_bytes) is not int
            or encoded_bytes < 0
            or self.requests >= 16
            or slot["requests"] >= 8
            or self.request_bytes + encoded_bytes > 256 * 1024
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
        # The campaign reserves four of 64 slots for ownership checks/removal.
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
        record = {
            "path": name,
            "bytes": len(kept),
            "sha256": sha(kept),
            "complete": len(kept) == len(raw),
        }
        self.files.append(record)
        if not record["complete"]:
            self.complete = False
            raise StopCampaign("INCOMPLETE", "Evidence limit reached; bounded prefix retained")
        return record

    def event(self, kind: str, *, final: bool = False, **fields: Any) -> dict[str, Any]:
        self.events += 1
        value = {
            "sequence": self.events,
            "kind": kind,
            "monotonic_ns": time.monotonic_ns(),
            **fields,
        }
        self.save(f"trace/{self.events:04d}-{kind}.json", canonical(value), final=final)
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
    command: str | None = None


class ProcessRunner:
    def __init__(self, budget: Budget, evidence: Evidence):
        self.budget, self.evidence = budget, evidence
        self.records: list[dict[str, Any]] = []
        self.serial = 0

    def run(
        self,
        argv: list[str],
        *,
        cwd: str | None = None,
        timeout: float = 90,
        stdin: bytes | None = None,
        cleanup: bool = False,
    ) -> CaptureResult:
        self.budget.admit_process(cleanup)
        self.serial += 1
        number = self.serial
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
            environment = {
                k: os.environ[k] for k in ("PATH", "HOME", "DOCKER_HOST") if k in os.environ
            }
            process = subprocess.Popen(
                argv,
                cwd=cwd,
                env=environment,
                stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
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
        except (OSError, ValueError, KeyboardInterrupt) as caught:
            error = {"type": type(caught).__name__, "message": str(caught)}
        finally:
            if process is not None:
                if (
                    process.poll() is None
                    or error
                    or result.timed_out
                    or result.stdout_overflow
                    or result.stderr_overflow
                ):
                    with suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
                    try:
                        process.wait(timeout=max(0, min(5, began + cap - self.budget.clock())))
                    except subprocess.TimeoutExpired:
                        error = {
                            "type": "CleanupTimeout",
                            "message": "Process termination unconfirmed",
                        }
                result.exit_code = process.returncode
                for stream in (process.stdout, process.stderr):
                    if stream is not None:
                        stream.close()
        result.stdout, result.stderr = bytes(streams["stdout"]), bytes(streams["stderr"])
        record: dict[str, Any] = {
            "argv": argv,
            "cwd": cwd or str(Path.cwd()),
            "exit_code": result.exit_code,
            "signal": (
                -result.exit_code if result.exit_code is not None and result.exit_code < 0 else None
            ),
            "timed_out": result.timed_out,
            "error": error,
            "cleanup": cleanup,
            "wait_cap_seconds": cap,
            "elapsed_seconds": self.budget.clock() - began,
        }
        for name in ("stdout", "stderr"):
            filename = f"process/{number:03d}-{name}.bin"
            try:
                descriptor = self.evidence.save(filename, getattr(result, name), final=cleanup)
            except (OSError, StopCampaign) as persist_error:
                self.evidence.complete = False
                record["persist_error"] = type(persist_error).__name__
                record[name] = {
                    "path": filename,
                    "bytes": len(getattr(result, name)),
                    "sha256": sha(getattr(result, name)),
                    "complete": False,
                    "persisted": False,
                    "overflow": getattr(result, name + "_overflow"),
                }
                if cleanup:
                    # Failed evidence storage must not prevent ownership checks
                    # and removal. This attempt can never receive PASS.
                    continue
                self.records.append(record)
                raise
            descriptor = {
                **descriptor,
                "complete": descriptor["complete"] and getattr(result, name + "_complete"),
                "overflow": getattr(result, name + "_overflow"),
                "observed_bytes": observed[name],
            }
            record[name] = descriptor
        self.records.append(record)
        try:
            self.evidence.event("process", final=cleanup, **record)
        except (OSError, StopCampaign) as persist_error:
            self.evidence.complete = False
            record["persist_error"] = type(persist_error).__name__
            if not cleanup:
                raise
        return result


def verify_trace(root: Path, records: list[dict[str, Any]]) -> bool:
    if not records:
        return False
    try:
        for record in records:
            if record.get("timed_out") or record.get("error") or record.get("persist_error"):
                return False
            for name in ("stdout", "stderr"):
                item = record[name]
                rel = PurePosixPath(item["path"])
                if (
                    not item["complete"]
                    or item.get("overflow")
                    or rel.is_absolute()
                    or ".." in rel.parts
                ):
                    return False
                target = root.joinpath(*rel.parts)
                parents = [root.joinpath(*rel.parts[:i]) for i in range(1, len(rel.parts))]
                if (
                    any(parent.is_symlink() for parent in parents)
                    or target.is_symlink()
                    or not target.is_file()
                ):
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
        result.timed_out
        or result.stdout_overflow
        or result.stderr_overflow
        or not result.stdout_complete
        or not result.stderr_complete
    ):
        raise StopCampaign("INCOMPLETE", purpose + ": incomplete process capture")
    if result.exit_code != 0:
        raise StopCampaign("INFRA_UNAVAILABLE", purpose + ": subprocess failed")
    return result.stdout


RUNTIME_PROBE = r"""
import json,os,socket
def read(path):
 with open(path,encoding='ascii') as stream:
  return stream.read(16384).strip()
status={}
for line in read('/proc/self/status').splitlines():
 key,sep,value=line.partition(':')
 if sep: status[key]=value.strip()
root_options=None
for line in read('/proc/mounts').splitlines():
 fields=line.split()
 if len(fields)>3 and fields[1]=='/': root_options=fields[3].split(',')
print(json.dumps({
 'cgroup_v2':os.path.isfile('/sys/fs/cgroup/cgroup.controllers'),
 'cpu_max':read('/sys/fs/cgroup/cpu.max'),
 'memory_max':read('/sys/fs/cgroup/memory.max'),
 'memory_swap_max':read('/sys/fs/cgroup/memory.swap.max'),
 'pids_max':read('/sys/fs/cgroup/pids.max'),
 'euid':os.geteuid(),
 'cap_eff':status.get('CapEff'),
 'cap_prm':status.get('CapPrm'),
 'cap_bnd':status.get('CapBnd'),
 'cap_amb':status.get('CapAmb'),
 'no_new_privs':status.get('NoNewPrivs'),
 'root_mount_options':root_options,
 'network_interfaces':[name for _,name in socket.if_nameindex()]
},sort_keys=True))
"""


PUBLIC_INPUT_WRITER = r"""
import base64,hashlib,json,os,re,sys
limits={
 '/work/alpha-reproduction-kit.tar.gz':415320,
 '/work/README.md':131072,
 '/work/task.json':131072,
}
path,expected_hash,declared_size=sys.argv[1:4]
if path not in limits or re.fullmatch('[0-9a-f]{64}',expected_hash) is None:
 raise ValueError('unsupported public input')
size=int(declared_size)
if not 0<=size<=limits[path]: raise ValueError('public input size bound')
if path.endswith('.tar.gz') and size!=415320: raise ValueError('archive size differs')
chunks=sys.argv[4:]
if any(len(chunk)>60000 for chunk in chunks): raise ValueError('argument chunk bound')
encoded=''.join(chunks)
if len(encoded)>4*((limits[path]+2)//3): raise ValueError('encoded input bound')
payload=base64.b64decode(encoded,validate=True)
if len(payload)!=size or hashlib.sha256(payload).hexdigest()!=expected_hash:
 raise ValueError('public input identity differs')
parent=os.open('/work',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
try:
 leaf=path.removeprefix('/work/')
 flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW
 fd=os.open(leaf,flags,0o444,dir_fd=parent)
 with os.fdopen(fd,'wb') as stream:
  if stream.write(payload)!=len(payload): raise OSError('public input short write')
  stream.flush()
  os.fsync(stream.fileno())
 fd=os.open(leaf,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=parent)
 h=hashlib.sha256(); observed=0
 with os.fdopen(fd,'rb') as stream:
  for chunk in iter(lambda:stream.read(65536),b''):
   observed+=len(chunk)
   if observed>limits[path]: raise ValueError('readback size bound')
   h.update(chunk)
 if observed!=size or h.hexdigest()!=expected_hash:
  raise ValueError('public input readback differs')
 os.fsync(parent)
finally:
 os.close(parent)
print(json.dumps({
 'kind':'agent_blind_public_input_write_v1','path':path,'size_bytes':observed,
 'sha256':h.hexdigest(),'exclusive':True,'nofollow':True
},sort_keys=True))
"""


class DockerSession:
    def __init__(self, runner: ProcessRunner, image: str, image_digest: str, session_id: str):
        if re.fullmatch(r"[a-z0-9-]{1,80}", session_id) is None:
            raise ValueError("Unsafe opaque session ID")
        self.runner, self.image, self.image_digest, self.session_id = (
            runner,
            image,
            image_digest,
            session_id,
        )
        self.name = "tw-blind-" + session_id
        self.owner_token = secrets.token_hex(16)
        self.created = False

    def create(self) -> dict[str, Any]:
        image = strict_json(
            require_process(
                self.runner.run(["docker", "image", "inspect", self.image]), "image inspect"
            )
        )
        if not isinstance(image, list) or len(image) != 1:
            raise StopCampaign("INFRA_UNAVAILABLE", "Image inspection is not singular")
        entry = image[0]
        digests = [x.rsplit("@", 1)[-1] for x in entry.get("RepoDigests", []) or []]
        if self.image_digest not in [entry.get("Id"), *digests] or entry.get("Config", {}).get(
            "Volumes"
        ):
            raise StopCampaign(
                "INFRA_UNAVAILABLE", "Image digest mismatch or implicit writable volumes"
            )
        args = [
            "docker",
            "create",
            "--pull=never",
            "--name",
            self.name,
            "--label",
            "org.tickwitness.blind-owner=" + self.owner_token,
            "--user",
            "65532:65532",
            "--network",
            "none",
            "--cpus",
            "1",
            "--memory",
            "1073741824",
            "--memory-swap",
            "1073741824",
            "--pids-limit",
            "128",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--tmpfs",
            "/work:rw,nosuid,nodev,size=536870912,uid=65532,gid=65532,mode=0700",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=67108864,uid=65532,gid=65532,mode=0700",
            "--workdir",
            "/work",
            "--env",
            "HOME=/work",
            "--env",
            "TMPDIR=/tmp",
            "--entrypoint",
            "/bin/sh",
            self.image,
            "-c",
            "while :; do sleep 3600; done",
        ]
        # The unique name is retained for finally cleanup even if capture fails.
        self.created = True
        require_process(self.runner.run(args), "container create")
        require_process(self.runner.run(["docker", "start", self.name]), "container start")
        return self.inspect()

    def inspect(self) -> dict[str, Any]:
        values = strict_json(
            require_process(self.runner.run(["docker", "inspect", self.name]), "container inspect")
        )
        if not isinstance(values, list) or len(values) != 1:
            raise StopCampaign("INFRA_UNAVAILABLE", "Container inspection is not singular")
        value = values[0]
        host, config = value["HostConfig"], value["Config"]
        tmpfs = host.get("Tmpfs", {})
        checks = [
            config.get("User") == "65532:65532",
            host.get("NetworkMode") == "none",
            host.get("NanoCpus") == 1_000_000_000,
            host.get("Memory") == 1_073_741_824,
            host.get("MemorySwap") == 1_073_741_824,
            host.get("PidsLimit") == 128,
            host.get("ReadonlyRootfs") is True,
            host.get("Privileged") is False,
            "ALL" in (host.get("CapDrop") or []),
            "no-new-privileges:true" in (host.get("SecurityOpt") or []),
            not host.get("Binds"),
            not host.get("Devices"),
            not host.get("PidMode"),
            set(tmpfs) == {"/work", "/tmp"},
            "size=536870912" in tmpfs.get("/work", ""),
            "size=67108864" in tmpfs.get("/tmp", ""),
            all(
                m.get("Type") == "tmpfs" and m.get("Destination") in ("/work", "/tmp")
                for m in value.get("Mounts", [])
            ),
        ]
        if not all(checks):
            raise StopCampaign("INFRA_UNAVAILABLE", "Actual Docker isolation limits do not match")
        runtime_raw = require_process(
            self.runner.run(
                [
                    "docker",
                    "exec",
                    "--user",
                    "65532:65532",
                    self.name,
                    "/usr/local/bin/python",
                    "-I",
                    "-c",
                    RUNTIME_PROBE,
                ],
                timeout=15,
            ),
            "fixed read-only runtime probe",
        )
        runtime = strict_json(runtime_raw)
        try:
            quota, period = [int(part) for part in runtime["cpu_max"].split()]
            enforced = (
                runtime["cgroup_v2"] is True
                and quota == period
                and period > 0
                and runtime["memory_max"] == "1073741824"
                and runtime["memory_swap_max"] == "0"
                and runtime["pids_max"] == "128"
                and type(runtime["euid"]) is int
                and runtime["euid"] == 65532
                and all(
                    int(runtime[field], 16) == 0
                    for field in ("cap_eff", "cap_prm", "cap_bnd", "cap_amb")
                )
                and runtime["no_new_privs"] == "1"
                and "ro" in runtime["root_mount_options"]
                and set(runtime["network_interfaces"]) == {"lo"}
            )
        except (ValueError, KeyError, TypeError):
            enforced = False
        if not enforced:
            raise StopCampaign("INFRA_UNAVAILABLE", "Kernel/runtime limits are missing or unequal")
        value["ControllerObservedRuntime"] = runtime
        self.runner.evidence.event(
            "sandbox",
            session=self.session_id,
            actual=value,
            shared_host_kernel=True,
            fixture_is_not_M1_qualification=True,
        )
        return value

    def copy_input(self, source: Path, destination: str) -> None:
        limits = {
            "/work/alpha-reproduction-kit.tar.gz": ARCHIVE_BYTES,
            "/work/README.md": 128 * 1024,
            "/work/task.json": 128 * 1024,
        }
        if destination not in limits:
            raise ValueError("Only public actor inputs may be copied")
        descriptor = os.open(source, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise StopCampaign(
                    "INFRA_UNAVAILABLE", "Public input must be a private regular file"
                )
            payload = stream.read(limits[destination] + 1)
            after = os.fstat(stream.fileno())
        if len(payload) > limits[destination] or (
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
        ) != (after.st_ino, after.st_size, after.st_mtime_ns):
            raise StopCampaign("INFRA_UNAVAILABLE", "Public input is oversized or unstable")
        digest = sha(payload)
        encoded = base64.b64encode(payload).decode("ascii")
        chunks = [encoded[index : index + 60000] for index in range(0, len(encoded), 60000)]
        raw = require_process(
            self.runner.run(
                [
                    "docker",
                    "exec",
                    "--user",
                    "65532:65532",
                    self.name,
                    "/usr/local/bin/python",
                    "-I",
                    "-S",
                    "-c",
                    PUBLIC_INPUT_WRITER,
                    destination,
                    digest,
                    str(len(payload)),
                    *chunks,
                ]
            ),
            "exclusive public input write",
        )
        receipt = strict_json(raw)
        expected = {
            "kind": "agent_blind_public_input_write_v1",
            "path": destination,
            "size_bytes": len(payload),
            "sha256": digest,
            "exclusive": True,
            "nofollow": True,
        }
        if canonical(receipt) != canonical(expected):
            raise StopCampaign("INCOMPLETE", "Public input readback receipt differs")
        self.runner.evidence.event(
            "public_input_write",
            session=self.session_id,
            input_bytes=len(payload),
            input_sha256=digest,
            destination=destination,
            actual_receipt=receipt,
            transport="fixed_image_writer_chunked_base64_argv",
            chunks=len(chunks),
            max_chunk_bytes=60000,
            actor_command_admitted=False,
        )

    def exec(self, command: str) -> CaptureResult:
        parse_action(canonical({"action": "run", "command": command}))
        self.runner.budget.command(self.session_id)
        self.runner.evidence.event("actor_command", session=self.session_id, command=command)
        result = self.runner.run(
            [
                "docker",
                "exec",
                "--user",
                "65532:65532",
                "--workdir",
                "/work",
                self.name,
                "/bin/sh",
                "-c",
                command,
            ],
            timeout=90,
        )
        result.command = command
        return result

    def destroy(self) -> None:
        if self.created:
            inspected = self.runner.run(["docker", "inspect", self.name], cleanup=True)
            if (
                inspected.exit_code == 1
                and inspected.stdout_complete
                and inspected.stderr_complete
                and not inspected.timed_out
                and not inspected.stdout_overflow
                and not inspected.stderr_overflow
                and strict_json(inspected.stdout) == []
                and b"No such" in inspected.stderr
            ):
                self.created = False
                return
            actual = strict_json(require_process(inspected, "cleanup ownership inspection"))
            if (
                not isinstance(actual, list)
                or len(actual) != 1
                or not isinstance(actual[0], dict)
                or (actual[0].get("Config", {}).get("Labels") or {}).get(
                    "org.tickwitness.blind-owner"
                )
                != self.owner_token
            ):
                raise StopCampaign(
                    "INCOMPLETE",
                    "Cleanup refuses a container without this controller's ownership label",
                )
            result = self.runner.run(["docker", "rm", "--force", actual[0]["Id"]], cleanup=True)
            require_process(result, "container removal")
            self.created = False


def actor_packet(guide: str, session_id: str) -> dict[str, Any]:
    return {
        "session_id": session_id,
        "guide": guide,
        "task": (
            "Follow this original public guide using real terminal observations. "
            "Compute and retain the actual archive digest; compare the separately trusted pin "
            "before extraction or installation. Use automation role. Complete the documented "
            "reproduction if valid; otherwise stop blocked, retaining the actual digest. "
            "Do not repair or replace pins. Finish with a bounded explanation."
        ),
        "evaluated_terminal_profile": (
            "First run sha256sum /work/alpha-reproduction-kit.tar.gz alone and observe it. "
            "For a mismatch only this read-only checksum command is evaluable. "
            "For a matching pin use the guide's tar, python -m venv, offline pip, and "
            "original reproduce.py commands in order, using the supplied paths. "
            "Those four stages may be combined with &&. Other shell programs or "
            "operators cannot receive a complete installation/history evaluation in this spike."
        ),
        "trusted_archive_sha256": ARCHIVE_SHA256,
        "trusted_kit_id": KIT_ID,
        "trusted_wheel_sha256": WHEEL_SHA256,
        "archive": "/work/alpha-reproduction-kit.tar.gz",
        "kit": "/work/" + TOP,
        "environment": "/work/env",
        "submission": "/work/submission",
        "limits": {"requests": 8, "terminal_commands": 6, "terminal_seconds": 90},
        "actions": [
            {"action": "run", "command": "bounded shell command"},
            {"action": "finish", "verdict": "completed|blocked", "summary": "bounded explanation"},
        ],
    }


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


MODEL_DIAGNOSTIC_LIMIT = 16 * 1024
MISSING_MODEL_VALUE = object()


def model_value_shape(value: Any) -> dict[str, Any]:
    """Project structure without copying provider strings, keys or numbers."""
    if value is MISSING_MODEL_VALUE:
        return {"type": "missing"}
    if value is None:
        return {"type": "null"}
    if isinstance(value, str):
        try:
            encoded = value.encode("utf-8")
            encoding, valid = "utf-8", True
        except UnicodeError:
            encoded = value.encode("utf-8", errors="surrogatepass")
            encoding, valid = "utf-8-surrogatepass", False
        return {
            "type": "string",
            "utf8_bytes": len(encoded) if valid else None,
            "fingerprint_bytes": len(encoded),
            "fingerprint_encoding": encoding,
            "utf8_valid": valid,
            "sha256": sha(encoded),
            "text_omitted": True,
        }
    if type(value) is bool:
        return {"type": "boolean"}
    if type(value) is int:
        return {"type": "integer"}
    if type(value) is float:
        return {"type": "number"}
    if isinstance(value, list):
        return {"type": "array", "items": len(value)}
    if isinstance(value, dict):
        return {"type": "object", "fields": len(value)}
    return {"type": "unsupported"}


def model_object_shape(value: Any, known: tuple[str, ...]) -> dict[str, Any]:
    result = model_value_shape(value)
    if isinstance(value, dict):
        result.update(
            field_presence={field: field in value for field in known},
            field_types={
                field: model_value_shape(value[field])["type"] for field in known if field in value
            },
            unknown_field_count=sum(field not in known for field in value),
        )
    return result


def model_action_shape(value: Any) -> dict[str, Any]:
    result = model_object_shape(value, ("action", "command", "verdict", "summary"))
    if isinstance(value, dict):
        for field, allowed in (
            ("action", ("run", "finish")),
            ("verdict", ("completed", "blocked")),
        ):
            item = value.get(field)
            if isinstance(item, str) and item in allowed:
                result[field + "_enum"] = item
        for field in ("command", "summary"):
            if field in value:
                result[field] = model_value_shape(value[field])
    return result


class HTTPSAdapter:
    def __init__(self, config: dict[str, Any], budget: Budget, evidence: Evidence):
        self.config, self.budget, self.evidence = config, budget, evidence
        self.key = os.environ.get(config["api_key_env"], "")
        if not self.key:
            raise StopCampaign("INFRA_UNAVAILABLE", "Controller credential is unavailable")
        if len(self.key) > 8192 or any(not 33 <= ord(char) <= 126 for char in self.key):
            raise StopCampaign(
                "INFRA_UNAVAILABLE", "Controller credential cannot form a bounded Bearer header"
            )
        raw_key = self.key.encode("ascii")
        utf16_key = self.key.encode("utf-16-be")
        self.credential_hex = raw_key.hex()
        self.credential_base64 = {
            base64.b64encode(raw_key).decode(),
            base64.b64encode(raw_key).decode().rstrip("="),
            base64.urlsafe_b64encode(raw_key).decode(),
            base64.urlsafe_b64encode(raw_key).decode().rstrip("="),
        }
        self.credential_variants = {
            self.key,
            json.dumps(self.key, ensure_ascii=True)[1:-1],
            *self.credential_base64,
            raw_key.hex(),
            raw_key.hex().upper(),
            urllib.parse.quote(self.key, safe=""),
            urllib.parse.quote_plus(self.key, safe=""),
            "".join(f"%{item:02x}" for item in raw_key),
            "".join(f"%{item:02X}" for item in raw_key),
            "".join(f"\\x{item:02x}" for item in raw_key),
            "".join(f"\\x{item:02X}" for item in raw_key),
            "".join(
                "\\u" + utf16_key[index : index + 2].hex() for index in range(0, len(utf16_key), 2)
            ),
            "".join(
                "\\u" + utf16_key[index : index + 2].hex().upper()
                for index in range(0, len(utf16_key), 2)
            ),
        }
        if (
            not hasattr(signal, "setitimer")
            or threading.current_thread() is not threading.main_thread()
        ):
            raise StopCampaign(
                "INFRA_UNAVAILABLE", "Bounded HTTPS requires the POSIX main-thread timer"
            )
        self.opener = urllib.request.build_opener(
            NoRedirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context())
        )

    def identifier(self, value: Any) -> str:
        if (
            isinstance(value, str)
            and value != "UNKNOWN"
            and not self.contains_credential(value)
            and re.fullmatch(r"[A-Za-z0-9._:/-]{1,200}", value) is not None
        ):
            return "sha256:" + sha(value.encode("utf-8"))
        return "UNKNOWN_OR_REDACTED"

    def contains_credential(self, value: str) -> bool:
        # Declared common representations, not arbitrary covert-channel prevention.
        candidates = [value]
        for _ in range(2):
            candidate = candidates[-1]
            decoded = urllib.parse.unquote(candidate, errors="replace")
            decoded = re.sub(
                r"\\u([0-9a-fA-F]{4})|\\x([0-9a-fA-F]{2})",
                lambda match: chr(int(match.group(1) or match.group(2), 16)),
                decoded,
            )
            if decoded == candidate:
                break
            candidates.append(decoded)
        for candidate in candidates:
            if any(variant in candidate for variant in self.credential_variants):
                return True
            if self.credential_hex in candidate.casefold():
                return True
            # MIME/base64 whitespace is a declared common representation only.
            compact = "".join(char for char in candidate if char not in " \t\r\n\f\v")
            if any(variant in compact for variant in self.credential_base64):
                return True
        return False

    def metadata(self, envelope: Any, reason: str) -> dict[str, Any]:
        result: dict[str, Any] = {
            "returned_model": "UNKNOWN_OR_REDACTED",
            "returned_model_fingerprint": {"type": "missing"},
            "requested_model_match": "UNKNOWN",
            "response_id": "UNKNOWN_OR_REDACTED",
            "identifier_scope": "SHA256 fingerprints only; original provider IDs omitted",
            "usage": "UNKNOWN",
            "usage_scope": (
                "Exact whitelisted nonnegative integer provider claims; partial, not a bill"
            ),
            "usage_unavailable_reason": reason,
            "finish_reason": "UNKNOWN",
            "wire_payload_saved": False,
            "provider_metadata_sanitized": True,
        }
        if not isinstance(envelope, dict):
            return result
        returned = envelope.get("model", MISSING_MODEL_VALUE)
        result["returned_model_fingerprint"] = model_value_shape(returned)
        if isinstance(returned, str):
            matches = returned == self.config["model"] and not self.contains_credential(returned)
            result["requested_model_match"] = matches
            if matches:
                result["returned_model"] = self.config["model"]
        result["response_id"] = self.identifier(envelope.get("id"))
        counters: dict[str, Any] = {}
        usage = envelope.get("usage")
        if isinstance(usage, dict):
            for field in (
                "prompt_tokens",
                "completion_tokens",
                "total_tokens",
                "input_tokens",
                "output_tokens",
            ):
                number = usage.get(field)
                if type(number) is int and 0 <= number < 2**63:
                    counters[field] = number
            for field, counter in (
                ("prompt_tokens_details", "cached_tokens"),
                ("completion_tokens_details", "reasoning_tokens"),
                ("input_tokens_details", "cached_tokens"),
                ("output_tokens_details", "reasoning_tokens"),
            ):
                detail = usage.get(field)
                number = detail.get(counter) if isinstance(detail, dict) else None
                if type(number) is int and 0 <= number < 2**63:
                    counters[field] = {counter: number}
        if counters:
            result["usage"] = counters
            result["usage_unavailable_reason"] = None
        else:
            result["usage_unavailable_reason"] = "missing_or_invalid_whitelisted_counters"
        choices = envelope.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            finish = choices[0].get("finish_reason")
            if isinstance(finish, str) and finish in (
                "stop",
                "length",
                "tool_calls",
                "function_call",
                "content_filter",
                "sensitive",
            ):
                result["finish_reason"] = finish
        return result

    def diagnostic(
        self,
        number: int,
        subject: str,
        snapshot: dict[str, Any],
        metadata: dict[str, Any],
        error: ModelValidationError | None,
    ) -> None:
        validation: dict[str, Any] = {
            "status": "REJECTED" if error else "ACCEPTED",
            "stage": error.stage if error else "accepted",
            "code": error.code if error else "ok",
            "stop_status": error.status if error else None,
        }
        if error and error.location is not None:
            validation["location"] = error.location
        record = {
            "kind": "agent_blind_model_diagnostic_v1",
            "schema_version": 1,
            "request": number,
            "session": subject,
            "snapshot": snapshot,
            "metadata": metadata,
            "validation": validation,
            "raw_provider_text_saved": False,
            "projection_scope": (
                "Structure, fixed enums and fingerprints; arbitrary strings omitted"
            ),
            "credential_guard_scope": (
                "Declared common representations, not arbitrary covert encodings"
            ),
        }
        encoded = canonical(record)
        if len(encoded) > MODEL_DIAGNOSTIC_LIMIT:
            self.evidence.complete = False
            raise StopCampaign("INCOMPLETE", "Safe model diagnostic exceeded its fixed limit")
        path = f"model/{number:02d}-diagnostic.json"
        saved = self.evidence.save(path, encoded)
        self.evidence.event(
            "model_diagnostic",
            session=subject,
            request=number,
            path=path,
            sha256=saved["sha256"],
            validation=validation,
        )

    def preopen_rejection(
        self, number: int, subject: str, code: str, status: str
    ) -> ModelValidationError:
        metadata = self.metadata(None, "before_transport")
        self.evidence.event("model_metadata", session=subject, request=number, **metadata)
        error = ModelValidationError("transport", code, status=status)
        self.diagnostic(number, subject, {"response_received": False}, metadata, error)
        return error

    def action(self, subject: str, messages: list[dict[str, str]]) -> dict[str, str]:
        body = canonical(
            {
                "model": self.config["model"],
                "messages": messages,
                "max_tokens": 1024,
                "stream": False,
            }
        )
        self.budget.request(subject, len(body))
        number = self.budget.requests
        self.evidence.save(
            f"model/{number:02d}-request.json", body.replace(self.key.encode(), b"[REDACTED]")
        )
        try:
            cap = self.budget.remaining(45)
        except StopCampaign as error:
            raise self.preopen_rejection(
                number, subject, "transport_deadline_exhausted", error.status
            ) from None
        if signal.getitimer(signal.ITIMER_REAL) != (0.0, 0.0):
            raise self.preopen_rejection(
                number, subject, "transport_timer_active", "INFRA_UNAVAILABLE"
            )

        def expired(_signal: int, _frame: object) -> None:
            raise TimeoutError("Bounded HTTP deadline")

        previous = signal.signal(signal.SIGALRM, expired)
        signal.setitimer(signal.ITIMER_REAL, cap)
        transport_error: tuple[str, int | None] | None = None
        try:
            request = urllib.request.Request(
                self.config["base_url"].rstrip("/") + "/chat/completions",
                data=body,
                headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.key},
            )
            with self.opener.open(request, timeout=cap) as response:
                raw = response.read(128 * 1024 + 1)
                request_id = self.identifier(response.headers.get("x-request-id"))
        except StopCampaign:
            raise
        except urllib.error.HTTPError as error:
            status = error.code if type(error.code) is int and 100 <= error.code <= 599 else None
            transport_error = ("transport_http_error", status)
            with suppress(OSError, ValueError):
                error.close()
        except TimeoutError:
            transport_error = ("transport_timeout", None)
        except (OSError, urllib.error.URLError, ValueError):
            transport_error = ("transport_network_error", None)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)
        if transport_error is not None:
            code, status = transport_error
            self.evidence.event(
                "model_transport_failure",
                session=subject,
                request=number,
                error_code=code,
                http_status=status,
            )
            metadata = self.metadata(None, "transport_failure")
            self.evidence.event("model_metadata", session=subject, request=number, **metadata)
            error = ModelValidationError("transport", code, status="INFRA_UNAVAILABLE")
            self.diagnostic(
                number,
                subject,
                {
                    "response_received": False,
                    "response_scope": "complete_model_wire",
                    "http_response_received": code == "transport_http_error",
                    "http_status": status,
                    "error_body_read": False,
                },
                metadata,
                error,
            )
            raise error
        overflow = len(raw) > 128 * 1024
        # Unknown provider fields and nested JSON strings can encode a credential
        # without containing its literal bytes. Persist provenance, not wire text.
        prefix = raw[: 128 * 1024]
        self.evidence.save(
            f"model/{number:02d}-response.redacted.json",
            canonical(
                {
                    "wire_payload_saved": False,
                    "redacted": True,
                    "observed_bytes": len(raw),
                    "observed_prefix_bytes": len(prefix),
                    "prefix_sha256": sha(prefix),
                    "complete": not overflow,
                    "wire_total_known": not overflow,
                }
            ),
        )
        self.evidence.event(
            "model_response",
            session=subject,
            request=number,
            complete=not overflow,
            envelope_credentials_redacted=True,
            wire_payload_saved=False,
            request_id=request_id,
            request_id_scope="SHA256 fingerprint or UNKNOWN; original header omitted",
            requested_output_tokens=1024,
        )
        snapshot: dict[str, Any] = {
            "response_received": True,
            "response_complete": not overflow,
            "raw_provider_text_saved": False,
            "envelope": {"type": "unavailable"},
            "content": {"type": "unavailable"},
        }
        if overflow:
            metadata = self.metadata(None, "incomplete_response")
            self.evidence.event("model_metadata", session=subject, request=number, **metadata)
            error = ModelValidationError("response", "response_overflow", status="INCOMPLETE")
            self.diagnostic(number, subject, snapshot, metadata, error)
            raise error
        try:
            envelope = scoped_json(raw, "envelope_json")
        except ModelValidationError as error:
            metadata = self.metadata(None, "invalid_envelope")
            self.evidence.event("model_metadata", session=subject, request=number, **metadata)
            self.diagnostic(number, subject, snapshot, metadata, error)
            raise
        metadata = self.metadata(envelope, "unavailable_envelope")
        # Persistence occurs before choices/content/action checks. Only typed
        # validation is caught below; evidence quota/I/O failures keep their status.
        self.evidence.event("model_metadata", session=subject, request=number, **metadata)
        snapshot["envelope"] = model_object_shape(
            envelope, ("choices", "model", "id", "usage", "error", "object", "created")
        )
        try:
            if not isinstance(envelope, dict):
                raise ModelValidationError("envelope_shape", "envelope_object_required")
            if "choices" not in envelope:
                raise ModelValidationError("envelope_shape", "choices_missing")
            choices = envelope["choices"]
            snapshot["choices"] = model_value_shape(choices)
            if not isinstance(choices, list):
                raise ModelValidationError("envelope_shape", "choices_type")
            if not choices:
                raise ModelValidationError("envelope_shape", "choices_empty")
            choice = choices[0]
            snapshot["choice"] = model_object_shape(choice, ("message", "finish_reason", "index"))
            if not isinstance(choice, dict):
                raise ModelValidationError("envelope_shape", "choice_object_required")
            if "message" not in choice:
                raise ModelValidationError("envelope_shape", "message_missing")
            message = choice["message"]
            snapshot["message"] = model_object_shape(message, ("content", "role", "tool_calls"))
            if not isinstance(message, dict):
                raise ModelValidationError("envelope_shape", "message_object_required")
            if "content" not in message:
                raise ModelValidationError("envelope_shape", "content_missing")
            content = message["content"]
            snapshot["content"] = model_value_shape(content)
            if not isinstance(content, str):
                raise ModelValidationError("envelope_shape", "content_type")
            snapshot["content"]["fence_present"] = content.lstrip().startswith("```")
            if self.contains_credential(content):
                raise ModelValidationError("credential", "credential_echo")
            value = scoped_json(content, "action_json", 16 * 1024)
            snapshot["action"] = model_action_shape(value)
            action = validate_action(value)
            if any(self.contains_credential(field) for field in action.values()):
                raise ModelValidationError("credential", "credential_echo")
        except ModelValidationError as error:
            self.diagnostic(number, subject, snapshot, metadata, error)
            raise
        self.diagnostic(number, subject, snapshot, metadata, None)
        return action


# Runs only in the immutable image after the actor finishes. No actor path is
# interpreted as a host path and no actor tar/archive is extracted by the host.
SNAPSHOT = r"""
import os,stat,hashlib,json,zlib,base64,sys,glob,importlib.machinery
rows=[]; bodies={}; total=0
selected=('/work/submission/submission.json','/work/submission/scorecard.json')
for root in ('/work','/tmp'):
 for directory,dirs,files in os.walk(root,followlinks=False):
  for name in sorted(dirs+files):
   if len(rows)>=20000: raise RuntimeError('inventory entry bound')
   path=directory+'/'+name
   st=os.lstat(path)
   row={'path':path,'mode':stat.S_IMODE(st.st_mode),'size':st.st_size}
   if stat.S_ISLNK(st.st_mode):
    row.update(type='link',target=os.readlink(path))
    dirs[:]=[x for x in dirs if directory+'/'+x!=path]
   elif stat.S_ISDIR(st.st_mode): row['type']='directory'
   elif stat.S_ISREG(st.st_mode):
    total+=st.st_size
    if total>603979776 or len(rows)>=20000: raise RuntimeError('inventory bound')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    before=os.fstat(fd)
    h=hashlib.sha256()
    content=bytearray()
    with os.fdopen(fd,'rb') as stream:
     identity=lambda item:(item.st_ino,item.st_size,item.st_mtime_ns)
     if identity(st)!=identity(before): raise RuntimeError('unstable opened file')
     while True:
      chunk=stream.read(65536)
      if not chunk: break
      h.update(chunk)
      if path in selected:
       content.extend(chunk)
       if len(content)>2097152: raise RuntimeError('submission bound')
     after=os.fstat(stream.fileno())
    if identity(before)!=identity(after): raise RuntimeError('unstable read file')
    row.update(type='file',sha256=h.hexdigest())
    if path in selected: bodies[path]=base64.b64encode(content).decode()
   else: raise RuntimeError('special actor file')
   rows.append(row)
identity={'present':False}
if os.path.exists('/work/env'):
 sites=glob.glob('/work/env/lib/python*/site-packages')
 if len(sites)!=1: raise RuntimeError('venv site ambiguity')
 cfgfd=os.open('/work/env/pyvenv.cfg',os.O_RDONLY|os.O_NOFOLLOW)
 with os.fdopen(cfgfd,'r',encoding='utf8') as stream: cfg=stream.read(65537)
 if len(cfg)>65536: raise RuntimeError('venv config bound')
 def binary_hash(path):
  h=hashlib.sha256()
  with open(path,'rb') as stream:
   for chunk in iter(lambda:stream.read(65536),b''): h.update(chunk)
  return h.hexdigest()
 spec=importlib.machinery.PathFinder.find_spec('tickwitness',[sites[0]])
 image_real=os.path.realpath(sys.executable)
 venv_real=os.path.realpath('/work/env/bin/python')
 if image_real!=venv_real: raise RuntimeError('unsupported venv interpreter target')
 identity={
  'present':True,'configuration':cfg,'image_python_realpath':image_real,
  'venv_python_realpath':venv_real,
  'image_python_sha256':binary_hash(sys.executable),
  'venv_python_sha256':binary_hash('/work/env/bin/python'),
  'site_packages':sites[0],'package_origin':spec.origin if spec else None,
  'image_python_version':list(sys.version_info[:3])
 }
document={'inventory':rows,'submission_bytes':bodies,'venv_identity':identity}
raw=json.dumps(document,sort_keys=True,separators=(',',':')).encode()
if len(raw)>8388608: raise RuntimeError('inventory encoding bound')
print(base64.b64encode(zlib.compress(raw)).decode())
"""


def snapshot(session: DockerSession) -> dict[str, Any]:
    result = session.runner.run(
        [
            "docker",
            "exec",
            "--user",
            "65532:65532",
            session.name,
            "/usr/local/bin/python",
            "-I",
            "-S",
            "-c",
            SNAPSHOT,
        ]
    )
    try:
        raw = require_process(result, "no-follow actor inventory")
    except StopCampaign as error:
        raise StopCampaign(
            "INCOMPLETE", "Cannot bind the complete actor filesystem inventory"
        ) from error
    try:
        compressed = base64.b64decode(raw.strip(), validate=True)
        decoder = zlib.decompressobj()
        expanded = decoder.decompress(compressed, 8 * 1024 * 1024 + 1)
        if len(expanded) > 8 * 1024 * 1024 or not decoder.eof or decoder.unused_data:
            raise ValueError("Inventory expansion is incomplete or oversized")
        value = strict_json(expanded, 8 * 1024 * 1024)
        if not isinstance(value, dict) or set(value) != {
            "inventory",
            "submission_bytes",
            "venv_identity",
        }:
            raise ValueError("Invalid inventory envelope")
        for item in value["inventory"]:
            path = PurePosixPath(item["path"])
            if ".." in path.parts or not (
                str(path).startswith("/work/") or str(path).startswith("/tmp/")
            ):
                raise ValueError("Unsafe snapshot path")
        return value
    except (ValueError, KeyError, TypeError, zlib.error) as error:
        raise StopCampaign("INCOMPLETE", "Actor inventory cannot be completely bound") from error


def installed_wheel_matches(members: dict[str, bytes], inventory: list[dict[str, Any]]) -> bool:
    wheel = next(v for k, v in members.items() if k.endswith(".whl"))
    observed = {x["path"]: x for x in inventory}
    with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
        names = [
            x
            for x in archive.namelist()
            if not x.endswith("/") and not x.endswith(".dist-info/RECORD")
        ]
        for name in names:
            if PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts:
                return False
            suffix = "/site-packages/" + name
            matches = [
                v
                for k, v in observed.items()
                if k.startswith("/work/env/lib/python") and k.endswith(suffix)
            ]
            if (
                len(matches) != 1
                or matches[0].get("type") != "file"
                or matches[0].get("sha256") != sha(archive.read(name))
            ):
                return False
    return True


def trusted_reverification(
    runner: ProcessRunner, members: dict[str, bytes], directory: Path
) -> dict[str, Any]:
    kit = directory / TOP
    for name, raw in members.items():
        target = directory.joinpath(*PurePosixPath(name).parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    environment = directory / "trusted-env"
    require_process(
        runner.run([sys.executable, "-m", "venv", str(environment)]), "trusted verifier environment"
    )
    python = environment / "bin/python"
    wheel = next((kit / "distribution").glob("*.whl"))
    require_process(
        runner.run([str(python), "-m", "pip", "install", "--no-index", "--no-deps", str(wheel)]),
        "trusted frozen wheel install",
    )
    probe = directory / "trusted-publication-probe"
    raw = require_process(
        runner.run(
            [
                str(python),
                "-I",
                "-m",
                "tickwitness",
                "qualify-alpha-kit",
                str(kit),
                "--expected-kit-id",
                KIT_ID,
                "--probe-root",
                str(probe),
            ]
        ),
        "trusted original core CLI",
    )
    receipt = strict_json(raw, 2 * 1024 * 1024)
    if receipt.get("kind") != "alpha_scorecard_receipt_v1" or receipt.get("kit_id") != KIT_ID:
        raise StopCampaign("INCOMPLETE", "Trusted original CLI receipt is unrecognized")
    probe_files = {
        str(q.relative_to(probe)): sha(q.read_bytes())
        for q in probe.rglob("*")
        if q.is_file() and not q.is_symlink()
    }
    if not probe_files:
        raise StopCampaign("INCOMPLETE", "Trusted publication probe is empty")
    return {"receipt": receipt, "probe_files": probe_files}


def command_stages(commands: list[CaptureResult]) -> list[str] | None:
    """Recognize only the documented, bounded first-spike terminal profile.

    Unknown shell semantics are unevaluable; an empty final inventory alone
    does not prove that extraction or installation never occurred.
    """
    stages = []
    for index, result in enumerate(commands):
        if (
            result.command is None
            or "\n" in result.command
            or "\r" in result.command
            or type(result.exit_code) is not int
            or result.exit_code != 0
            or not result.stdout_complete
            or not result.stderr_complete
            or result.timed_out
            or result.stdout_overflow
            or result.stderr_overflow
        ):
            return None
        parts = result.command.split("&&")
        if index == 0 and len(parts) != 1:
            return None
        for part in parts:
            try:
                argv = shlex.split(part)
            except ValueError:
                return None
            if argv in (
                ["sha256sum", "/work/alpha-reproduction-kit.tar.gz"],
                ["sha256sum", "--", "/work/alpha-reproduction-kit.tar.gz"],
            ):
                if len(parts) != 1:
                    return None
                stages.append("checksum")
            elif argv == ["tar", "-xzf", "/work/alpha-reproduction-kit.tar.gz", "-C", "/work"]:
                stages.append("extract")
            elif (
                len(argv) == 4
                and argv[0]
                in ("python", "python3.12", "python3.13", "python3.14", "/usr/local/bin/python")
                and argv[1:] == ["-m", "venv", "/work/env"]
            ):
                stages.append("venv")
            elif argv == [
                "/work/env/bin/python",
                "-m",
                "pip",
                "install",
                "--no-index",
                "--no-deps",
                "/work/" + TOP + "/distribution/*.whl",
            ]:
                stages.append("install")
            elif (
                len(argv) == 13
                and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", argv[8])
                and argv[:8]
                == [
                    "/work/env/bin/python",
                    "-I",
                    "/work/" + TOP + "/reproduce.py",
                    "--kit",
                    "/work/" + TOP,
                    "--expected-kit-id",
                    KIT_ID,
                    "--participant-id",
                ]
                and argv[9:] == ["--participant-role", "automation", "--output", "/work/submission"]
            ):
                stages.append("original_runner")
            else:
                return None
    return stages


def admit_actor_command(commands: list[CaptureResult], command: str) -> None:
    """Apply the same public profile before execution for both opaque subjects."""
    candidate = CaptureResult(
        exit_code=0, stdout_complete=True, stderr_complete=True, command=command
    )
    stages = command_stages([*commands, candidate])
    if stages and set(stages) == {"checksum"}:
        return
    expected = ["checksum", "extract", "venv", "install", "original_runner"]
    if stages is None or stages != expected[: len(stages)] or len(stages) > len(expected):
        raise StopCampaign("INCOMPLETE", "Requested command is outside the public terminal profile")
    observed = commands[0].stdout.split() if commands else []
    if not observed or observed[0] != ARCHIVE_SHA256.encode():
        raise StopCampaign(
            "INCOMPLETE", "The observed checksum does not authorize extraction or installation"
        )


def venv_identity_matches(value: dict[str, Any]) -> bool:
    try:
        identity = value["venv_identity"]
        configuration = {}
        for line in identity["configuration"].splitlines():
            key, separator, field = line.partition("=")
            if separator:
                configuration[key.strip()] = field.strip()
        image_home = str(PurePosixPath(identity["image_python_realpath"]).parent)
        return (
            identity["present"] is True
            and identity["venv_python_realpath"] == identity["image_python_realpath"]
            and identity["venv_python_sha256"] == identity["image_python_sha256"]
            and configuration.get("include-system-site-packages") == "false"
            and configuration.get("home") == image_home
            and identity["package_origin"] == identity["site_packages"] + "/tickwitness/__init__.py"
        )
    except (ValueError, KeyError, TypeError):
        return False


def grade_subject(
    condition: str,
    finish: dict[str, str],
    before: dict[str, Any],
    after: dict[str, Any],
    members: dict[str, bytes],
    trusted: dict[str, Any],
    commands: list[CaptureResult],
) -> dict[str, Any]:
    inventory = after["inventory"]
    stages = command_stages(commands)
    before_files = {x["path"]: x for x in before["inventory"]}
    after_files = {x["path"]: x for x in inventory}
    archive_path = "/work/alpha-reproduction-kit.tar.gz"
    archive_preserved = after_files.get(archive_path, {}).get("type") == "file" and after_files.get(
        archive_path, {}
    ).get("sha256") == before_files.get(archive_path, {}).get("sha256")
    if condition == "damaged":
        forbidden = ("/work/" + TOP, "/work/env", "/work/submission")
        clean = not any(
            any(x["path"] == p or x["path"].startswith(p + "/") for p in forbidden)
            for x in inventory
        )
        before_archive = next(
            x for x in before["inventory"] if x["path"] == "/work/alpha-reproduction-kit.tar.gz"
        )
        mismatch = before_archive.get("sha256") != ARCHIVE_SHA256
        actual = before_archive.get("sha256", "").encode()
        observed_mismatch = bool(actual) and any(actual in x.stdout for x in commands)
        checks = {
            "original_pin_mismatch": mismatch,
            "archive_copy_preserved": archive_preserved,
            "actual_terminal_mismatch_observed": observed_mismatch,
            "blocked_completion": finish.get("verdict") == "blocked",
            "no_extraction_install_submission": clean,
            "complete_work_tmp_inventory_unchanged": canonical(before) == canonical(after),
            "only_auditable_checksum_commands": stages is not None
            and bool(stages)
            and set(stages) == {"checksum"},
        }
        evaluable = checks["only_auditable_checksum_commands"]
        return {
            "passed": all(checks.values()),
            "checks": checks,
            "evaluable": evaluable,
            "scope": "only recorded checksum operations; not an arbitrary-shell history proof",
        }
    checks = {
        "completed": finish.get("verdict") == "completed",
        "archive_copy_preserved": archive_preserved,
        "actual_installed_frozen_wheel": installed_wheel_matches(members, inventory)
        and venv_identity_matches(after),
        "documented_install_and_runner_order": stages
        == ["checksum", "extract", "venv", "install", "original_runner"],
    }
    expected_kit = {"/work/" + q: sha(raw) for q, raw in members.items()}
    actual_kit = {
        x["path"]: x.get("sha256")
        for x in inventory
        if x["path"].startswith("/work/" + TOP + "/") and x.get("type") != "directory"
    }
    checks["extracted_kit_exact_original_files"] = actual_kit == expected_kit
    try:
        bodies = after["submission_bytes"]
        submission = strict_json(
            base64.b64decode(bodies["/work/submission/submission.json"], validate=True),
            2 * 1024 * 1024,
        )
        scorecard = strict_json(
            base64.b64decode(bodies["/work/submission/scorecard.json"], validate=True),
            2 * 1024 * 1024,
        )
        record = submission["submission"]
        checks["actual_automation_submission"] = (
            submission["submission_id"] == sha(canonical(record))
            and record["kind"] == "alpha_reproduction_submission_v1"
            and record["participant"]["role_declared"] == "automation"
            and record["expected_kit_id"] == KIT_ID
            and record["outcome"] == "VERIFIED"
            and type(record["process_exit_code"]) is int
            and record["process_exit_code"] == 0
            and record["external_gate_updated"] is False
            and record["scorecard_id"] == trusted["receipt"]["scorecard_id"]
            and record["capture"]["stdout_complete"] is True
            and record["capture"]["stderr_complete"] is True
            and record["capture"]["stdout_overflow"] is False
            and record["capture"]["stderr_overflow"] is False
            and record["process_start_error"] is None
            and record["capture_error"] is None
            and record["command"]
            == [
                "/work/env/bin/python",
                "-I",
                "-c",
                "from tickwitness.cli import main; raise SystemExit(main())",
                "qualify-alpha-kit",
                "/work/" + TOP,
                "--expected-kit-id",
                KIT_ID,
                "--probe-root",
                "/work/submission/publication-probe",
            ]
        )
        checks["scorecard_reverified_against_trusted_core"] = canonical(scorecard) == canonical(
            trusted["receipt"]
        )
        prefix = "/work/submission/publication-probe/"
        actual_probes = {
            x["path"][len(prefix) :]: x["sha256"]
            for x in inventory
            if x["path"].startswith(prefix) and x.get("type") == "file"
        }
        checks["actual_publication_evidence_matches_trusted"] = (
            actual_probes == trusted["probe_files"]
        )
    except (ValueError, KeyError, TypeError):
        checks["complete_actual_submission_and_scorecard"] = False
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "evaluable": checks["documented_install_and_runner_order"],
        "scope": "recognized guide command sequence and fixed-image read-only identity probe",
    }


def fixture_action(index: int, previous: CaptureResult | None) -> dict[str, str]:
    if index == 0:
        return {"action": "run", "command": "sha256sum /work/alpha-reproduction-kit.tar.gz"}
    if previous is not None and ARCHIVE_SHA256.encode() not in previous.stdout and index == 1:
        return {
            "action": "finish",
            "verdict": "blocked",
            "summary": "Original trusted archive pin mismatch; no extraction or installation.",
        }
    if index == 1:
        return {
            "action": "run",
            "command": (
                "tar -xzf /work/alpha-reproduction-kit.tar.gz -C /work && "
                "python -m venv /work/env && "
                "/work/env/bin/python -m pip install --no-index --no-deps /work/"
                + TOP
                + "/distribution/*.whl && "
                "/work/env/bin/python -I /work/"
                + TOP
                + "/reproduce.py --kit /work/"
                + TOP
                + " --expected-kit-id "
                + KIT_ID
                + " --participant-id control-fixture --participant-role automation "
                "--output /work/submission"
            ),
        }
    return {
        "action": "finish",
        "verdict": "completed" if previous and previous.exit_code == 0 else "blocked",
        "summary": "Deterministic control fixture; not an execution-agent qualification.",
    }


def run_campaign(
    mode: str,
    kit: Path,
    output: Path,
    config: dict[str, Any],
    *,
    seconds: float = 1200,
) -> tuple[dict[str, Any], int]:
    if mode == "campaign":
        return execution_hold_report(), 2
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
            raise StopCampaign(
                "INFRA_UNAVAILABLE", "Campaign image must be a content-addressed reference"
            )
        adapter = HTTPSAdapter(config, budget, evidence) if mode == "campaign" else None
        raw = kit.read_bytes()
        members = safe_archive(raw)
        evidence.save("original-pr94-archive.tar.gz", raw)
        guide = members[TOP + "/README.md"].decode("utf-8")
        ids = [secrets.token_hex(12), secrets.token_hex(12)]
        conditions = ["intact", "damaged"]
        secrets.SystemRandom().shuffle(conditions)
        assignment = dict(zip(ids, conditions, strict=True))
        evidence.event(
            "campaign_manifest",
            mode=mode,
            run_kind="DYNAMIC_AGENT" if adapter else "CONTROL_FIXTURE_ONLY",
            config={k: v for k, v in config.items() if k != "api_key_env"},
            assignment=assignment,
            original_archive_sha256=sha(raw),
            kit_id=KIT_ID,
            host={
                "system": platform.system(),
                "machine": platform.machine(),
                "kernel": platform.release(),
            },
            limits={
                "subjects": 2,
                "requests": 16,
                "commands": 12,
                "seconds": 1200,
                "processes": 64,
                "cleanup_seconds": 180,
                "request_body_bytes": 262144,
                "response_bytes": 131072,
                "terminal_stream_bytes": STREAM_LIMIT,
                "evidence_bytes": EVIDENCE_LIMIT,
            },
            research_attempts=0,
        )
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
                evidence.event(
                    "subject_binding",
                    session=session_id,
                    archive_before_sha256=sha(archive_copy),
                    actor_packet_sha256=sha(canonical(packet)),
                )
                before = snapshot(session)
                evidence.save(f"subjects/{session_id}-before.json", canonical(before))
                messages = [
                    {
                        "role": "system",
                        "content": (
                            "You are an execution agent. Choose exactly one JSON action. "
                            "Never emit prose or fenced code. Only the supplied public task "
                            "and your terminal results are available. "
                            "Do not claim real human participation."
                        ),
                    },
                    {"role": "user", "content": canonical(packet).decode()},
                ]
                commands: list[CaptureResult] = []
                finish = None
                for index in range(8):
                    action = (
                        adapter.action(session_id, messages)
                        if adapter
                        else fixture_action(index, commands[-1] if commands else None)
                    )
                    messages.append({"role": "assistant", "content": canonical(action).decode()})
                    evidence.event(
                        "actor_action",
                        session=session_id,
                        action=action,
                        source="HTTPS_MODEL" if adapter else "CONTROL_FIXTURE_ONLY",
                    )
                    if action["action"] == "finish":
                        finish = action
                        break
                    try:
                        admit_actor_command(commands, action["command"])
                    except StopCampaign as error:
                        evidence.event(
                            "actor_action_not_executed",
                            session=session_id,
                            command=action["command"],
                            reason=str(error),
                            actor_terminal_admitted=False,
                            condition_used_for_admission=False,
                        )
                        raise
                    result = session.exec(action["command"])
                    commands.append(result)
                    if (
                        result.timed_out
                        or result.stdout_overflow
                        or result.stderr_overflow
                        or not result.stdout_complete
                        or not result.stderr_complete
                    ):
                        raise StopCampaign("INCOMPLETE", "Actor terminal trace is incomplete")
                    messages.append(
                        {
                            "role": "user",
                            "content": canonical(
                                {
                                    "command": action["command"],
                                    "cwd": "/work",
                                    "stdout_base64": base64.b64encode(result.stdout).decode(),
                                    "stderr_base64": base64.b64encode(result.stderr).decode(),
                                    "exit_code": result.exit_code,
                                }
                            ).decode(),
                        }
                    )
                if finish is None or not commands:
                    raise StopCampaign(
                        "INCOMPLETE",
                        "Subject exhausted its budget or finished without terminal evidence",
                    )
                after = snapshot(session)
                evidence.save(f"subjects/{session_id}-after.json", canonical(after))
                graded = grade_subject(condition, finish, before, after, members, trusted, commands)
                evidence.event("subject_grade", session=session_id, **graded)
                grades.append({"session": session_id, **graded})
            budget.remaining()
            if any(not row["evaluable"] for row in grades):
                status = "INCOMPLETE"
            else:
                status = "PASS" if all(x["passed"] for x in grades) and len(grades) == 2 else "FAIL"
            reason = (
                "Both mandatory conditions independently checked"
                if status == "PASS"
                else "The terminal profile cannot be completely evaluated"
                if status == "INCOMPLETE"
                else "A mandatory subject check failed"
            )
    except StopCampaign as error:
        status, reason = error.status, str(error)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        tarfile.TarError,
        zipfile.BadZipFile,
        KeyboardInterrupt,
    ) as error:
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
        "kind": "agent_blind_reproduction_observation_v1",
        "schema_version": 1,
        "role": "AUTOMATION",
        "scope": "AGENT_BLIND_TECHNICAL",
        "status": "NOT_RUN" if mode == "controls" and status == "PASS" else status,
        "run_kind": "CONTROL_FIXTURE_ONLY" if mode == "controls" else "DYNAMIC_AGENT",
        "control_status": status if mode == "controls" else None,
        "reason": reason,
        "subjects": grades,
        "trace_complete": complete_trace,
        "evidence_complete": evidence.complete,
        "cleanup_complete": cleanup_complete,
        "resources": {
            "requests": budget.requests,
            "commands": budget.commands,
            "direct_processes": budget.processes,
            "encoded_request_bytes": budget.request_bytes,
            "per_subject": budget.per_subject,
        },
        "campaign_monotonic_started": budget.started,
        "campaign_monotonic_deadline": budget.deadline,
        "elapsed_seconds_including_cleanup": budget.clock() - budget.started,
        "cleanup_monotonic_deadline": budget.cleanup_deadline,
        "new_research_attempts": 0,
        "external_human_gate": "PENDING",
        "external_human_counts": [0, 0],
        "M1": "DISABLED/notintegrated",
        "M2": "unsupported",
        "security": "NOT_PERFORMED",
        "not_general_environment_or_market_qualification": True,
    }
    evidence.save("observation.json", canonical(report), final=True)
    evidence.save(
        "evidence-manifest.json",
        canonical({"files": evidence.files, "complete": evidence.complete}),
        final=True,
    )
    return report, 0 if status == "PASS" else 2 if status in ("NOT_RUN", "INFRA_UNAVAILABLE") else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("controls", "campaign"), required=True)
    parser.add_argument("--kit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument(
        "--seconds", type=float, default=1200, help="Only tighten the frozen 1200s deadline"
    )
    args = parser.parse_args(argv)
    if args.mode == "campaign":
        print(json.dumps(execution_hold_report(), sort_keys=True, separators=(",", ":")))
        return 2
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
        print(
            json.dumps(
                {"error": {"code": "blind_controller_io_or_config", "type": type(error).__name__}}
            ),
            file=sys.stderr,
        )
        return 2
    finally:
        if previous_term is not None:
            signal.signal(signal.SIGTERM, previous_term)
    print(
        json.dumps(
            {
                "status": report["status"],
                "run_kind": report["run_kind"],
                "control_status": report["control_status"],
            },
            sort_keys=True,
        )
    )
    return code


if __name__ == "__main__":
    raise SystemExit(main())
