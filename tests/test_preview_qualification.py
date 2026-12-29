"""Independent command inventory and real subprocess checks for CI qualification."""

import hashlib
import importlib.util
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "qualify_preview.py"
SPEC = importlib.util.spec_from_file_location("preview_qualification_under_test", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
preview = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = preview
SPEC.loader.exec_module(preview)
REVISION = "a" * 40
HEAD = "b" * 40
BASELINE = ROOT / "tests" / "fixtures" / "preview_qualification_baseline_v1.json"


def command(profile, name, program):
    return preview.PreviewCommand(profile, name, (sys.executable, "-c", program))


def run(inventory, tmp_path):
    output = tmp_path / "evidence"
    result = preview.run_qualification(
        tuple(inventory),
        output_root=output,
        source_root=tmp_path,
        source_revision=REVISION,
        source_head=HEAD,
    )
    return result, output


def profile(result, name):
    return next(row for row in result["profiles"] if row["profile"] == name)


def inventory_paths(tmp_path):
    source = tmp_path / "actual source with spaces"
    source.mkdir()
    wheel = tmp_path / "dist" / "tickwitness-0.2.0.dev0-py3-none-any.whl"
    wheel.parent.mkdir()
    wheel.write_bytes(b"original non-executed inventory fixture")
    return (
        source,
        tmp_path / "core" / "bin" / "python",
        tmp_path / "native" / "bin" / "python",
        tmp_path / "unsupported" / "bin" / "python",
        wheel,
    )


def test_every_original_verification_argv_and_dependency_order_is_retained(tmp_path):
    baseline = json.loads(BASELINE.read_bytes())
    assert baseline["format_id"] == "tickwitness.preview-qualification-baseline.v1"
    assert baseline["source_revision"] == "0f1326a34d15b66d3a96384945d05a03053b91b8"
    assert baseline["workflow_sha256"] == (
        "cbb1c8c36a8573d78e22ae5187dfe0738f83bad517d41780e5765e0a9feb125c"
    )
    assert len(baseline["core"]) == 17
    assert len(baseline["native"]) == 20
    source, core, native, unsupported, wheel = inventory_paths(tmp_path)
    actual = preview.build_inventory(source, core, native, unsupported, wheel, REVISION)
    assert len(actual) == 37
    replacements = {
        "$TW_SOURCE": str(source),
        "/tmp/tickwitness-preview-core/bin/python": str(core),
        "/tmp/tickwitness-preview-native/bin/python": str(native),
        "/tmp/tickwitness-preview-unsupported/bin/python": str(unsupported),
        "${{ github.sha }}": REVISION,
        "dist/*.whl": str(wheel),
    }
    expected = []
    for cohort in ("core", "native"):
        for line in baseline[cohort]:
            argv = []
            for token in shlex.split(line):
                for old, new in replacements.items():
                    token = token.replace(old, new)
                argv.append(token)
            script = next(token for token in argv if "/scripts/" in token)
            expected.append((cohort, Path(script).stem, tuple(argv)))
    assert [(item.profile, item.name, item.argv) for item in actual] == expected


def test_core_and_native_interpreters_keep_their_original_roles(tmp_path):
    source, core, native, unsupported, wheel = inventory_paths(tmp_path)
    actual = preview.build_inventory(source, core, native, unsupported, wheel, REVISION)
    core_commands = [item for item in actual if item.profile == "core"]
    native_commands = [item for item in actual if item.profile == "native"]
    assert all(item.argv[0] == "python3" for item in core_commands)
    assert all("--native" not in item.argv for item in core_commands)
    for item in core_commands:
        assert item.argv[item.argv.index("--python") + 1] == str(core)
    compatibility = next(item for item in core_commands if item.name == "smoke_alpha_compatibility")
    assert compatibility.argv[compatibility.argv.index("--unsupported-python") + 1] == str(
        unsupported
    )
    core_consumers = {
        "smoke_search_evidence",
        "smoke_reduction_comparison",
        "smoke_jobs",
        "smoke_tagged_findings",
    }
    for item in native_commands[:-2]:
        expected_python = core if item.name in core_consumers else native
        assert item.argv[item.argv.index("--python") + 1] == str(expected_python)
    assert [(item.name, item.argv[:2]) for item in native_commands[-2:]] == [
        ("qualify_queue_models", (str(native), "-I")),
        ("qualify_queue_semantics", (str(native), "-I")),
    ]


def test_workflow_keeps_the_same_jobs_cap_and_prepares_environments_before_overlap():
    workflow = (ROOT / ".github" / "workflows" / "engineering.yml").read_text()
    jobs = workflow.split("\njobs:\n", 1)[1]
    assert re.findall(r"^  ([a-z][a-z0-9-]*):$", jobs, re.MULTILINE) == [
        "quality",
        "tests",
        "inspection-macos",
        "distribution",
        "native-replay",
        "job-controls",
        "preview-artifacts",
        "engineering",
    ]
    start = workflow.index("\n  preview-artifacts:\n")
    end = workflow.index("\n  engineering:\n", start)
    preview_job = workflow[start:end]
    assert "timeout-minutes: 15" in preview_job
    entry = preview_job.index("scripts/qualify_preview.py")
    for setup in (
        "uv venv /tmp/tickwitness-preview-core --python 3.12",
        "uv venv /tmp/tickwitness-preview-native --python 3.12",
        "uv venv /tmp/tickwitness-preview-unsupported --python 3.9",
        "uv pip install --python /tmp/tickwitness-preview-core/bin/python --no-index --no-deps",
        "--only-binary nautilus-trader --require-hashes",
        'python3 "$TW_SOURCE/scripts/check_docs.py"',
    ):
        assert preview_job.index(setup) < entry
    assert preview_job.index("sha256sum --check SHA256SUMS", entry) > entry
    assert "preview-qualification-" in preview_job


def test_both_profiles_overlap_but_each_dependency_chain_remains_serial(tmp_path):
    ready = {name: tmp_path / f"{name}.ready" for name in ("core", "native")}
    inventory = []
    for cohort, other in (("core", "native"), ("native", "core")):
        first = (
            "from pathlib import Path; import time; "
            f"Path({str(ready[cohort])!r}).write_text('ready'); "
            "deadline=time.monotonic()+5; "
            f"other=Path({str(ready[other])!r}); "
            "\nwhile not other.exists() and time.monotonic()<deadline: time.sleep(0.01)"
            "\nassert other.exists(), 'other profile never overlapped'"
        )
        second = (
            "from pathlib import Path; "
            f"assert Path({str(ready[cohort])!r}).read_text()=='ready'; "
            f"Path({str(tmp_path / (cohort + '.second'))!r}).write_text('done')"
        )
        inventory.extend((command(cohort, "barrier", first), command(cohort, "second", second)))
    result, output = run(inventory, tmp_path)
    assert result["status"] == "PASS"
    assert result["max_parallel"] == 2
    assert [item["profile"] for item in result["profiles"]] == ["core", "native"]
    first_rows = []
    for cohort in ("core", "native"):
        group = profile(result, cohort)
        assert group["status"] == "PASS"
        assert [row["index"] for row in group["commands"]] == [1, 2]
        assert [row["name"] for row in group["commands"]] == ["barrier", "second"]
        first, second = group["commands"]
        assert first["completed_monotonic_ns"] <= second["started_monotonic_ns"]
        assert (tmp_path / f"{cohort}.second").read_text() == "done"
        first_rows.append(first)
        assert json.loads((output / group["trace_file"]).read_bytes())["status"] == "PASS"
    core, native = first_rows
    assert core["started_monotonic_ns"] < native["completed_monotonic_ns"]
    assert native["started_monotonic_ns"] < core["completed_monotonic_ns"]
    assert json.loads((output / "report.json").read_bytes())["status"] == "PASS"


def test_stream_bytes_and_timings_bind_each_actual_command(tmp_path):
    stdout, stderr = b"original\x00stdout\xff\n", b"original\xfewarning\n"
    program = (
        "import sys; "
        f"sys.stdout.buffer.write({stdout!r}); sys.stdout.buffer.flush(); "
        f"sys.stderr.buffer.write({stderr!r}); sys.stderr.buffer.flush()"
    )
    result, output = run(
        [command("core", "bytes", program), command("native", "other", "print('native')")],
        tmp_path,
    )
    row = profile(result, "core")["commands"][0]
    assert row["status"] == "PASS" and row["returncode"] == 0
    assert result["source_revision"] == REVISION
    assert len(result["inventory_sha256"]) == 64
    assert row["started_at"] and row["completed_at"]
    assert row["started_monotonic_ns"] <= row["completed_monotonic_ns"]
    assert row["elapsed_ns"] == row["completed_monotonic_ns"] - row["started_monotonic_ns"]
    for stream, expected in (("stdout", stdout), ("stderr", stderr)):
        record = row[stream]
        assert not Path(record["file"]).is_absolute()
        assert (output / record["file"]).resolve().is_relative_to(output.resolve())
        assert (output / record["file"]).read_bytes() == expected
        assert record["bytes"] == len(expected)
        assert record["sha256"] == hashlib.sha256(expected).hexdigest()


def test_one_failed_profile_cannot_be_hidden_by_other_success(tmp_path):
    forbidden = tmp_path / "must-not-run"
    native_done = tmp_path / "native-finished"
    result, output = run(
        [
            command("core", "fails", "import sys; print('failure evidence'); sys.exit(7)"),
            command(
                "core", "dependent", f"from pathlib import Path; Path({str(forbidden)!r}).touch()"
            ),
            command(
                "native",
                "succeeds",
                f"from pathlib import Path; Path({str(native_done)!r}).write_text('done')",
            ),
        ],
        tmp_path,
    )
    assert result["status"] == "FAILED"
    assert profile(result, "native")["status"] == "PASS"
    assert native_done.read_text() == "done"
    core = profile(result, "core")
    assert core["status"] == "FAILED"
    assert [row["status"] for row in core["commands"]] == ["FAILED", "NOT_RUN"]
    assert core["commands"][0]["returncode"] == 7
    skipped = core["commands"][1]
    assert skipped["returncode"] is None
    assert skipped["not_run_reason"] == "PREVIOUS_COMMAND_FAILED"
    assert skipped["started_monotonic_ns"] is None
    assert skipped["completed_monotonic_ns"] is None
    assert not forbidden.exists()
    assert (output / skipped["stdout"]["file"]).read_bytes() == b""
    assert (output / skipped["stderr"]["file"]).read_bytes() == b""


def test_launch_failure_has_evidence_and_does_not_hide_the_other_profile(tmp_path):
    missing = preview.PreviewCommand("core", "missing", (str(tmp_path / "missing-program"),))
    result, output = run([missing, command("native", "available", "print('available')")], tmp_path)
    assert result["status"] == "FAILED"
    assert profile(result, "native")["status"] == "PASS"
    row = profile(result, "core")["commands"][0]
    assert row["status"] == "FAILED"
    assert row["returncode"] is None
    assert row["launch_error"] == "FileNotFoundError"
    assert row["stdout"]["bytes"] == 0
    assert row["stderr"]["bytes"] == 0
    assert (output / row["stderr"]["file"]).is_file()


@pytest.mark.parametrize("invalid", ["profile", "name", "duplicate", "empty_argv"])
def test_invalid_inventory_refuses_before_any_process_is_launched(tmp_path, invalid):
    marker = tmp_path / "launched"
    valid = command("core", "first", f"from pathlib import Path; Path({str(marker)!r}).touch()")
    fields = {
        "profile": ("third", "third", (sys.executable, "-c", "pass")),
        "name": ("native", "../outside", (sys.executable, "-c", "pass")),
        "duplicate": ("core", "first", (sys.executable, "-c", "pass")),
        "empty_argv": ("native", "empty", ()),
    }[invalid]
    with pytest.raises(ValueError):
        bad = preview.PreviewCommand(*fields)
        run([valid, bad], tmp_path)
    assert not marker.exists()


def test_empty_inventory_cannot_produce_a_vacuous_pass(tmp_path):
    with pytest.raises(ValueError):
        run([], tmp_path)


@pytest.mark.parametrize("field", ["source_revision", "source_head"])
def test_bad_source_identity_refuses_before_launch(tmp_path, field):
    marker = tmp_path / "launched"
    args = {"source_revision": REVISION, "source_head": HEAD, field: "not-a-revision"}
    with pytest.raises(ValueError):
        preview.run_qualification(
            (command("core", "first", f"from pathlib import Path; Path({str(marker)!r}).touch()"),),
            output_root=tmp_path / "evidence",
            source_root=tmp_path,
            **args,
        )
    assert not marker.exists()


@pytest.mark.skipif(os.name != "posix", reason="Exercises owned POSIX process-group cleanup")
@pytest.mark.parametrize(
    "escaped",
    [
        False,
        pytest.param(
            True,
            marks=pytest.mark.skipif(
                sys.platform != "linux", reason="Exercises Linux descendant-session observation"
            ),
        ),
    ],
)
def test_cancellation_stops_both_owned_commands_and_preserves_terminal_evidence(tmp_path, escaped):
    output = tmp_path / "cancel-evidence"
    ready = [tmp_path / f"{name}.pid" for name in ("core", "native")]
    descendant_ready = [tmp_path / f"{name}.descendant.pid" for name in ("core", "native")]
    forbidden = tmp_path / "cancelled-dependent-must-not-run"
    forbidden_program = f"from pathlib import Path; Path({str(forbidden)!r}).touch()"
    program = f"""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location('cancel_preview', {str(SCRIPT)!r})
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
commands = []
for cohort, pidfile, descendant_pid in zip(
    ('core', 'native'), {list(map(str, ready))!r}, {list(map(str, descendant_ready))!r}
):
    child = (
        'import os,time,subprocess,sys; from pathlib import Path; '
        'Path(' + repr(pidfile) + ').write_text(str(os.getpid())); '
    )
    if {escaped!r}:
        descendant = (
            'import os,time; from pathlib import Path; '
            'Path(' + repr(descendant_pid) + ').write_text(str(os.getpid())); time.sleep(30)'
        )
        child += 'subprocess.Popen([sys.executable,"-c",' + repr(descendant)
        child += '],start_new_session=True); '
    child += 'time.sleep(30)'
    commands.append(module.PreviewCommand(cohort, 'sleeping', (sys.executable, '-c', child)))
commands.append(module.PreviewCommand(
    'core', 'after_cancel',
    (sys.executable, '-c', {forbidden_program!r}),
))
result = module.run_qualification(
    tuple(commands), output_root=Path({str(output)!r}),
    source_root=Path({str(tmp_path)!r}), source_revision={REVISION!r}, source_head={HEAD!r},
)
raise SystemExit(0 if result['status'] == 'PASS' else 2)
"""
    runner = subprocess.Popen(
        [sys.executable, "-c", program], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    owned = []
    try:
        deadline = time.monotonic() + 10
        all_ready = [*ready, *(descendant_ready if escaped else [])]
        while not all(p.exists() and p.stat().st_size for p in all_ready):
            assert runner.poll() is None, "qualification exited before both commands started"
            assert time.monotonic() < deadline, "both commands did not become ready"
            time.sleep(0.01)
        owned = [int(p.read_text()) for p in all_ready]
        runner.send_signal(signal.SIGTERM)
        stdout, stderr = runner.communicate(timeout=10)
        assert runner.returncode == 2, (stdout, stderr)
        report = json.loads((output / "report.json").read_bytes())
        assert report["status"] == "CANCELLED"
        assert len(report["commands"]) == 3
        sleeping = [row for row in report["commands"] if row["name"] == "sleeping"]
        assert len(sleeping) == 2
        assert all(row["status"] == "CANCELLED" for row in sleeping)
        assert all(row["completed_monotonic_ns"] is not None for row in sleeping)
        pending = next(row for row in report["commands"] if row["name"] == "after_cancel")
        assert pending["status"] == "NOT_RUN" and pending["not_run_reason"] == "CANCELLED"
        assert pending["started_monotonic_ns"] is None
        assert not forbidden.exists()
        for pid in owned[:2]:
            with pytest.raises(ProcessLookupError):
                os.kill(pid, 0)
        for pid in owned[2:]:
            stat = Path(f"/proc/{pid}/stat")
            try:
                observed = stat.read_text()
            except FileNotFoundError:
                continue
            assert observed.rsplit(")", 1)[1].split()[0] == "Z"
    finally:
        if runner.poll() is None:
            runner.kill()
            runner.communicate(timeout=5)
        for pid in owned:
            with suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
