"""Qualify both installed preview profiles with bounded, recorded concurrency.

The command inventory is fixed here. The CLI accepts paths and revisions, never
caller-supplied commands. GitHub's existing 900 second job limit remains the
authoritative wall limit; every consumer retains its own original budget.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO, cast


@dataclass(frozen=True)
class PreviewCommand:
    profile: str
    name: str
    argv: tuple[str, ...]


def build_inventory(
    source_root: Path,
    core_python: Path,
    native_python: Path,
    unsupported_python: Path,
    wheel: Path,
    source_revision: str,
) -> tuple[PreviewCommand, ...]:
    """Return the original 17 core and 20 native consumers, in their old order."""
    scripts = source_root / "scripts"
    examples = source_root / "examples"
    core, native = str(core_python), str(native_python)
    core_steps: list[tuple[str, tuple[str, ...]]] = [
        ("smoke_distribution", ("--python", core)),
        (
            "smoke_evidence",
            (
                "--python",
                core,
                "--compatibility-report",
                "/tmp/legacy-compat-source-wheel-core.json",
                "--compatibility-records",
                "/tmp/legacy-compat-source-wheel-core-records",
            ),
        ),
        ("smoke_scenarios", ("--python", core)),
        (
            "smoke_search_plans",
            ("--python", core, "--report", "/tmp/search-plans-source-wheel.json"),
        ),
        (
            "smoke_search_execution",
            (
                "--python",
                core,
                "--report",
                "/tmp/search-execution-source-wheel-core.json",
                "--records-dir",
                "/tmp/search-execution-source-wheel-core-records",
            ),
        ),
        (
            "smoke_campaign_budgets",
            (
                "--python",
                core,
                "--report",
                "/tmp/campaign-budgets-source-wheel-core.json",
                "--records-dir",
                "/tmp/campaign-budgets-source-wheel-core-records",
            ),
        ),
        (
            "smoke_search_findings",
            (
                "--python",
                core,
                "--budget-report",
                "/tmp/campaign-budgets-source-wheel-core.json",
                "--budget-records",
                "/tmp/campaign-budgets-source-wheel-core-records",
                "--report",
                "/tmp/search-findings-source-wheel-core.json",
                "--records-dir",
                "/tmp/search-findings-source-wheel-core-records",
            ),
        ),
        (
            "smoke_search_evidence",
            (
                "--python",
                core,
                "--finding-report",
                "/tmp/search-findings-source-wheel-core.json",
                "--finding-records",
                "/tmp/search-findings-source-wheel-core-records",
                "--report",
                "/tmp/search-evidence-source-wheel-core.json",
                "--bundles-dir",
                "/tmp/search-evidence-source-wheel-core-bundles",
            ),
        ),
        (
            "smoke_confirmation",
            (
                "--python",
                core,
                "--report",
                "/tmp/confirmation-source-wheel.json",
                "--records-dir",
                "/tmp/confirmation-source-wheel-records",
            ),
        ),
        (
            "smoke_alpha",
            (
                "--python",
                core,
                "--wheel",
                str(wheel),
                "--corpus-root",
                str(examples / "alpha"),
                "--guide",
                str(source_root / "docs/alpha-reproduction.md"),
                "--runner",
                str(scripts / "reproduce_alpha.py"),
                "--source-revision",
                source_revision,
                "--report",
                "/tmp/alpha-source-wheel.json",
                "--records-dir",
                "/tmp/alpha-source-wheel-records",
            ),
        ),
        (
            "smoke_alpha_compatibility",
            (
                "--python",
                core,
                "--unsupported-python",
                str(unsupported_python),
                "--runner",
                str(scripts / "reproduce_alpha.py"),
                "--guide",
                str(source_root / "docs/alpha-reproduction.md"),
                "--report",
                "/tmp/alpha-compatibility-source-wheel.json",
                "--records-dir",
                "/tmp/alpha-compatibility-source-wheel-records",
            ),
        ),
        (
            "smoke_reduction",
            (
                "--python",
                core,
                "--corpus-root",
                str(examples / "alpha"),
                "--report",
                "/tmp/reduction-input-source-wheel.json",
                "--records-dir",
                "/tmp/reduction-input-source-wheel-records",
            ),
        ),
        ("smoke_queue_constraints", ("--python", core)),
        ("smoke_queue_execution", ("--python", core)),
        (
            "smoke_tagged_queue",
            ("--python", core, "--report", "/tmp/tagged-queue-source-wheel-core.json"),
        ),
        (
            "smoke_tagged_evidence",
            (
                "--python",
                core,
                "--verifier-python",
                core,
                "--core-only",
                "--report",
                "/tmp/tagged-pair-source-wheel-core.json",
                "--bundles-dir",
                "/tmp/tagged-pair-source-wheel-core-bundles",
            ),
        ),
        (
            "smoke_tagged_findings",
            (
                "--python",
                core,
                "--verifier-python",
                core,
                "--pairs-dir",
                "/tmp/tagged-pair-source-wheel-core-bundles",
                "--source-report",
                "/tmp/tagged-pair-source-wheel-core.json",
                "--report",
                "/tmp/tagged-findings-source-wheel-core.json",
                "--bundles-dir",
                "/tmp/tagged-findings-source-wheel-core-bundles",
            ),
        ),
    ]
    native_steps: list[tuple[str, tuple[str, ...]]] = [
        ("smoke_distribution", ("--python", native, "--native")),
        (
            "smoke_evidence",
            (
                "--python",
                native,
                "--native",
                "--compatibility-report",
                "/tmp/legacy-compat-source-wheel-native.json",
                "--compatibility-records",
                "/tmp/legacy-compat-source-wheel-native-records",
            ),
        ),
        ("smoke_scenarios", ("--python", native, "--native")),
        (
            "smoke_search_execution",
            (
                "--python",
                native,
                "--verifier-python",
                core,
                "--native",
                "--report",
                "/tmp/search-execution-source-wheel.json",
                "--records-dir",
                "/tmp/search-execution-source-wheel-records",
            ),
        ),
        (
            "smoke_campaign_budgets",
            (
                "--python",
                native,
                "--verifier-python",
                core,
                "--native",
                "--report",
                "/tmp/campaign-budgets-source-wheel.json",
                "--records-dir",
                "/tmp/campaign-budgets-source-wheel-records",
            ),
        ),
        (
            "smoke_search_findings",
            (
                "--python",
                native,
                "--verifier-python",
                core,
                "--native",
                "--budget-report",
                "/tmp/campaign-budgets-source-wheel.json",
                "--budget-records",
                "/tmp/campaign-budgets-source-wheel-records",
                "--report",
                "/tmp/search-findings-source-wheel.json",
                "--records-dir",
                "/tmp/search-findings-source-wheel-records",
            ),
        ),
        (
            "smoke_search_evidence",
            (
                "--python",
                core,
                "--finding-report",
                "/tmp/search-findings-source-wheel.json",
                "--finding-records",
                "/tmp/search-findings-source-wheel-records",
                "--report",
                "/tmp/search-evidence-source-wheel.json",
                "--bundles-dir",
                "/tmp/search-evidence-source-wheel-bundles",
            ),
        ),
        ("smoke_queue_constraints", ("--python", native)),
        (
            "smoke_queue_execution",
            ("--python", native, "--native", "--report", "/tmp/queue-source-wheel-execution.json"),
        ),
        (
            "smoke_reduction_execution",
            (
                "--python",
                native,
                "--verifier-python",
                core,
                "--report",
                "/tmp/reduction-execution-source-wheel.json",
                "--records-dir",
                "/tmp/reduction-execution-source-wheel-records",
            ),
        ),
        (
            "smoke_native_jobs",
            (
                "--python",
                native,
                "--verifier-python",
                core,
                "--report",
                "/tmp/native-jobs-source-wheel.json",
                "--records-dir",
                "/tmp/native-jobs-source-wheel-records",
            ),
        ),
        (
            "smoke_job_followups",
            (
                "--python",
                native,
                "--verifier-python",
                core,
                "--report",
                "/tmp/job-followups-source-wheel.json",
                "--records-dir",
                "/tmp/job-followups-source-wheel-records",
            ),
        ),
        (
            "smoke_reduction_search",
            (
                "--python",
                native,
                "--verifier-python",
                core,
                "--report",
                "/tmp/reduction-search-source-wheel.json",
                "--records-dir",
                "/tmp/reduction-search-source-wheel-records",
            ),
        ),
        (
            "smoke_reduction_comparison",
            (
                "--python",
                core,
                "--source-report",
                "/tmp/reduction-search-source-wheel.json",
                "--source-records",
                "/tmp/reduction-search-source-wheel-records",
                "--report",
                "/tmp/reduction-comparison-source-wheel.json",
                "--records-dir",
                "/tmp/reduction-comparison-source-wheel-records",
            ),
        ),
        (
            "smoke_jobs",
            (
                "--python",
                core,
                "--source-report",
                "/tmp/reduction-comparison-source-wheel.json",
                "--source-records",
                "/tmp/reduction-comparison-source-wheel-records",
                "--report",
                "/tmp/jobs-source-wheel.json",
                "--records-dir",
                "/tmp/jobs-source-wheel-records",
            ),
        ),
        (
            "smoke_tagged_queue",
            (
                "--python",
                native,
                "--native",
                "--report",
                "/tmp/tagged-queue-source-wheel-execution.json",
            ),
        ),
        (
            "smoke_tagged_evidence",
            (
                "--python",
                native,
                "--verifier-python",
                core,
                "--report",
                "/tmp/tagged-pair-source-wheel-evidence.json",
                "--bundles-dir",
                "/tmp/tagged-pair-source-wheel-bundles",
            ),
        ),
        (
            "smoke_tagged_findings",
            (
                "--python",
                core,
                "--verifier-python",
                core,
                "--pairs-dir",
                "/tmp/tagged-pair-source-wheel-bundles",
                "--source-report",
                "/tmp/tagged-pair-source-wheel-evidence.json",
                "--report",
                "/tmp/tagged-findings-source-wheel.json",
                "--bundles-dir",
                "/tmp/tagged-findings-source-wheel-bundles",
            ),
        ),
    ]
    commands = [
        PreviewCommand(profile, name, ("python3", str(scripts / f"{name}.py"), *arguments))
        for profile, definitions in (("core", core_steps), ("native", native_steps))
        for name, arguments in definitions
    ]
    commands.extend(
        PreviewCommand(
            "native", name, (native, "-I", str(scripts / f"{name}.py"), "--output", output)
        )
        for name, output in (
            ("qualify_queue_models", "/tmp/queue-source-wheel-qualification.json"),
            ("qualify_queue_semantics", "/tmp/queue-semantics-source-wheel.json"),
        )
    )
    return tuple(commands)


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _utc() -> str:
    return datetime.now(UTC).isoformat()


def _write_json(path: Path, value: object) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(_canonical(value))
    temporary.replace(path)


def _stream_record(root: Path, relative: str) -> dict[str, object]:
    body = (root / relative).read_bytes()
    return {"file": relative, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def _owned_processes(root_pid: int) -> list[tuple[int, int, int]]:
    """Snapshot owned Linux descendants, including consumers creating new sessions."""
    process_rows: dict[int, tuple[int, int, int]] = {}
    for candidate in Path("/proc").glob("[0-9]*/stat"):
        try:
            pid = int(candidate.parent.name)
            fields = candidate.read_text().rsplit(")", 1)[1].split()
            process_rows[pid] = (int(fields[1]), int(fields[2]), int(fields[19]))
        except (OSError, ValueError, IndexError):
            continue
    owned = {root_pid}
    while True:
        added = {pid for pid, row in process_rows.items() if row[0] in owned} - owned
        if not added:
            break
        owned.update(added)
    return [
        (pid, process_rows[pid][1], process_rows[pid][2]) for pid in owned if pid in process_rows
    ]


def _signal_owned(
    process: subprocess.Popen[bytes], owned: list[tuple[int, int, int]], signum: int
) -> None:
    groups: set[int] = set()
    for pid, group, started in owned:
        try:
            fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
            if int(fields[19]) == started and os.getpgid(pid) == group:
                groups.add(group)
        except (OSError, ValueError, IndexError):
            continue
    if process.poll() is None:
        with suppress(ProcessLookupError):
            if os.getpgid(process.pid) == process.pid:
                groups.add(process.pid)
    for group in groups:
        with suppress(ProcessLookupError):
            os.killpg(group, signum)


def run_qualification(
    inventory: tuple[PreviewCommand, ...],
    *,
    output_root: Path,
    source_root: Path,
    source_revision: str,
    source_head: str | None = None,
) -> dict[str, object]:
    """Run independent profiles concurrently; preserve serial dependencies within each."""
    source_head = source_revision if source_head is None else source_head
    if not re.fullmatch(r"[0-9a-f]{40}", source_revision) or not re.fullmatch(
        r"[0-9a-f]{40}", source_head
    ):
        raise ValueError("Source revisions must be exact Git SHAs")
    seen: set[tuple[str, str]] = set()
    if not inventory:
        raise ValueError("Empty command inventory")
    for command in inventory:
        key = (command.profile, command.name)
        if (
            command.profile not in ("core", "native")
            or not re.fullmatch(r"[A-Za-z0-9_-]+", command.name)
            or key in seen
            or not command.argv
            or any(
                not isinstance(argument, str) or not argument or "\x00" in argument
                for argument in command.argv
            )
        ):
            raise ValueError("Invalid or duplicate preview command")
        seen.add(key)
    output_root.mkdir(parents=True, exist_ok=False)
    inventory_body = _canonical(
        {
            "source_revision": source_revision,
            "source_head": source_head,
            "source_root": str(source_root),
            "commands": [
                {"profile": c.profile, "name": c.name, "argv": list(c.argv)} for c in inventory
            ],
        }
    )
    (output_root / "inventory.json").write_bytes(inventory_body)
    inventory_sha = hashlib.sha256(inventory_body).hexdigest()
    cancelled = threading.Event()
    forwarding = threading.Lock()
    active_lock = threading.Lock()
    active = 0
    peak = 0
    received_signals: list[int] = []

    def marker(value: dict[str, object]) -> None:
        with forwarding:
            sys.stdout.buffer.write(_canonical(value))
            sys.stdout.buffer.flush()

    def pump(stream: BinaryIO, destination: Path, forwarded: BinaryIO, errors: list[str]) -> None:
        try:
            with destination.open("wb") as preserved:
                while line := stream.readline():
                    preserved.write(line)
                    preserved.flush()
                    with forwarding:
                        forwarded.write(line)
                        forwarded.flush()
        except OSError as error:
            errors.append(type(error).__name__)
        finally:
            stream.close()

    def receive(signum: int, _frame: object) -> None:
        received_signals.append(signum)
        cancelled.set()

    handlers: dict[int, object] = {}
    if threading.current_thread() is threading.main_thread():
        for signum in (signal.SIGINT, signal.SIGTERM):
            handlers[signum] = signal.getsignal(signum)
            signal.signal(signum, receive)

    profiles: list[dict[str, object]] = []
    for profile in ("core", "native"):
        selected = [c for c in inventory if c.profile == profile]
        if not selected:
            continue
        (output_root / profile).mkdir()
        rows: list[dict[str, object]] = []
        for index, command in enumerate(selected, 1):
            stdout = f"{profile}/{index:03d}-{command.name}.stdout.bin"
            stderr = f"{profile}/{index:03d}-{command.name}.stderr.bin"
            (output_root / stdout).touch()
            (output_root / stderr).touch()
            rows.append(
                {
                    "profile": profile,
                    "name": command.name,
                    "index": index,
                    "argv": list(command.argv),
                    "status": "NOT_RUN",
                    "returncode": None,
                    "started_at": None,
                    "completed_at": None,
                    "started_monotonic_ns": None,
                    "completed_monotonic_ns": None,
                    "elapsed_ns": None,
                    "stdout": _stream_record(output_root, stdout),
                    "stderr": _stream_record(output_root, stderr),
                }
            )
        profiles.append(
            {
                "profile": profile,
                "status": "RUNNING",
                "commands": rows,
                "trace_file": f"{profile}/profile.json",
            }
        )
    report: dict[str, object] = {
        "format_id": "tickwitness.preview-qualification.v1",
        "status": "RUNNING",
        "source_revision": source_revision,
        "source_head": source_head,
        "source_root": str(source_root),
        "cwd": str(Path.cwd()),
        "inventory_sha256": inventory_sha,
        "max_parallel": 2,
        "profile_count": len(profiles),
        "started_at": _utc(),
        "started_monotonic_ns": time.monotonic_ns(),
        "profiles": profiles,
        "commands": [
            row
            for profile in profiles
            for row in cast(list[dict[str, object]], profile["commands"])
        ],
        "job_wall_limit_seconds": 900,
        "job_wall_limit_authority": "existing_github_job_timeout_no_new_cohort_clock",
    }
    report["complete"] = False
    _write_json(output_root / "report.json", report)

    def cohort(profile: dict[str, object]) -> None:
        nonlocal active, peak
        rows = cast(list[dict[str, object]], profile["commands"])
        failed = False
        events = output_root / str(profile["profile"]) / "events.jsonl"
        for row in rows:
            if failed or cancelled.is_set():
                row["not_run_reason"] = (
                    "CANCELLED" if cancelled.is_set() else "PREVIOUS_COMMAND_FAILED"
                )
                continue
            row.update(
                status="RUNNING", started_at=_utc(), started_monotonic_ns=time.monotonic_ns()
            )
            event = {
                "kind": "preview_command_begin_v1",
                "profile": row["profile"],
                "name": row["name"],
                "index": row["index"],
                "argv": row["argv"],
                "at": row["started_at"],
                "monotonic_ns": row["started_monotonic_ns"],
                "source_revision": source_revision,
                "source_head": source_head,
                "inventory_sha256": inventory_sha,
            }
            with events.open("ab") as stream:
                stream.write(_canonical(event))
            marker(event)
            readers: list[threading.Thread] = []
            stream_errors: list[str] = []
            process: subprocess.Popen[bytes] | None = None
            stdout = cast(dict[str, object], row["stdout"])
            stderr = cast(dict[str, object], row["stderr"])
            try:
                process = subprocess.Popen(
                    cast(list[str], row["argv"]),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    start_new_session=True,
                )
                row.update(pid=process.pid, process_group=process.pid)
                with active_lock:
                    active += 1
                    peak = max(peak, active)
                assert process.stdout is not None and process.stderr is not None
                for source, target, forwarded in (
                    (process.stdout, str(stdout["file"]), sys.stdout.buffer),
                    (process.stderr, str(stderr["file"]), sys.stderr.buffer),
                ):
                    thread = threading.Thread(
                        target=pump, args=(source, output_root / target, forwarded, stream_errors)
                    )
                    thread.start()
                    readers.append(thread)
                while process.poll() is None:
                    if cancelled.wait(0.05):
                        owned = _owned_processes(process.pid)
                        _signal_owned(process, owned, signal.SIGTERM)
                        with suppress(subprocess.TimeoutExpired):
                            process.wait(timeout=2)
                        _signal_owned(process, owned, signal.SIGKILL)
                        process.wait(timeout=5)
                        row["owned_groups_cleanup_requested"] = True
                        break
                row["returncode"] = process.wait()
                row["status"] = (
                    "CANCELLED"
                    if cancelled.is_set()
                    else ("PASS" if process.returncode == 0 else "FAILED")
                )
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                row.update(status="FAILED", launch_error=type(error).__name__)
                if process is not None and process.poll() is None:
                    owned = _owned_processes(process.pid)
                    _signal_owned(process, owned, signal.SIGKILL)
                    process.wait(timeout=5)
            finally:
                for thread in readers:
                    thread.join()
                if stream_errors:
                    row.update(status="FAILED", stream_errors=stream_errors)
                if process is not None:
                    with active_lock:
                        active -= 1
                row.update(completed_at=_utc(), completed_monotonic_ns=time.monotonic_ns())
                row["elapsed_ns"] = cast(int, row["completed_monotonic_ns"]) - cast(
                    int, row["started_monotonic_ns"]
                )
                row["stdout"] = _stream_record(output_root, str(stdout["file"]))
                row["stderr"] = _stream_record(output_root, str(stderr["file"]))
                end = {
                    "kind": "preview_command_end_v1",
                    "profile": row["profile"],
                    "name": row["name"],
                    "index": row["index"],
                    "at": row["completed_at"],
                    "monotonic_ns": row["completed_monotonic_ns"],
                    "elapsed_ns": row["elapsed_ns"],
                    "returncode": row["returncode"],
                    "status": row["status"],
                    "stdout": row["stdout"],
                    "stderr": row["stderr"],
                    "source_revision": source_revision,
                    "source_head": source_head,
                    "inventory_sha256": inventory_sha,
                }
                with events.open("ab") as stream:
                    stream.write(_canonical(end))
                marker(end)
                failed = row["status"] != "PASS"
                _write_json(output_root / str(profile["trace_file"]), profile)
        profile["status"] = "CANCELLED" if cancelled.is_set() else ("FAILED" if failed else "PASS")
        _write_json(output_root / str(profile["trace_file"]), profile)

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(cohort, profile) for profile in profiles]
            for profile, future in zip(profiles, futures, strict=True):
                try:
                    future.result()
                except Exception as error:
                    profile.update(status="FAILED", orchestration_error=type(error).__name__)
                    for row in cast(list[dict[str, object]], profile["commands"]):
                        if row["status"] == "RUNNING":
                            row.update(status="FAILED", failure_reason="ORCHESTRATION_ERROR")
                        elif row["status"] == "NOT_RUN":
                            row["not_run_reason"] = "PREVIOUS_COMMAND_FAILED"
                    _write_json(output_root / str(profile["trace_file"]), profile)
    finally:
        for signum, previous in handlers.items():
            signal.signal(signum, cast(signal.Handlers, previous))
        report.update(
            completed_at=_utc(),
            completed_monotonic_ns=time.monotonic_ns(),
            max_observed_parallel=peak,
            received_signals=received_signals,
        )
        report["elapsed_ns"] = cast(int, report["completed_monotonic_ns"]) - cast(
            int, report["started_monotonic_ns"]
        )
        report["status"] = (
            "CANCELLED"
            if cancelled.is_set()
            else ("PASS" if all(p["status"] == "PASS" for p in profiles) else "FAILED")
        )
        report["complete"] = report["status"] == "PASS"
        _write_json(output_root / "report.json", report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--core-python", required=True, type=Path)
    parser.add_argument("--native-python", required=True, type=Path)
    parser.add_argument("--unsupported-python", required=True, type=Path)
    parser.add_argument("--wheel", required=True, type=Path)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--source-head")
    parser.add_argument("--output-root", required=True, type=Path)
    args = parser.parse_args()
    inventory = build_inventory(
        args.source_root,
        args.core_python,
        args.native_python,
        args.unsupported_python,
        args.wheel,
        args.source_revision,
    )
    report = run_qualification(
        inventory,
        output_root=args.output_root,
        source_root=args.source_root,
        source_revision=args.source_revision,
        source_head=args.source_head,
    )
    return 0 if report["status"] == "PASS" else 130 if report["status"] == "CANCELLED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
