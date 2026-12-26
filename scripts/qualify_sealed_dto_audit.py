"""One-shot owner-private source DTO audit; no operation runs on import.

The public CLI/SDK and all old converters are deliberately outside this harness.
Only the separately admitted private workflow may call the supervisor. Worker
processes receive no token or input-transfer key.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import resource
import signal
import stat
import sys
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from sealed_dto_audit_custody import (
    CHUNK,
    MIB,
    AuditHarnessError,
    Children,
    Scratch,
    bounded_timer,
    canonical,
    directory,
    extract_exact,
    hash_file,
    inflate,
    new_file,
    open_read,
    pack_reports,
    read_file,
    remaining,
    require,
    require_authenticated_cms,
    snapshot,
    strict_json,
    write_chunk,
    write_json,
)

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_SHA256 = "db839977113c2da6f7d9e300c6ea5ecd68434bc3561d12f55f248baafb07677c"
OLD_MANIFEST_SHA256 = "d5e17d1358926808000ca33305d3931035c3dd6b66d2311eb11b4d2194e1904c"
ACTUAL_PROFILE = "sealed-bitmex-XBT_USDT-source-v2-20260701-0000-0010"
ACTUAL_INPUTS = {
    "source-events.jsonl": {
        "bytes": 7199395,
        "sha256": "6bd2ffb03e7c7efde8a7631ee3d6e9960d389a4d0ed5a912f248764857f84cd5",
    },
    "dispositions.jsonl": {
        "bytes": 15178575,
        "sha256": "a8b9992fc4377125fa16c9ff2089c2e1825bb6e578370b01dcd343ab3aab8c15",
    },
}
SYNTHETIC_PROFILE = "synthetic-private-control-v1"
SYNTHETIC_INPUTS = {
    "source-events.jsonl": {
        "bytes": 699,
        "sha256": "80d984c37d76cf6db2520f242aaa1c28804881cc12b3ca35289b0e4038b409f6",
    },
    "dispositions.jsonl": {
        "bytes": 743,
        "sha256": "f9924ad1a61106ece1660ccc0768a53bb06ef0bcf37cd66da349277c07672c3e",
    },
}
REPOSITORY = "Darrenus/tickwitness-private-validation"
WORKFLOW = ".github/workflows/source-dto-audit.yml"
CUTOFF = "2026-12-27T19:00:00Z"
TRANSFER_CERT = "research/spikes/source_dto_audit/transfer.cert.pem"
RETURN_CERT = "research/spikes/tardis_sample/recipient.cert.pem"
CERT_PINS = {
    TRANSFER_CERT: "139870b1eca060d9d7ccf4cddb21f706e4829d8e92cfaeb9685c227c9d425a84",
    RETURN_CERT: "1da3f76da5e5abd90318462378815e0bcb741539bb2199d4addfe0b52a3ee38f",
}
ROUTES = tuple(
    "https://api.github.com/repos/"
    + REPOSITORY
    + "/actions/workflows/source-dto-audit.yml/runs?branch="
    + branch
    + "&event=workflow_dispatch&per_page=100&page=1"
    for branch in ("source-audit-controls", "source-audit-run")
)
SOURCE_MANIFEST = "protected-source-manifest.json"
EXPECTED_LIMITS = {
    str(resource.RLIMIT_CPU): [60, 60],
    str(resource.RLIMIT_AS): [1024 * MIB, 1024 * MIB],
    str(resource.RLIMIT_NOFILE): [32, 32],
    str(resource.RLIMIT_CORE): [0, 0],
    str(resource.RLIMIT_FSIZE): [MIB, MIB],
}
ADMISSION_FIELDS = {
    "schema",
    "mode",
    "contract_sha256",
    "public_source",
    "harness_source",
    "source_manifest_sha256",
    "old_delivery_manifest_sha256",
    "input_profile",
    "packet",
    "inputs",
    "control",
    "credential_cutoff_utc",
}
PACKET_FIELDS = {
    "commit",
    "blob",
    "path",
    "cipher_bytes",
    "cipher_sha256",
    "gzip_bytes",
    "gzip_sha256",
    "tar_bytes",
    "tar_sha256",
    "manifest_bytes",
    "manifest_sha256",
}
REQUIRED_SOURCE = {
    "src/tickwitness/__init__.py",
    "src/tickwitness/domain/__init__.py",
    "src/tickwitness/domain/data_evidence/__init__.py",
    "src/tickwitness/domain/data_evidence/events.py",
    "src/tickwitness/domain/data_evidence/sealed_dto_audit.py",
    "src/tickwitness/application/__init__.py",
    "src/tickwitness/application/sealed_dto_audit.py",
    "scripts/qualify_sealed_dto_audit.py",
    "scripts/sealed_dto_audit_custody.py",
    "research/contracts/sealed-source-dto-audit-v1.json",
    "research/spikes/source_dto_audit/synthetic-source-events.jsonl",
    "research/spikes/source_dto_audit/synthetic-dispositions.jsonl",
    WORKFLOW,
    TRANSFER_CERT,
    RETURN_CERT,
}
OPTIONAL_SOURCE = {
    "docs/contracts/sealed-source-dto-audit-v1.md",
    "docs/planning/sealed-source-dto-audit-2026-12-26.md",
    "docs/adr/0075-read-only-sealed-dto-admissibility.md",
    "tests/domain/test_sealed_dto_audit_domain.py",
    "tests/application/test_sealed_dto_audit_application.py",
    "tests/test_sealed_dto_audit_admission.py",
    "tests/test_sealed_dto_audit_custody.py",
    "tests/test_sealed_dto_audit_crypto.py",
    "LICENSE",
    "NOTICE",
}


def matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def safe_code(exc):
    return exc.code if isinstance(exc, AuditHarnessError) else "INTERNAL_FAILURE"


def parse_admission(raw, expected_sha):
    require(isinstance(raw, str) and 0 < len(raw.encode()) <= 32768, "ADMISSION_LIMIT")
    require(matches(r"[0-9a-f]{64}", expected_sha), "ADMISSION_HASH")
    require(hashlib.sha256(raw.encode()).hexdigest() == expected_sha, "ADMISSION_HASH")
    value = strict_json(raw)
    require(isinstance(value, dict) and set(value) == ADMISSION_FIELDS, "ADMISSION_SHAPE")
    require(value["schema"] == "tickwitness.sealed-dto-audit-admission/v1", "ADMISSION_SCHEMA")
    require(value["mode"] in {"controls", "actual"}, "ADMISSION_MODE")
    require(value["contract_sha256"] == CONTRACT_SHA256, "CONTRACT_PIN")
    require(value["old_delivery_manifest_sha256"] == OLD_MANIFEST_SHA256, "OLD_MANIFEST_PIN")
    require(value["credential_cutoff_utc"] == CUTOFF, "CREDENTIAL_CUTOFF")
    for key in ("public_source", "harness_source"):
        require(matches(r"[0-9a-f]{40}", value[key]), "SOURCE_IDENTITY")
    require(matches(r"[0-9a-f]{64}", value["source_manifest_sha256"]), "SOURCE_MANIFEST_HASH")
    inputs = value["inputs"]
    require(isinstance(inputs, dict) and set(inputs) == set(ACTUAL_INPUTS), "INPUT_SHAPE")
    for entry in inputs.values():
        require(isinstance(entry, dict) and set(entry) == {"bytes", "sha256"}, "INPUT_SHAPE")
        require(type(entry["bytes"]) is int and 0 < entry["bytes"] <= 16 * MIB, "INPUT_LIMIT")
        require(matches(r"[0-9a-f]{64}", entry["sha256"]), "INPUT_HASH")
    require(sum(entry["bytes"] for entry in inputs.values()) <= 24 * MIB, "INPUT_LIMIT")
    if value["mode"] == "actual":
        require(value["input_profile"] == ACTUAL_PROFILE and inputs == ACTUAL_INPUTS, "ACTUAL_PINS")
        control = value["control"]
        require(
            isinstance(control, dict)
            and set(control) == {"run_id", "cipher_sha256", "ack_sha256", "ack_verified"},
            "CONTROL_SHAPE",
        )
        require(type(control["run_id"]) is int and control["run_id"] > 0, "CONTROL_ID")
        require(control["ack_verified"] is True, "CONTROL_ACK")
        require(
            all(matches(r"[0-9a-f]{64}", control[key]) for key in ("cipher_sha256", "ack_sha256")),
            "CONTROL_ACK",
        )
    else:
        require(value["control"] is None, "CONTROL_SHAPE")
        require(
            value["input_profile"] == SYNTHETIC_PROFILE and inputs == SYNTHETIC_INPUTS,
            "SYNTHETIC_PINS",
        )
    packet = value["packet"]
    require(isinstance(packet, dict) and set(packet) == PACKET_FIELDS, "PACKET_SHAPE")
    require(packet["path"] == "input.cms", "PACKET_PATH")
    for key in ("commit", "blob"):
        require(matches(r"[0-9a-f]{40}", packet[key]), "PACKET_IDENTITY")
    for prefix, cap in (
        ("cipher", 32 * MIB),
        ("gzip", 24 * MIB),
        ("tar", 24 * MIB),
        ("manifest", 32768),
    ):
        require(
            type(packet[prefix + "_bytes"]) is int and 0 < packet[prefix + "_bytes"] <= cap,
            "PACKET_LIMIT",
        )
        require(matches(r"[0-9a-f]{64}", packet[prefix + "_sha256"]), "PACKET_HASH")
    return value


def environment(admission, env):
    branch = "source-audit-controls" if admission["mode"] == "controls" else "source-audit-run"
    fixed = {
        "GITHUB_REPOSITORY": REPOSITORY,
        "GITHUB_ACTOR": "Darrenus",
        "GITHUB_TRIGGERING_ACTOR": "Darrenus",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_REF": "refs/heads/" + branch,
        "GITHUB_WORKFLOW_REF": REPOSITORY + "/" + WORKFLOW + "@refs/heads/" + branch,
        "TW_AUDIT_PRIVATE": "true",
        "GITHUB_SHA": admission["harness_source"],
    }
    require(all(env.get(key) == expected for key, expected in fixed.items()), "ENVIRONMENT")
    require(matches(r"[1-9][0-9]{0,19}", env.get("GITHUB_RUN_ID", "")), "RUN_ID")
    require(env.get("TW_PACKET_COMMIT") == admission["packet"]["commit"], "PACKET_CHECKOUT_REF")
    return int(env["GITHUB_RUN_ID"])


def verify_source_manifest(admission, deadline, root=ROOT):
    raw = read_file(root / SOURCE_MANIFEST, 65536, deadline)
    require(
        hashlib.sha256(raw).hexdigest() == admission["source_manifest_sha256"],
        "SOURCE_MANIFEST_PIN",
    )
    value = strict_json(raw)
    require(
        isinstance(value, dict) and set(value) == {"schema", "public_source", "files"},
        "SOURCE_MANIFEST",
    )
    require(value["schema"] == "tickwitness.sealed-dto-audit-source/v1", "SOURCE_MANIFEST")
    require(value["public_source"] == admission["public_source"], "PUBLIC_SOURCE")
    rows = value["files"]
    require(isinstance(rows, list) and 1 <= len(rows) <= 64, "SOURCE_FILES")
    seen = set()
    total = 0
    for row in rows:
        require(isinstance(row, dict) and set(row) == {"path", "bytes", "sha256"}, "SOURCE_ROW")
        name = row["path"]
        require(name in REQUIRED_SOURCE | OPTIONAL_SOURCE, "SOURCE_PATH_NOT_ALLOWED")
        require(matches(r"[A-Za-z0-9_./-]{1,240}", name), "SOURCE_PATH")
        require(
            not PurePosixPath(name).is_absolute()
            and all(part not in {"", ".", ".."} for part in name.split("/")),
            "SOURCE_PATH",
        )
        require(name not in seen and name != SOURCE_MANIFEST, "SOURCE_PATH")
        require(type(row["bytes"]) is int and 0 <= row["bytes"] <= 4 * MIB, "SOURCE_BYTES")
        require(matches(r"[0-9a-f]{64}", row["sha256"]), "SOURCE_HASH")
        hash_file(root / name, 4 * MIB, deadline, {"bytes": row["bytes"], "sha256": row["sha256"]})
        total += row["bytes"]
        require(total <= 8 * MIB, "SOURCE_TOTAL")
        seen.add(name)
    require(seen >= REQUIRED_SOURCE, "IMPORT_CLOSURE_MISSING")
    workflows = {
        item.relative_to(root).as_posix()
        for item in (root / ".github/workflows").rglob("*")
        if item.is_file()
    }
    require(workflows == {WORKFLOW}, "HARNESS_WORKFLOWS")
    for name, digest in CERT_PINS.items():
        hash_file(root / name, 1497, deadline, {"bytes": 1497, "sha256": digest})
    hash_file(
        root / "research/contracts/sealed-source-dto-audit-v1.json",
        65536,
        deadline,
        {"bytes": 31719, "sha256": CONTRACT_SHA256},
    )
    return {"files": len(rows), "bytes": total, "sha256": hashlib.sha256(raw).hexdigest()}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def registry(route, token, deadline):
    require(route in ROUTES and isinstance(token, str) and bool(token), "REGISTRY_AUTHORITY")
    stop = min(deadline, time.monotonic() + 10)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(
        route,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "TickWitness-sealed-dto-audit",
        },
    )
    with bounded_timer(stop), opener.open(request, timeout=remaining(stop)) as response:
        require(response.status == 200 and not response.headers.get("Link"), "REGISTRY_INCOMPLETE")
        raw = bytearray()
        while True:
            remaining(stop)
            chunk = response.read(min(CHUNK, 2 * MIB - len(raw) + 1))
            if not chunk:
                break
            raw.extend(chunk)
            require(len(raw) <= 2 * MIB, "REGISTRY_LIMIT")
    return strict_json(raw), {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def validate_registries(admission, run_id, controls, executions):
    def rows(payload, branch):
        require(isinstance(payload, dict), "REGISTRY_SHAPE")
        count, items = payload.get("total_count"), payload.get("workflow_runs")
        require(
            type(count) is int
            and isinstance(items, list)
            and 0 <= count <= 100
            and len(items) == count,
            "REGISTRY_INCOMPLETE",
        )
        seen = set()
        for row in items:
            require(isinstance(row, dict), "REGISTRY_ROW")
            require(
                {
                    "id",
                    "event",
                    "head_branch",
                    "path",
                    "repository",
                    "actor",
                    "run_attempt",
                    "head_sha",
                    "status",
                    "conclusion",
                    "created_at",
                    "updated_at",
                }
                <= set(row),
                "REGISTRY_ROW_INCOMPLETE",
            )
            ident = row.get("id")
            require(type(ident) is int and ident > 0 and ident not in seen, "REGISTRY_ID")
            seen.add(ident)
            require(
                row.get("event") == "workflow_dispatch"
                and row.get("head_branch") == branch
                and row.get("path") == WORKFLOW,
                "REGISTRY_SCOPE",
            )
            repo, actor = row.get("repository"), row.get("actor")
            require(
                isinstance(repo, dict)
                and repo.get("full_name") == REPOSITORY
                and repo.get("private") is True,
                "REGISTRY_REPOSITORY",
            )
            require(isinstance(actor, dict) and actor.get("login") == "Darrenus", "REGISTRY_ACTOR")
            require(
                type(row.get("run_attempt")) is int and row["run_attempt"] >= 1, "REGISTRY_ATTEMPT"
            )
            require(matches(r"[0-9a-f]{40}", row.get("head_sha")), "REGISTRY_SOURCE")
            try:
                created = datetime.strptime(row["created_at"], "%Y-%m-%dT%H:%M:%SZ")
                updated = datetime.strptime(row["updated_at"], "%Y-%m-%dT%H:%M:%SZ")
            except (ValueError, TypeError):
                raise AuditHarnessError("REGISTRY_TIME") from None
            require(created <= updated, "REGISTRY_TIME")
        return items

    prior, actual = rows(controls, "source-audit-controls"), rows(executions, "source-audit-run")
    if admission["mode"] == "controls":
        require(
            not actual and len(prior) == 1 and prior[0]["id"] == run_id,
            "CONTROL_CONSUMED_OR_AMBIGUOUS",
        )
        current = prior[0]
    else:
        require(len(actual) == 1 and actual[0]["id"] == run_id, "ACTUAL_CONSUMED_OR_AMBIGUOUS")
        current = actual[0]
        selected = [row for row in prior if row["id"] == admission["control"]["run_id"]]
        require(len(selected) == 1, "CONTROL_NOT_FOUND")
        control = selected[0]
        require(
            control["head_sha"] == admission["harness_source"]
            and control["run_attempt"] == 1
            and control.get("status") == "completed"
            and control.get("conclusion") == "success",
            "CONTROL_NOT_QUALIFIED",
        )
        try:
            created = datetime.strptime(current["created_at"], "%Y-%m-%dT%H:%M:%SZ")
            completed = datetime.strptime(control["updated_at"], "%Y-%m-%dT%H:%M:%SZ")
        except (KeyError, ValueError, TypeError):
            raise AuditHarnessError("REGISTRY_TIME") from None
        require(completed < created and control["id"] != run_id, "CONTROL_NOT_PRIOR")
    require(
        current["head_sha"] == admission["harness_source"] and current["run_attempt"] == 1,
        "CURRENT_SOURCE_ATTEMPT",
    )
    require(
        current.get("status") == "in_progress" and current.get("conclusion") is None,
        "CURRENT_NOT_RUNNING",
    )
    return {
        "control_rows": len(prior),
        "execution_rows": len(actual),
        "run_id": run_id,
        "attempt": 1,
    }


def input_manifest(admission):
    return {
        "schema": "tickwitness.sealed-dto-audit-input/v1",
        "contract_sha256": CONTRACT_SHA256,
        "old_delivery_manifest_sha256": OLD_MANIFEST_SHA256,
        "source_v2_profile": ACTUAL_PROFILE,
        "input_profile": admission["input_profile"],
        "inputs": admission["inputs"],
    }


def input_snapshot(inputs, admission, deadline):
    result = {}
    for name, expected in admission["inputs"].items():
        path = inputs / name
        with open_read(path) as stream:
            require(not (os.fstat(stream.fileno()).st_mode & 0o222), "INPUT_WRITABLE")
        result[name] = hash_file(path, expected["bytes"], deadline, expected)
        result[name]["snapshot"] = list(snapshot(path.stat()))
    return result


def _alarm(_number, _frame):
    raise AuditHarnessError("DEADLINE")


def _cancel(_number, _frame):
    raise AuditHarnessError("CANCELLED")


def worker_limits():
    required = (
        (resource.RLIMIT_CPU, 60),
        (resource.RLIMIT_AS, 1024 * MIB),
        (resource.RLIMIT_NOFILE, 32),
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_FSIZE, MIB),
    )
    result = {}
    for key, cap in required:
        resource.setrlimit(key, (cap, cap))
        effective = resource.getrlimit(key)
        require(effective == (cap, cap), "RESOURCE_SETTING_FAILED")
        result[str(key)] = list(effective)
    return result


def reference_environment():
    return sys.platform == "linux" and sys.version_info[:2] == (3, 12)


def job_window(env, started):
    value = env.get("TW_AUDIT_JOB_STARTED_EPOCH", "")
    require(matches(r"[1-9][0-9]{8,12}", value), "JOB_START_CLOCK")
    now = time.time()
    age = now - int(value)
    require(0 <= age < 360, "JOB_START_CLOCK")
    available = 360 - age
    job_end = time.monotonic() + available
    deadline = min(started + 240, job_end - 30)
    return (
        deadline,
        job_end,
        {
            "basis": "FIRST_STEP_OBSERVED_NOT_PLATFORM_START_GUARANTEE",
            "job_started_epoch": value,
            "job_remaining_milliseconds_at_entry": int(available * 1000),
            "data_window_milliseconds": int((deadline - started) * 1000),
            "upload_reserve_seconds": 30,
        },
    )


def install_worker_guard(root):
    """Trusted M0 audit restrictions; this does not claim hostile-code isolation."""
    pure_modules = {
        "tickwitness",
        "tickwitness.domain",
        "tickwitness.domain.data_evidence",
        "tickwitness.domain.data_evidence.events",
        "tickwitness.domain.data_evidence.sealed_dto_audit",
        "tickwitness.application",
        "tickwitness.application.sealed_dto_audit",
    }
    forbidden_modules = {
        "ctypes",
        "_ctypes",
        "cffi",
        "nautilus_trader",
        "multiprocessing",
        "socket",
        "subprocess",
        "requests",
        "urllib",
        "http",
        "ssl",
        "asyncio",
    }
    allowed_files = {
        root / "inputs/source-events.jsonl",
        root / "inputs/dispositions.jsonl",
        root / "inputs/input-manifest.json",
    }
    writable = {root / "private/audit.json", root / "private/effective-limits.json"}
    library = Path(sys.base_prefix).resolve()
    source = (ROOT / "src").resolve()
    sys.dont_write_bytecode = True

    def audit(event, args):
        if event.startswith(("socket.", "subprocess.", "ctypes.")) or event in {
            "os.fork",
            "os.forkpty",
            "os.posix_spawn",
            "os.exec",
            "os.system",
            "os.kill",
            "os.killpg",
            "os.putenv",
            "resource.setrlimit",
        }:
            raise AuditHarnessError("WORKER_AUTHORITY_DENIED")
        if event == "import":
            name = args[0]
            if isinstance(name, str) and (
                name.split(".")[0] in forbidden_modules
                or (name.startswith("tickwitness") and name not in pure_modules)
            ):
                raise AuditHarnessError("WORKER_IMPORT_DENIED")
        if event == "open":
            filename, _mode, flags = args
            if isinstance(filename, int):
                return
            require(isinstance(filename, (str, bytes, os.PathLike)), "WORKER_FILE_DENIED")
            path = Path(os.fsdecode(filename)).resolve(strict=False)
            writing = bool(
                flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            )
            if writing:
                require(path in writable, "WORKER_FILE_DENIED")
            else:
                require(
                    path in allowed_files
                    or path.is_relative_to(source)
                    or path.is_relative_to(library),
                    "WORKER_FILE_DENIED",
                )
        if event in {"os.remove", "os.rmdir", "os.rename", "os.link", "os.symlink", "os.truncate"}:
            raise AuditHarnessError("WORKER_FILE_DENIED")

    sys.addaudithook(audit)


class OwnedReadPort:
    """One regular nofollow descriptor; at most one excess byte is ever delivered."""

    def __init__(self, path, expected, factory):
        self.stream = open_read(path)
        self.used = False
        self.expected = expected
        self.observed = 0
        self.factory = factory
        try:
            require(os.fstat(self.stream.fileno()).st_size == expected, "INPUT_SIZE")
        except BaseException:
            self.stream.close()
            raise

    def _snapshot(self):
        value = os.fstat(self.stream.fileno())
        require(
            stat.S_ISREG(value.st_mode)
            and value.st_uid == os.getuid()
            and value.st_nlink == 1
            and not (value.st_mode & 0o222),
            "UNSAFE_WORKER_INPUT",
        )
        return self.factory(
            str(value.st_dev), str(value.st_ino), value.st_size, str(value.st_mtime_ns)
        )

    def initial_snapshot(self):
        return self._snapshot()

    def final_snapshot(self):
        return self._snapshot()

    def chunks(self):
        require(not self.used, "SECOND_SEMANTIC_PASS")
        self.used = True
        while True:
            value = self.stream.read(min(CHUNK, self.expected - self.observed + 1))
            if not value:
                return
            self.observed += len(value)
            yield value
            if self.observed > self.expected:
                return


def worker(root, stop, request_sha, mode):
    """Private child only: limit before importing the protected pure package."""
    effective = worker_limits()
    require(reference_environment(), "REFERENCE_ENVIRONMENT")
    remaining(stop)
    signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, remaining(stop))
    install_worker_guard(root)
    sys.path.insert(0, str(ROOT / "src"))
    from tickwitness.application.sealed_dto_audit import (
        SealedDtoSnapshot,
        inspect_sealed_dto_audit,
        inspect_synthetic_dto_audit,
    )
    from tickwitness.domain.data_evidence.sealed_dto_audit import SyntheticDtoAuditBinding

    ports = []
    try:
        manifest = strict_json(read_file(root / "inputs/input-manifest.json", 32768, stop))
        for name in ("source-events.jsonl", "dispositions.jsonl"):
            ports.append(
                OwnedReadPort(
                    root / "inputs" / name, manifest["inputs"][name]["bytes"], SealedDtoSnapshot
                )
            )
        events, dispositions = ports
        if mode == "actual":
            inspection = inspect_sealed_dto_audit(events, dispositions, request_sha256=request_sha)
        else:
            pins = manifest["inputs"]
            binding = SyntheticDtoAuditBinding(
                manifest["input_profile"],
                pins["source-events.jsonl"]["bytes"],
                pins["source-events.jsonl"]["sha256"],
                pins["dispositions.jsonl"]["bytes"],
                pins["dispositions.jsonl"]["sha256"],
            )
            inspection = inspect_synthetic_dto_audit(
                events, dispositions, binding=binding, request_sha256=request_sha
            )
        raw = inspection.canonical_bytes
        require(len(raw) <= MIB, "REPORT_LIMIT")
        account = Scratch()
        path = root / "private/audit.json"
        with new_file(path, account, "output") as output:
            write_chunk(output, path, raw, 0, MIB, account, stop, "output")
            os.fsync(output.fileno())
        write_json(
            root / "private/effective-limits.json",
            {
                "limits": effective,
                "mode": mode,
                "completion": inspection.document["completion"],
                "inspection_id": inspection.inspection_id,
            },
            65536,
            account,
            stop,
            "output",
        )
        return 0
    finally:
        for port in ports:
            port.stream.close()


def supervise(output, cipher, admission, request_sha, env, *, started, window=None):
    # The real main entry passes its pre-admission origin and already fixed job
    # window. An explicit test caller must also supply an origin; none is reset.
    require(0 <= time.monotonic() - started < 240, "DEADLINE")
    deadline, job_end, job_clock = window if window is not None else job_window(env, started)
    entry_permitted = job_end - time.monotonic() >= 270
    credential_remaining = (
        datetime.strptime(CUTOFF, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC) - datetime.now(UTC)
    ).total_seconds()
    protected_deadline = min(deadline - 50, started + credential_remaining)
    account, children = Scratch(), Children()
    state = {
        "schema": "tickwitness.sealed-dto-audit-supervisor/v1",
        "mode": admission["mode"],
        "request_sha256": request_sha,
        "contract_sha256": CONTRACT_SHA256,
        "status": "REFUSED",
        "error": None,
        "actual_attempt_consumed": admission["mode"] == "actual",
        "semantic_attempts": 0,
        "cleanup_complete": False,
        "return_complete": False,
        "ACK": "PENDING",
        "M1": "DISABLED",
        "model": "PAUSED",
        "external_human": "0/0 PENDING",
        "AWS_actions": 0,
    }
    owned = False
    before = None
    posthash_attempted = False
    state["input_unchanged"] = "UNKNOWN"
    state["job_clock"] = job_clock
    old_handlers = {}
    try:
        require(reference_environment(), "REFERENCE_ENVIRONMENT")
        run_id = environment(admission, env)
        remaining(protected_deadline)
        require(output.is_absolute() and not output.exists(), "OUTPUT_EXISTS")
        directory(output.parent)
        output.mkdir(mode=0o700)
        owned = True
        for name in ("inputs", "private", "public"):
            (output / name).mkdir(mode=0o700)
        children.attach_journal(output / "children.journal.jsonl", account, deadline)
        for number, handler in (
            (signal.SIGALRM, _alarm),
            (signal.SIGTERM, _cancel),
            (signal.SIGINT, _cancel),
        ):
            old_handlers[number] = signal.signal(number, handler)
        signal.setitimer(signal.ITIMER_REAL, remaining(protected_deadline))
        state["source"] = verify_source_manifest(admission, protected_deadline)
        require(entry_permitted, "JOB_REMAINING_ADMISSION")
        head = children.run(
            "git",
            [
                "/usr/bin/git",
                "-C",
                str(ROOT),
                "-c",
                "core.hooksPath=/dev/null",
                "-c",
                "core.fsmonitor=false",
                "rev-parse",
                "HEAD",
            ],
            protected_deadline,
            cleanup_deadline=deadline,
        )
        require(head == (admission["harness_source"] + "\n").encode(), "HARNESS_CHECKOUT")
        controls, controls_receipt = registry(
            ROUTES[0], env.get("GITHUB_TOKEN", ""), protected_deadline
        )
        executions, executions_receipt = registry(
            ROUTES[1], env.get("GITHUB_TOKEN", ""), protected_deadline
        )
        state["admission"] = validate_registries(admission, run_id, controls, executions)
        state["registry_receipts"] = [controls_receipt, executions_receipt]
        packet = admission["packet"]
        require(cipher.name == "input.cms", "PACKET_PATH")
        require(
            read_file(cipher.parent / ".git/HEAD", 128, protected_deadline)
            == (packet["commit"] + "\n").encode(),
            "PACKET_CHECKOUT",
        )
        cipher_receipt = hash_file(
            cipher,
            32 * MIB,
            protected_deadline,
            {"bytes": packet["cipher_bytes"], "sha256": packet["cipher_sha256"]},
        )
        account.reserve(cipher, cipher_receipt["bytes"], "staging")
        require_authenticated_cms(cipher, protected_deadline)
        with open_read(cipher) as stream:
            blob = hashlib.sha1(usedforsecurity=False)
            blob.update(("blob " + str(packet["cipher_bytes"]) + "\x00").encode())
            while chunk := stream.read(CHUNK):
                remaining(protected_deadline)
                blob.update(chunk)
        require(blob.hexdigest() == packet["blob"], "PACKET_BLOB")
        key_text = env.get("TW_AUDIT_TRANSFER_KEY", "")
        require(isinstance(key_text, str) and 0 < len(key_text) <= 32768, "TRANSFER_KEY_LIMIT")
        key = output / "transfer.key.pem"
        key_raw = key_text.encode("ascii")
        with new_file(key, account, "metadata") as stream:
            write_chunk(stream, key, key_raw, 0, 32768, account, protected_deadline, "metadata")
        compressed, archive = output / "input.gz", output / "input.tar"
        with open_read(cipher) as source, new_file(compressed, account, "staging") as target:
            children.run(
                "decrypt",
                [
                    "/usr/bin/openssl",
                    "cms",
                    "-decrypt",
                    "-binary",
                    "-inform",
                    "DER",
                    "-inkey",
                    str(key),
                    "-passin",
                    "pass:",
                ],
                protected_deadline,
                source=source,
                target=(target, compressed, "staging"),
                cap=24 * MIB,
                account=account,
                cleanup_deadline=deadline,
            )
            os.fsync(target.fileno())
        account.remove(key)
        hash_file(
            compressed,
            24 * MIB,
            protected_deadline,
            {"bytes": packet["gzip_bytes"], "sha256": packet["gzip_sha256"]},
        )
        inflate(
            compressed,
            archive,
            {"bytes": packet["tar_bytes"], "sha256": packet["tar_sha256"]},
            account,
            protected_deadline,
        )
        account.remove(compressed)
        members = dict(admission["inputs"])
        members["input-manifest.json"] = {
            "bytes": packet["manifest_bytes"],
            "sha256": packet["manifest_sha256"],
        }
        extract_exact(archive, output / "inputs", members, account, protected_deadline)
        account.remove(archive)
        manifest = strict_json(
            read_file(output / "inputs/input-manifest.json", 32768, protected_deadline)
        )
        require(manifest == input_manifest(admission), "INPUT_MANIFEST")
        before = input_snapshot(output / "inputs", admission, protected_deadline)
        worker_stop = min(time.monotonic() + 120, protected_deadline)
        account.reserve(output / "private/audit.json", MIB, "output")
        account.reserve(output / "private/effective-limits.json", 65536, "output")
        state["semantic_attempts"] = 1
        launcher = (
            "import sys;sys.dont_write_bytecode=True;sys.path.insert(0,sys.argv[1]);"
            "import qualify_sealed_dto_audit as q;raise SystemExit(q.main(sys.argv[2:]))"
        )
        children.run(
            "worker",
            [
                sys.executable,
                "-I",
                "-c",
                launcher,
                str(ROOT / "scripts"),
                "--internal-worker",
                str(output),
                "--stop",
                str(worker_stop),
                "--request-sha256",
                request_sha,
                "--mode",
                admission["mode"],
            ],
            worker_stop,
            cleanup_deadline=deadline,
        )
        posthash_attempted = True
        after = input_snapshot(output / "inputs", admission, protected_deadline)
        require(before == after, "INPUT_CHANGED")
        state["input_unchanged"] = "VERIFIED"
        report_raw = read_file(output / "private/audit.json", MIB, deadline)
        report = strict_json(report_raw)
        require(
            isinstance(report, dict)
            and report.get("format_id") == "tickwitness.sealed-spot-dto-audit.v1"
            and report.get("request_sha256") == request_sha
            and report.get("contract_sha256") == CONTRACT_SHA256,
            "WORKER_REPORT",
        )
        require(report.get("completion") in {"COMPLETE", "REFUSED", "INCOMPLETE"}, "WORKER_REPORT")
        require(report.get("input_profile") == admission["input_profile"], "WORKER_PROFILE")
        if report["completion"] == "COMPLETE":
            require(
                report.get("input_immutability", {}).get("status") == "VERIFIED",
                "WORKER_IMMUTABILITY",
            )
        evidence = strict_json(read_file(output / "private/effective-limits.json", 65536, deadline))
        require(
            isinstance(evidence, dict)
            and set(evidence) == {"limits", "mode", "completion", "inspection_id"},
            "EFFECTIVE_LIMITS",
        )
        require(
            evidence["limits"] == EXPECTED_LIMITS
            and evidence["mode"] == admission["mode"]
            and evidence["completion"] == report["completion"]
            and evidence["inspection_id"] == hashlib.sha256(report_raw).hexdigest(),
            "EFFECTIVE_LIMITS",
        )
        state["status"] = report["completion"]
        state["input_snapshot_verified"] = True
    except BaseException as exc:
        state["error"] = safe_code(exc)
        state["status"] = "INCOMPLETE" if state["semantic_attempts"] else "REFUSED"
    finally:
        if owned:
            try:
                remaining(deadline)
                signal.setitimer(signal.ITIMER_REAL, remaining(deadline))
                # All child scopes are already reaped before any input/key deletion.
                require(
                    all(row["reaped"] and row["group_absent"] for row in children.receipts),
                    "CHILD_NOT_REAPED",
                )
                if before is not None and not posthash_attempted:
                    posthash_attempted = True
                    try:
                        after = input_snapshot(output / "inputs", admission, protected_deadline)
                        state["input_unchanged"] = "VERIFIED" if before == after else "CHANGED"
                    except BaseException:
                        state["input_unchanged"] = "UNKNOWN"
                for name in list(account.files):
                    path = Path(name)
                    if path == children.journal_path:
                        continue
                    if (
                        path.is_relative_to(output / "private")
                        and not path.exists()
                        and not path.is_symlink()
                    ):
                        account.files.pop(name)
                    elif path == cipher or not path.is_relative_to(output / "private"):
                        account.remove(path)
                require(not any((output / "inputs").iterdir()), "INPUT_CLEANUP")
                require(not (output / "transfer.key.pem").exists(), "KEY_CLEANUP")
                state["cleanup_complete"] = True
                state["children"] = children.receipts
                state["phase"] = "PRE_RETURN_ENCRYPTION"
                state["child_journal"] = [dict(row) for row in children.journal]
                state["managed_reserved_peak_bytes"] = account.peak
                state["managed_observed_peak_bytes"] = account.observed_peak
                state["write_failures"] = account.write_failures
                state["plaintext_stdio_bytes"] = account.stdio_output_bytes
                state["elapsed_milliseconds"] = int((time.monotonic() - started) * 1000)
                write_json(
                    output / "private/supervisor.json", state, MIB, account, deadline, "output"
                )
                reports = sorted((output / "private").iterdir())
                require(
                    all(
                        path.name in {"audit.json", "effective-limits.json", "supervisor.json"}
                        for path in reports
                    ),
                    "RETURN_ALLOWLIST",
                )
                for path in reports:
                    account.reserve(path, path.stat().st_size, "output")
                inventory = output / "return-inventory.json"
                pack_reports(reports, inventory, account, deadline)
                target = output / "public/evidence.cms"
                with open_read(inventory) as source, new_file(target, account, "return") as stream:
                    children.run(
                        "encrypt",
                        [
                            "/usr/bin/openssl",
                            "cms",
                            "-encrypt",
                            "-binary",
                            "-outform",
                            "DER",
                            "-aes-256-gcm",
                            str(ROOT / RETURN_CERT),
                        ],
                        deadline,
                        source=source,
                        target=(stream, target, "return"),
                        cap=8 * MIB,
                        account=account,
                    )
                    os.fsync(stream.fileno())
                for path in [*reports, inventory]:
                    account.remove(path)
                if children.journal_path is not None:
                    account.remove(children.journal_path)
                seal = hash_file(target, 8 * MIB, deadline)
                state["return_complete"] = True
                write_json(
                    output / "public/seal.json",
                    {"schema": "tickwitness.sealed-dto-audit-cipher-seal/v1", **seal},
                    65536,
                    account,
                    deadline,
                )
                write_json(
                    output / "public/summary.json",
                    {
                        "schema": state["schema"],
                        "mode": state["mode"],
                        "status": state["status"],
                        "error": state["error"],
                        "request_sha256": request_sha,
                        "contract_sha256": CONTRACT_SHA256,
                        "semantic_attempts": state["semantic_attempts"],
                        "M1": "DISABLED",
                        "model": "PAUSED",
                        "external_human": "0/0 PENDING",
                    },
                    65536,
                    account,
                    deadline,
                )
                require(
                    not any((output / "private").iterdir())
                    and not any((output / "inputs").iterdir()),
                    "PLAINTEXT_REMAINS",
                )
                account.stock()
                account.reserve(output / "public/finalizer.json", 131072, "metadata")
                finalizer = {
                    "schema": "tickwitness.sealed-dto-audit-finalizer/v1",
                    "cleanup_complete": True,
                    "input_unchanged": state["input_unchanged"],
                    "plaintext_inputs_absent": True,
                    "transfer_key_absent": True,
                    "plaintext_reports_absent": True,
                    "all_children_reaped_and_groups_absent": all(
                        row["reaped"] and row["group_absent"] for row in children.receipts
                    ),
                    "children": children.receipts,
                    "child_journal": [dict(row) for row in children.journal],
                    "managed_reserved_peak_bytes": account.peak,
                    "managed_observed_peak_before_finalizer_bytes": account.observed_peak,
                    "plaintext_stdio_bytes": account.stdio_output_bytes,
                    "write_failures": account.write_failures,
                    "elapsed_before_finalizer_milliseconds": int(
                        (time.monotonic() - started) * 1000
                    ),
                    "request_sha256": request_sha,
                    "ACK": "PENDING",
                    "secret_revocation": "OWNER_READBACK_REQUIRED",
                    "workflow_disabled": "OWNER_READBACK_REQUIRED",
                }
                write_json(output / "public/finalizer.json", finalizer, 131072, account, deadline)
            except BaseException as exc:
                state["return_complete"] = False
                state["return_error"] = safe_code(exc)
        signal.setitimer(signal.ITIMER_REAL, 0)
        for number, handler in old_handlers.items():
            signal.signal(number, handler)
    print(
        canonical(
            {
                "status": state["status"],
                "error": state["error"],
                "return_complete": state["return_complete"],
                "ACK": "PENDING",
            }
        ).decode()
    )
    return 0 if state["status"] == "COMPLETE" and state["return_complete"] else 2


def run_public_synthetic_canaries(root):
    """Separate public mechanism probes, never invoked by the private supervisor.

    At most thirteen children, three seconds each and sixty seconds shared. Small
    canary limits are literal child code, not an override of the actual profile.
    Unsupported platforms report that fact instead of claiming qualification.
    """
    if sys.platform != "linux":
        return {"status": "UNSUPPORTED_PLATFORM", "children": 0, "cases": []}
    directory(root)
    require(not any(root.iterdir()), "CANARY_ROOT_NOT_EMPTY")
    suite_stop = time.monotonic() + 60
    guard_prefix = (
        "sys.path.insert(0,sys.argv[2])\n"
        "import qualify_sealed_dto_audit as q\n"
        "from pathlib import Path\n"
        "q.install_worker_guard(Path(sys.argv[1]).parent)\n"
    )

    def denied(statement, code):
        return (
            guard_prefix
            + "try:\n "
            + statement
            + "\nexcept q.AuditHarnessError as e:\n assert e.code=='"
            + code
            + "'\nelse:\n raise SystemExit(7)"
        )

    cases = (
        ("normal", "assert resource.getrlimit(resource.RLIMIT_NOFILE)==(16,16)", None),
        ("cpu", "while True: pass", "CHILD_FAILED"),
        ("wall", "time.sleep(10)", "DEADLINE"),
        (
            "address_space",
            (
                "try:\n bytearray(256*1024*1024)\nexcept MemoryError:\n pass\n"
                "else:\n raise SystemExit(7)"
            ),
            None,
        ),
        (
            "descriptors",
            (
                "files=[]\ntry:\n for _ in range(32): files.append(open(os.devnull))\n"
                "except OSError as e:\n assert e.errno==24\nelse:\n raise SystemExit(7)"
            ),
            None,
        ),
        (
            "file_size",
            (
                "signal.signal(signal.SIGXFSZ,signal.SIG_IGN)\n"
                "f=open(sys.argv[1],'wb',buffering=0)\nf.write(b'x'*128)\n"
                "try:\n f.write(b'y')\nexcept OSError as e:\n assert e.errno==27\n"
                "else:\n raise SystemExit(7)"
            ),
            None,
        ),
        ("stdio", "os.write(1,b'x'*65537)", "CHILD_STDIO_LIMIT"),
        ("cancel", "os.kill(os.getpid(),signal.SIGTERM)", "CHILD_FAILED"),
        (
            "failure_cleanup",
            "open(sys.argv[1],'wb').write(b'synthetic')\nraise SystemExit(7)",
            "CHILD_FAILED",
        ),
        (
            "guard_socket",
            denied("q.sys.modules['socket'].socket()", "WORKER_AUTHORITY_DENIED"),
            None,
        ),
        (
            "guard_process",
            denied(
                "q.sys.modules['subprocess'].Popen([sys.executable,'-I','-c','pass'])",
                "WORKER_AUTHORITY_DENIED",
            ),
            None,
        ),
        ("guard_native_import", denied("__import__('ctypes')", "WORKER_IMPORT_DENIED"), None),
        ("guard_file", denied("open(q.ROOT/'README.md').read()", "WORKER_FILE_DENIED"), None),
    )
    require(len(cases) <= 16, "CANARY_BUDGET")
    results = []
    prefix = (
        "import os,resource,signal,sys,time\n"
        "sys.dont_write_bytecode=True\n"
        "resource.setrlimit(resource.RLIMIT_CPU,(1,1))\n"
        "resource.setrlimit(resource.RLIMIT_AS,(64*1024*1024,64*1024*1024))\n"
        "resource.setrlimit(resource.RLIMIT_NOFILE,(16,16))\n"
        "resource.setrlimit(resource.RLIMIT_CORE,(0,0))\n"
        "resource.setrlimit(resource.RLIMIT_FSIZE,(128,128))\n"
    )
    for label, body, expected in cases:
        remaining(suite_stop)
        case_stop = min(suite_stop, time.monotonic() + 3)
        process_stop = case_stop - 0.75
        child = Children()
        observed = None
        path = root / "synthetic-canary.tmp"
        try:
            child.run(
                "worker",
                [sys.executable, "-I", "-c", prefix + body, str(path), str(ROOT / "scripts")],
                process_stop,
                cleanup_deadline=case_stop,
            )
        except BaseException as exc:
            observed = safe_code(exc)
        finally:
            path.unlink(missing_ok=True)
        require(not any(root.iterdir()), "CANARY_CLEANUP")
        require(len(child.used) == 1, "CANARY_CHILD_COUNT")
        exit_ok = True
        if label in {"cpu", "cancel", "failure_cleanup"}:
            expected_exit = {
                "cpu": -signal.SIGKILL,
                "cancel": -signal.SIGTERM,
                "failure_cleanup": 7,
            }[label]
            exit_ok = child.receipts[0]["exit"] == expected_exit
        results.append(
            {
                "case": label,
                "expected": expected,
                "observed": observed,
                "passed": observed == expected and exit_ok,
                "children": child.receipts,
            }
        )
    return {
        "status": "PASS" if all(row["passed"] for row in results) else "FAIL",
        "children": len(results),
        "cases": results,
    }


def main(argv=None):
    started = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--internal-worker", type=Path)
    parser.add_argument("--stop", type=float)
    parser.add_argument("--request-sha256")
    parser.add_argument("--mode", choices=("actual", "controls"))
    args = parser.parse_args(argv)
    try:
        if args.internal_worker is not None:
            require(
                args.stop is not None
                and matches(r"[0-9a-f]{64}", args.request_sha256)
                and args.mode is not None,
                "WORKER_ARGUMENTS",
            )
            return worker(args.internal_worker, args.stop, args.request_sha256, args.mode)
        require(args.output is not None and args.input is not None, "SUPERVISOR_ARGUMENTS")
        window = job_window(os.environ, started)
        with bounded_timer(window[0]):
            raw = os.environ.get("TW_AUDIT_ADMISSION_JSON", "")
            digest = os.environ.get("TW_AUDIT_ADMISSION_SHA256", "")
            admission = parse_admission(raw, digest)
        return supervise(
            args.output,
            args.input,
            admission,
            digest,
            os.environ,
            started=started,
            window=window,
        )
    except BaseException as exc:
        print(canonical({"status": "REFUSED", "error": safe_code(exc), "ACK": "PENDING"}).decode())
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
