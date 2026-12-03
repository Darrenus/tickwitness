"""Exercise installed-supplement retention and bounds without executing a Job."""

import importlib.util
import json
import stat
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

JOB = "a" * 64


@pytest.fixture(scope="module")
def smoke():
    path = Path(__file__).parents[1] / "scripts" / "smoke_jobs.py"
    spec = importlib.util.spec_from_file_location("tickwitness_job_refusal_smoke", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def workspace(smoke, tmp_path):
    root = tmp_path / "recorded"
    root.mkdir()
    cwd = root / "unrelated"
    cwd.mkdir()
    catalog = root / "catalog"
    catalog.mkdir()
    (catalog / "catalog.sqlite3").write_bytes(b"unchanged catalog bytes")
    source = tmp_path / "original"
    source.mkdir()
    (source / "empty").mkdir()
    (source / "data.json").write_bytes(b'{"fixed":true}')
    source_report = tmp_path / "original-report.json"
    source_report.write_bytes(b'{"accepted":true}')
    upstream = root / "upstream"
    upstream.mkdir()
    (upstream / "nested").mkdir()
    (upstream / "nested" / "data.json").write_bytes(b'{"upstream":true}')
    supplement = smoke._ResultReadoutSupplement(
        verifier="/installed/core/bin/python",
        cwd=cwd,
        root=root,
        catalog=catalog,
        source_records=source,
        source_report=source_report,
        upstream=upstream,
    )

    def original(state=None, *, stdout=None):
        expected = 9 if state is not None else 0
        out = b"" if stdout is None else stdout
        err = (
            (json.dumps(smoke._result_refusal(JOB, state), sort_keys=True) + "\n").encode()
            if state is not None
            else b""
        )
        directory = root / "original-streams"
        directory.mkdir(exist_ok=True)
        tag = state or "success"
        return {
            "expected_exit_code": expected,
            "stdout_raw": smoke._raw_stream(root, directory / (tag + ".stdout.bin"), out),
            "stderr_raw": smoke._raw_stream(root, directory / (tag + ".stderr.bin"), err),
        }

    return SimpleNamespace(
        root=root,
        cwd=cwd,
        catalog=catalog,
        source=source,
        upstream=upstream,
        supplement=supplement,
        original=original,
    )


def saved(workspace, index=1):
    prefix = workspace.root / "job-result-readout" / f"call-{index:02d}"
    record = json.loads(prefix.with_suffix(".json").read_bytes())
    return prefix, record


def test_four_call_counter_is_shared_across_stages(smoke, workspace, monkeypatch):
    queued = workspace.original("QUEUED")
    failed = workspace.original("FAILED")
    responses = [
        (9, b"", (workspace.root / queued["stderr_raw"]["path"]).read_bytes()),
        (9, b"", smoke._readout_refusal_oracle(JOB, "QUEUED")),
        (9, b"", (workspace.root / failed["stderr_raw"]["path"]).read_bytes()),
        (9, b"", smoke._readout_refusal_oracle(JOB, "FAILED")),
    ]
    calls = []

    def run(argv, **kwargs):
        assert kwargs == {
            "cwd": workspace.cwd,
            "capture_output": True,
            "check": False,
            "timeout": 15,
        }
        calls.append(argv)
        code, stdout, stderr = responses[len(calls) - 1]
        return subprocess.CompletedProcess(argv, code, stdout, stderr)

    monkeypatch.setattr(smoke.subprocess, "run", run)
    for state, original in (("QUEUED", queued), ("FAILED", failed)):
        for error_format in ("json", "text"):
            workspace.supplement.read(
                JOB, error_format=error_format, original=original, stored_state=state
            )
    assert len(calls) == 4
    with pytest.raises(RuntimeError, match="four-call limit"):
        workspace.supplement.read(
            JOB, error_format="text", original=failed, stored_state="FAILED"
        )
    assert len(calls) == 4
    report = workspace.supplement.report()
    assert report["actual_calls"] == 4
    assert report["calls_admitted"] == report["subprocess_invocations"] == 4
    assert report["failed_call_slots_refunded"] is False
    assert report["combined_child_timeout_ceiling_seconds"] == 60
    assert report["shared_elapsed_wall_deadline"] is False
    assert [item["call_index"] for item in report["observations"]] == [1, 2, 3, 4]
    assert all(
        item["guard"]["no_catalog_or_source_entries_excluded"]
        for item in report["observations"]
    )


def test_post_child_capture_failures_cannot_refund_call_slots(smoke, workspace, monkeypatch):
    original = workspace.original("QUEUED")
    children = []
    actual_raw_stream = smoke._raw_stream

    def run(argv, **kwargs):
        children.append(argv)
        return subprocess.CompletedProcess(
            argv, 9, b"", smoke._readout_refusal_oracle(JOB, "QUEUED")
        )

    def capture(root, path, value):
        if path.name in {f"call-{index:02d}.stdout.bin" for index in range(1, 5)}:
            # This fault is after the child completed, before an observation exists.
            assert len(children) == int(path.name.split(".")[0].split("-")[1])
            raise OSError(5, "controlled raw capture failure")
        return actual_raw_stream(root, path, value)

    monkeypatch.setattr(smoke.subprocess, "run", run)
    monkeypatch.setattr(smoke, "_raw_stream", capture)
    for index in range(1, 5):
        with pytest.raises(OSError, match="controlled raw capture failure"):
            workspace.supplement.read(
                JOB, error_format="text", original=original, stored_state="QUEUED"
            )
        assert workspace.supplement.calls_admitted == index
        assert workspace.supplement.calls_started == index
        assert workspace.supplement.observations == []
    with pytest.raises(RuntimeError, match="four-call limit"):
        workspace.supplement.read(
            JOB, error_format="text", original=original, stored_state="QUEUED"
        )
    assert len(children) == 4
    assert workspace.supplement.calls_admitted == 4
    assert workspace.supplement.calls_started == 4
    with pytest.raises(AssertionError):
        workspace.supplement.report()


def test_timeout_retains_raw_partial_bytes_before_failure(smoke, workspace, monkeypatch):
    original = workspace.original("QUEUED")
    partial_stdout = b"partial\r\n\xff"
    partial_stderr = b"\x1b[31mtruncated"

    def run(argv, **kwargs):
        raise subprocess.TimeoutExpired(
            argv, 15, output=partial_stdout, stderr=partial_stderr
        )

    monkeypatch.setattr(smoke.subprocess, "run", run)
    with pytest.raises(RuntimeError, match="error readout failed"):
        workspace.supplement.read(
            JOB, error_format="text", original=original, stored_state="QUEUED"
        )
    prefix, record = saved(workspace)
    assert prefix.with_suffix(".stdout.bin").read_bytes() == partial_stdout
    assert prefix.with_suffix(".stderr.bin").read_bytes() == partial_stderr
    assert record["exit_code"] is None
    assert record["transport_error"] == {"type": "TimeoutExpired", "timeout": 15}
    assert record["streams"]["stdout"]["sha256"] == smoke._sha(partial_stdout)
    assert record["streams"]["stderr"]["bytes"] == len(partial_stderr)
    assert record["decode_error"]["type"] == "UnicodeDecodeError"
    assert record["accepted"] is False
    assert workspace.supplement.calls_admitted == workspace.supplement.calls_started == 1
    assert (workspace.root / record["inventories"]["path"]).is_file()


def test_startup_errors_keep_their_charged_slots(smoke, workspace, monkeypatch):
    original = workspace.original("QUEUED")
    invocations = []

    def run(argv, **kwargs):
        invocations.append(argv)
        raise FileNotFoundError(2, "controlled missing interpreter")

    monkeypatch.setattr(smoke.subprocess, "run", run)
    for index in range(1, 5):
        with pytest.raises(RuntimeError, match="error readout failed"):
            workspace.supplement.read(
                JOB, error_format="text", original=original, stored_state="QUEUED"
            )
        _, record = saved(workspace, index)
        assert record["transport_error"]["type"] == "FileNotFoundError"
        assert record["streams"]["stdout"]["bytes"] == 0
        assert record["streams"]["stderr"]["bytes"] == 0
        assert workspace.supplement.calls_admitted == index
        assert workspace.supplement.calls_started == index
    with pytest.raises(RuntimeError, match="four-call limit"):
        workspace.supplement.read(
            JOB, error_format="text", original=original, stored_state="QUEUED"
        )
    assert len(invocations) == 4


@pytest.mark.parametrize("mutation", ["sidecar", "directory", "source_bytes"])
def test_full_inventory_changes_refuse_even_correct_output(
    smoke, workspace, monkeypatch, mutation
):
    original = workspace.original("QUEUED")

    def run(argv, **kwargs):
        if mutation == "sidecar":
            (workspace.catalog / "catalog.sqlite3-journal").write_bytes(b"")
        elif mutation == "directory":
            (workspace.source / "new-empty-directory").mkdir()
        else:
            (workspace.upstream / "nested" / "data.json").write_bytes(b"changed")
        return subprocess.CompletedProcess(
            argv, 9, b"", smoke._readout_refusal_oracle(JOB, "QUEUED")
        )

    monkeypatch.setattr(smoke.subprocess, "run", run)
    with pytest.raises(RuntimeError, match="error readout failed"):
        workspace.supplement.read(
            JOB, error_format="text", original=original, stored_state="QUEUED"
        )
    _, record = saved(workspace)
    inventories = json.loads((workspace.root / record["inventories"]["path"]).read_bytes())
    assert record["failures"] == ["catalog_or_protected_inventory_changed_or_unreadable"]
    if mutation == "sidecar":
        assert record["inventory_unchanged"]["catalog"] is False
        assert "catalog.sqlite3-journal" in inventories["after"]["catalog"]["entries"]
    elif mutation == "directory":
        assert record["inventory_unchanged"]["source_records"] is False
        assert inventories["after"]["source_records"]["entries"]["new-empty-directory"] == {
            "type": stat.S_IFDIR
        }
    else:
        assert record["inventory_unchanged"]["upstream"] is False
    assert record["accepted"] is False


@pytest.mark.parametrize(
    ("exit_code", "stdout", "stderr", "reason"),
    [
        (0, b"", b"", "child_did_not_complete_with_expected_exit"),
        (9, b"unexpected stdout", b"wrong refusal", "exact_output_bytes_differed"),
        (9, b"", b"\xff", "output_was_not_utf8"),
    ],
)
def test_wrong_child_outcomes_are_saved_before_refusal(
    smoke, workspace, monkeypatch, exit_code, stdout, stderr, reason
):
    original = workspace.original("QUEUED")
    monkeypatch.setattr(
        smoke.subprocess,
        "run",
        lambda argv, **kwargs: subprocess.CompletedProcess(argv, exit_code, stdout, stderr),
    )
    with pytest.raises(RuntimeError, match="error readout failed"):
        workspace.supplement.read(
            JOB, error_format="text", original=original, stored_state="QUEUED"
        )
    prefix, record = saved(workspace)
    assert prefix.with_suffix(".stdout.bin").read_bytes() == stdout
    assert prefix.with_suffix(".stderr.bin").read_bytes() == stderr
    assert reason in record["failures"]
    assert record["accepted"] is False


def test_success_preserves_original_bytes_including_unknown_truth(
    smoke, workspace, monkeypatch
):
    raw = b'{"outcome":"NOT_EVALUABLE","truth":null,"value":null}'
    original = workspace.original(stdout=raw)
    monkeypatch.setattr(
        smoke.subprocess,
        "run",
        lambda argv, **kwargs: subprocess.CompletedProcess(argv, 0, raw, b""),
    )
    workspace.supplement.read(
        JOB, error_format="text", original=original, stored_state=None
    )
    prefix, record = saved(workspace)
    assert prefix.with_suffix(".stdout.bin").read_bytes() == raw
    assert prefix.with_suffix(".expected.stdout.bin").read_bytes() == raw
    assert record["accepted"] is True
    assert record["stored_state"] is None
    assert record["streams"]["stderr"]["bytes"] == 0


def test_inventory_records_empty_directories_and_does_not_follow_links(smoke, tmp_path):
    root = tmp_path / "observed"
    root.mkdir()
    (root / "empty").mkdir()
    (root / "ordinary").write_bytes(b"same bytes")
    outside = tmp_path / "outside"
    outside.write_bytes(b"never hash this target")
    (root / "link").symlink_to(outside)
    observed = smoke._readout_inventory(root)
    assert observed["entries"]["."] == {"type": stat.S_IFDIR}
    assert observed["entries"]["empty"] == {"type": stat.S_IFDIR}
    assert observed["entries"]["link"] == {"type": stat.S_IFLNK}
    assert observed["entries"]["ordinary"]["sha256"] == smoke._sha(b"same bytes")
    assert observed["errors"] == [
        {"path": "link", "operation": "unsupported_type", "actual": stat.S_IFLNK}
    ]


def test_unreadable_inventory_keeps_failure_evidence(smoke, workspace, monkeypatch):
    original = workspace.original("QUEUED")
    real_open = smoke.os.open

    def unreadable(path, flags, *args, **kwargs):
        if Path(path) == workspace.source / "data.json":
            raise PermissionError(13, "controlled inventory denial")
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(smoke.os, "open", unreadable)
    monkeypatch.setattr(
        smoke.subprocess,
        "run",
        lambda argv, **kwargs: subprocess.CompletedProcess(
            argv, 9, b"", smoke._readout_refusal_oracle(JOB, "QUEUED")
        ),
    )
    with pytest.raises(RuntimeError, match="error readout failed"):
        workspace.supplement.read(
            JOB, error_format="text", original=original, stored_state="QUEUED"
        )
    _, record = saved(workspace)
    assert record["protected_baselines_unchanged"]["source_records"] is False
    inventories = json.loads((workspace.root / record["inventories"]["path"]).read_bytes())
    assert inventories["before"]["source_records"]["errors"][0]["errno"] == 13
    assert record["accepted"] is False
