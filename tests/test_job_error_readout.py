"""Opt-in text keeps historical state, generic uncertainty and original result bytes."""

import errno
import json
import os
import sqlite3
import time
from io import StringIO
from types import SimpleNamespace

import pytest
from test_job_result_diagnostics_cli import arguments, guard_reads, inventory, prepare
from test_reduction_comparison_contract import compare, comparison_case
from test_sqlite_job_store import job_case as job_case

from tickwitness import cli, cli_jobs
from tickwitness import cli_job_errors as renderer
from tickwitness.application.jobs import JobConflictError, JobNotFoundError, JobStoreError
from tickwitness.domain.evidence.run_records import EvidenceValidationError
from tickwitness.domain.jobs import JobValidationError, build_job_spec
from tickwitness.infrastructure import sqlite_job_store
from tickwitness.infrastructure.sqlite_job_store import SqliteJobStore

MESSAGE = "Only a succeeded Job has a readable result"
HEADING = "Job result read refused\nExit: 9\nCode: job_conflict\n\n"
BOUNDARY = (
    "This command returned no result.\n"
    "stored_state is a validated past snapshot, not the current or effective Job state.\n"
    "Job state does not establish research truth or no-counterexample.\n"
    "Live consumed and remaining research budget are UNKNOWN; "
    "no retry, refund or checkpoint restoration is authorized.\n"
)
GUIDANCE = (
    "Inspect existing Job and research evidence independently; "
    "this view grants no execution or recovery permission."
)


def context(error):
    return {
        "code": error.code,
        "message": str(error),
        "reason": error.reason,
        "command": error.command,
        "requested_job_id": error.requested_job_id,
        "stored_state": error.stored_state,
    }


def expected_text(details):
    """An independently transcribed parent literal, not production rendering."""
    return (
        HEADING
        + BOUNDARY
        + "\nGuidance\n"
        + GUIDANCE
        + "\n\nDetails (escaped JSON data)\n```json\n"
        + json.dumps(details, sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2)
        + "\n```\n"
    )


def expected_fallback():
    return (
        HEADING
        + "Details omitted: exceeded the 16384-byte limit or could not be serialized.\n"
        + BOUNDARY
        + "\nGuidance\n"
        + GUIDANCE
        + "\n"
    )


def read_arguments(value, *, mode=None, **kwargs):
    argv = arguments(value, **kwargs)
    if mode is not None:
        argv.extend(["--error-format", mode])
    return argv


@pytest.mark.parametrize("state", ["QUEUED", "RUNNING", "FAILED", "LOST"])
@pytest.mark.parametrize("mode", [None, "json", "text"])
def test_real_validated_snapshot_modes_keep_one_get_and_no_state_inference(
    job_case, tmp_path, capsys, monkeypatch, state, mode
):
    value = job_case
    prepare(value, state)
    observed = []
    real_get = SqliteJobStore.get

    def get(store, requested):
        observed.append(("get", requested))
        return real_get(store, requested)

    def forbidden(*args, **kwargs):
        raise AssertionError("A refusal must not read a result or derive effective state")

    monkeypatch.setattr(SqliteJobStore, "get", get)
    monkeypatch.setattr(SqliteJobStore, "result", forbidden)
    monkeypatch.setattr(SqliteJobStore, "coordinator_active", forbidden)
    monkeypatch.setattr(cli_jobs, "job_view", forbidden)
    monkeypatch.setattr(cli_jobs, "time", SimpleNamespace(time_ns=forbidden))
    before = inventory(tmp_path)
    connections = guard_reads(monkeypatch, value.root)
    assert cli.main(read_arguments(value, mode=mode)) == 9
    captured = capsys.readouterr()
    error = cli_jobs.JobResultNotSucceededError(value.spec.spec_id, stored_state=state)
    expected = (
        expected_text(context(error))
        if mode == "text"
        else json.dumps({"error": context(error)}, sort_keys=True) + "\n"
    )
    assert captured.out == "" and captured.err == expected
    assert observed == [("get", value.spec.spec_id)]
    assert len(connections) == 1
    assert inventory(tmp_path) == before


@pytest.mark.parametrize("domain_unknown", [False, True])
@pytest.mark.parametrize("mode", [None, "json", "text"])
def test_success_preserves_original_bytes_and_unknown_truth_for_every_error_mode(
    job_case, tmp_path, capsys, monkeypatch, domain_unknown, mode
):
    value = job_case
    if domain_unknown:
        value.comparison = compare(comparison_case(count=4))
        bindings = value.comparison.document["bindings"]
        value.request.update(
            run_id=bindings["reduced"]["run_id"],
            expected_bundle_id=bindings["source"]["bundle_id"],
            expected_report_id=bindings["source"]["report_id"],
        )
        value.spec = build_job_spec(value.request, lease_duration_ns=1_000_000_000)
        assessment = value.comparison.document["reduced_assessment"]
        assert assessment["outcome"] == "NOT_EVALUABLE"
        assert assessment["criterion_observation"]["truth"] is None
        assert assessment["criterion_observation"]["value"] is None
    prepare(value, "SUCCEEDED")
    observed = []
    real_get, real_result = SqliteJobStore.get, SqliteJobStore.result

    def get(store, requested):
        observed.append("get")
        return real_get(store, requested)

    def result(store, requested):
        assert observed == ["get"]
        observed.append("result")
        return real_result(store, requested)

    def forbidden(error):
        raise AssertionError("A successful result must not enter the refusal renderer")

    monkeypatch.setattr(SqliteJobStore, "get", get)
    monkeypatch.setattr(SqliteJobStore, "result", result)
    monkeypatch.setattr(cli, "render_job_result_refusal", forbidden)
    before = inventory(tmp_path)
    connections = guard_reads(monkeypatch, value.root)
    assert cli.main(read_arguments(value, mode=mode)) == 0
    captured = capsys.readouterr()
    assert captured.out == value.comparison.export_bytes.decode("utf-8")
    assert not captured.out.endswith("\n") and captured.err == ""
    assert observed == ["get", "result"] and len(connections) == 2
    assert inventory(tmp_path) == before


@pytest.mark.parametrize(
    ("error_type", "code", "exit_code"),
    [
        (JobConflictError, "job_conflict", 9),
        (JobStoreError, "job_store_integrity_or_io_failure", 3),
        (JobNotFoundError, "job_not_found", 4),
        (OSError, "io_failure", 3),
        (JobValidationError, "invalid_job", 2),
        (EvidenceValidationError, "invalid_research_evidence", 2),
    ],
)
def test_text_mode_keeps_same_message_generic_errors_as_exact_original_json(
    job_case, tmp_path, capsys, monkeypatch, error_type, code, exit_code
):
    value = job_case
    prepare(value, "QUEUED")
    before = inventory(tmp_path)
    guard_reads(monkeypatch, value.root)

    def refuse(*args, **kwargs):
        raise error_type(MESSAGE)

    def forbidden(error):
        raise AssertionError("Generic refusals cannot acquire state or text guidance")

    monkeypatch.setattr(SqliteJobStore, "get", refuse)
    monkeypatch.setattr(cli, "render_job_result_refusal", forbidden)
    expected = json.dumps({"error": {"code": code, "message": MESSAGE}}) + "\n"
    for mode in (None, "json", "text"):
        assert cli.main(read_arguments(value, mode=mode)) == exit_code
        captured = capsys.readouterr()
        assert captured.out == "" and captured.err == expected
    assert inventory(tmp_path) == before


@pytest.mark.parametrize("mode", ["json", "text"])
def test_invalid_identity_precedes_catalog_even_with_error_format(
    tmp_path, capsys, monkeypatch, mode
):
    def forbidden(*args, **kwargs):
        raise AssertionError("Invalid identity cannot open a Catalog")

    monkeypatch.setattr(cli_jobs, "SqliteJobStore", forbidden)
    assert (
        cli.main(["read-job-result", "invalid", "--jobs", str(tmp_path), "--error-format", mode])
        == 2
    )
    captured = capsys.readouterr()
    assert captured.out == ""
    assert set(json.loads(captured.err)["error"]) == {"code", "message"}
    assert json.loads(captured.err)["error"]["code"] == "invalid_research_evidence"
    assert inventory(tmp_path) == {}


@pytest.mark.parametrize("command", ["read-job-result", "inspect-job", "run-job"])
def test_parser_rejects_unknown_or_other_command_error_format_before_dispatch(
    tmp_path, capsys, monkeypatch, command
):
    def forbidden(namespace):
        raise AssertionError("Invalid options cannot dispatch a Job command")

    monkeypatch.setattr(cli, "execute_job_command", forbidden)
    selected = "html" if command == "read-job-result" else "text"
    with pytest.raises(SystemExit) as caught:
        cli.main([command, "0" * 64, "--jobs", str(tmp_path), "--error-format", selected])
    captured = capsys.readouterr()
    assert caught.value.code == 2 and captured.out == ""
    assert "--error-format" in captured.err
    assert inventory(tmp_path) == {}


@pytest.mark.parametrize("missing", ["catalog", "job"])
def test_text_mode_real_missing_catalog_or_job_remains_generic_and_uncreated(
    job_case, tmp_path, capsys, monkeypatch, missing
):
    value = job_case
    prepare(value, "QUEUED")
    root = tmp_path / "absent" if missing == "catalog" else value.root
    before = inventory(tmp_path)
    guard_reads(monkeypatch, root)
    argv = arguments(value, requested="0" * 64, root=root)
    assert cli.main(argv) == 4
    original = capsys.readouterr()
    assert cli.main([*argv, "--error-format", "text"]) == 4
    actual = capsys.readouterr()
    assert actual == original and actual.out == ""
    assert set(json.loads(actual.err)["error"]) == {"code", "message"}
    assert inventory(tmp_path) == before and not (tmp_path / "absent").exists()


@pytest.mark.parametrize("failure_kind", ["conflict", "store", "missing", "io", "none"])
def test_text_mode_second_result_read_retains_its_own_generic_route(
    job_case, tmp_path, capsys, monkeypatch, failure_kind
):
    value = job_case
    prepare(value, "SUCCEEDED")
    observed = []
    real_get = SqliteJobStore.get

    def get(store, requested):
        observed.append("get")
        return real_get(store, requested)

    def result(store, requested):
        assert observed == ["get"] and requested == value.spec.spec_id
        observed.append("result")
        if failure_kind == "none":
            return None
        error_type = {
            "conflict": JobConflictError,
            "store": JobStoreError,
            "missing": JobNotFoundError,
            "io": OSError,
        }[failure_kind]
        raise error_type(MESSAGE)

    def forbidden(error):
        raise AssertionError("Second-read uncertainty cannot use first-read state")

    monkeypatch.setattr(SqliteJobStore, "get", get)
    monkeypatch.setattr(SqliteJobStore, "result", result)
    monkeypatch.setattr(cli, "render_job_result_refusal", forbidden)
    before = inventory(tmp_path)
    guard_reads(monkeypatch, value.root)
    exit_code = 9 if failure_kind in {"conflict", "none"} else 4 if failure_kind == "missing" else 3
    assert cli.main(read_arguments(value)) == exit_code
    original = capsys.readouterr()
    assert observed == ["get", "result"]
    observed.clear()
    assert cli.main(read_arguments(value, mode="text")) == exit_code
    actual = capsys.readouterr()
    assert actual == original and actual.out == ""
    assert set(json.loads(actual.err)["error"]) == {"code", "message"}
    assert observed == ["get", "result"]
    assert inventory(tmp_path) == before


@pytest.mark.parametrize(
    "damage",
    [
        "missing_blob",
        "corrupt_blob",
        "snapshot",
        "snapshot_hash",
        "event",
        "event_index",
        "extra_blob",
    ],
)
def test_text_mode_real_corruption_refuses_before_typed_presentation(
    job_case, tmp_path, capsys, monkeypatch, damage
):
    value = job_case
    row = prepare(value, "QUEUED" if damage == "extra_blob" else "SUCCEEDED")
    connection = sqlite3.connect(value.root / "catalog.sqlite3")
    try:
        if damage in {"event", "event_index"}:
            column, payload = ("event", b"{}") if damage == "event" else ("event_id", "0" * 64)
            changed = connection.execute(
                f"UPDATE job_events SET {column}=? WHERE version=?", (payload, row["version"])
            )
        else:
            column, payload = {
                "missing_blob": ("result", None),
                "corrupt_blob": ("result", b"{}"),
                "extra_blob": ("result", b"{}"),
                "snapshot": ("snapshot", b"{}"),
                "snapshot_hash": ("snapshot_sha256", "0" * 64),
            }[damage]
            changed = connection.execute(f"UPDATE jobs SET {column}=?", (payload,))
        assert changed.rowcount == 1
        connection.commit()
    finally:
        connection.close()

    def forbidden(error):
        raise AssertionError("Corrupt Catalogs do not establish a typed snapshot")

    monkeypatch.setattr(cli, "render_job_result_refusal", forbidden)
    before = inventory(tmp_path)
    guard_reads(monkeypatch, value.root)
    assert cli.main(read_arguments(value)) == 3
    original = capsys.readouterr()
    assert cli.main(read_arguments(value, mode="text")) == 3
    actual = capsys.readouterr()
    assert actual == original and actual.out == ""
    assert json.loads(actual.err)["error"]["code"] == "job_store_integrity_or_io_failure"
    assert set(json.loads(actual.err)["error"]) == {"code", "message"}
    assert inventory(tmp_path) == before


def test_text_mode_real_busy_conflict_keeps_original_json_and_does_not_retry(
    job_case, tmp_path, capsys, monkeypatch
):
    value = job_case
    prepare(value, "QUEUED")
    monkeypatch.setattr(sqlite_job_store, "_BUSY_TIMEOUT_SECONDS", 0.02)
    blocker = sqlite3.connect(value.root / "catalog.sqlite3")
    try:
        blocker.execute("BEGIN EXCLUSIVE")
        before = inventory(tmp_path)
        connections = guard_reads(monkeypatch, value.root)
        started = time.monotonic()
        assert cli.main(read_arguments(value, mode="text")) == 9
        captured = capsys.readouterr()
        assert time.monotonic() - started < 5 and len(connections) == 1
        assert captured.out == ""
        assert (
            captured.err
            == json.dumps(
                {
                    "error": {
                        "code": "job_conflict",
                        "message": "Job catalog read is busy; retry read",
                    }
                }
            )
            + "\n"
        )
        assert inventory(tmp_path) == before
    finally:
        blocker.rollback()
        blocker.close()


@pytest.mark.parametrize("target", ["root", "catalog"])
@pytest.mark.parametrize("error_number", [errno.EACCES, errno.EIO])
def test_text_mode_permission_and_io_refusals_never_infer_state(
    job_case, tmp_path, capsys, monkeypatch, target, error_number
):
    value = job_case
    prepare(value, "QUEUED")
    victim = value.root if target == "root" else "catalog.sqlite3"
    real_open = os.open
    observed = []

    def blocked(path, flags, *args, **kwargs):
        if path == victim:
            observed.append(path)
            raise OSError(error_number, MESSAGE)
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", blocked)
    before = inventory(tmp_path)
    guard_reads(monkeypatch, value.root)
    assert cli.main(read_arguments(value)) == 3
    original = capsys.readouterr()
    assert cli.main(read_arguments(value, mode="text")) == 3
    actual = capsys.readouterr()
    assert actual == original and actual.out == "" and observed
    assert set(json.loads(actual.err)["error"]) == {"code", "message"}
    assert inventory(tmp_path) == before


@pytest.mark.parametrize("entry", ["catalog_symlink", "lock_fifo", "journal_symlink", "wal", "shm"])
def test_text_mode_unsafe_catalog_entries_remain_generic_and_unchanged(
    job_case, tmp_path, capsys, monkeypatch, entry
):
    value = job_case
    prepare(value, "QUEUED")
    if entry == "lock_fifo":
        target = value.root / "coordinator.lock"
        target.unlink()
        os.mkfifo(target)
    elif entry in {"wal", "shm"}:
        (value.root / f"catalog.sqlite3-{entry}").write_bytes(b"retained unsupported sidecar")
    else:
        target = value.root / (
            "catalog.sqlite3" if entry == "catalog_symlink" else "catalog.sqlite3-journal"
        )
        outside = tmp_path / "outside"
        outside.write_bytes(target.read_bytes() if target.exists() else b"protected outside")
        target.unlink(missing_ok=True)
        target.symlink_to(outside)
    before = inventory(tmp_path)
    guard_reads(monkeypatch, value.root)
    assert cli.main(read_arguments(value)) == 3
    original = capsys.readouterr()
    assert cli.main(read_arguments(value, mode="text")) == 3
    actual = capsys.readouterr()
    assert actual == original and actual.out == ""
    assert json.loads(actual.err)["error"]["code"] == "job_store_integrity_or_io_failure"
    assert inventory(tmp_path) == before


@pytest.mark.parametrize("state", ["QUEUED", "RUNNING", "FAILED", "LOST", "future-state"])
def test_whole_typed_context_is_escaped_without_state_specific_permissions(state):
    error = cli_jobs.JobResultNotSucceededError("a" * 64, stored_state=state)
    assert renderer.render_job_result_refusal(error) == (9, expected_text(context(error)))
    assert set(context(error)) == {
        "code",
        "message",
        "reason",
        "command",
        "requested_job_id",
        "stored_state",
    }


@pytest.mark.parametrize(
    "field", ["message", "reason", "command", "requested_job_id", "stored_state"]
)
def test_all_dynamic_context_stays_in_escaped_json_data(field):
    error = cli_jobs.JobResultNotSucceededError("a" * 64, stored_state="QUEUED")
    hostile = '\n```\n\x1b[31m\u202e\u2066\u2028\u2029\x00\x07\x7f" \\path \U0001f600'
    if field == "message":
        error.args = (hostile,)
    else:
        setattr(error, field, hostile)
    exit_code, rendered = renderer.render_job_result_refusal(error)
    assert exit_code == 9 and rendered == expected_text(context(error))
    assert rendered.isascii() and all(ord(char) >= 32 or char == "\n" for char in rendered)
    assert "\x7f" not in rendered
    assert rendered.count("\n```json\n") == 1 and rendered.count("\n```\n") == 1
    before, raw = rendered.split("\n```json\n", 1)
    assert hostile not in before
    assert json.loads(raw.removesuffix("\n```\n")) == context(error)


@pytest.mark.parametrize("fault", ["object", "nan", "cycle", "recursion"])
def test_unserializable_details_replace_entire_view_with_explicit_omission(fault):
    error = cli_jobs.JobResultNotSucceededError("a" * 64, stored_state="QUEUED")
    if fault == "object":
        value = object()
    elif fault == "nan":
        value = float("nan")
    elif fault == "cycle":
        value = []
        value.append(value)
    else:
        value = []
        for _ in range(2000):
            value = [value]
    error.requested_job_id = value
    assert renderer.render_job_result_refusal(error) == (9, expected_fallback())
    assert len(expected_fallback().encode("utf-8")) <= 16_384
    assert "```" not in expected_fallback()


def test_exact_whole_limit_is_preserved_and_one_more_byte_is_explicit_omission():
    error = cli_jobs.JobResultNotSucceededError("a" * 64, stored_state="QUEUED")
    error.args = ("",)
    _, base = renderer.render_job_result_refusal(error)
    length = 16_384 - len(base.encode("utf-8"))
    error.args = ("x" * length,)
    exit_code, rendered = renderer.render_job_result_refusal(error)
    assert renderer.MAX_REFUSAL_BYTES == 16_384
    assert exit_code == 9 and len(rendered.encode("utf-8")) == 16_384
    assert rendered == expected_text(context(error))
    error.args = ("x" * (length + 1),)
    assert renderer.render_job_result_refusal(error) == (9, expected_fallback())


def test_serialization_overflow_uses_the_same_whole_fallback(monkeypatch):
    error = cli_jobs.JobResultNotSucceededError("a" * 64, stored_state="QUEUED")

    def overflow(*args, **kwargs):
        raise OverflowError("serialization boundary")

    monkeypatch.setattr(renderer, "json", SimpleNamespace(dumps=overflow))
    assert renderer.render_job_result_refusal(error) == (9, expected_fallback())


@pytest.mark.parametrize("oversize", [False, True])
def test_cli_renders_whole_view_before_exactly_one_stderr_write(monkeypatch, tmp_path, oversize):
    error = cli_jobs.JobResultNotSucceededError("a" * 64, stored_state="LOST")
    if oversize:
        error.args = ("private-large-sentinel" + "\U0001f600" * 20_000,)
    events = []
    real_render = cli.render_job_result_refusal

    def refuse(namespace):
        events.append("execute")
        raise error

    def render(value):
        events.append("render")
        result = real_render(value)
        events.append("rendered")
        return result

    class RecordingStream(StringIO):
        def write(self, value):
            events.append("write")
            return super().write(value)

    stderr, stdout = RecordingStream(), StringIO()
    monkeypatch.setattr(cli, "execute_job_command", refuse)
    monkeypatch.setattr(cli, "render_job_result_refusal", render)
    monkeypatch.setattr(cli.sys, "stderr", stderr)
    monkeypatch.setattr(cli.sys, "stdout", stdout)
    argv = ["read-job-result", "a" * 64, "--jobs", str(tmp_path), "--error-format", "text"]
    assert cli.main(argv) == 9
    assert events == ["execute", "render", "rendered", "write"]
    assert stdout.getvalue() == ""
    assert stderr.getvalue() == (expected_fallback() if oversize else expected_text(context(error)))


@pytest.mark.parametrize(
    "error", [RuntimeError("unmapped"), ValueError("unmapped"), TypeError("unmapped")]
)
def test_unexpected_reader_exceptions_still_propagate_without_output(
    tmp_path, capsys, monkeypatch, error
):
    def refuse(namespace):
        raise error

    def forbidden(value):
        raise AssertionError("Unexpected reader errors must not be rendered")

    monkeypatch.setattr(cli, "execute_job_command", refuse)
    monkeypatch.setattr(cli, "render_job_result_refusal", forbidden)
    with pytest.raises(type(error), match="unmapped"):
        cli.main(["read-job-result", "a" * 64, "--jobs", str(tmp_path), "--error-format", "text"])
    captured = capsys.readouterr()
    assert captured.out == captured.err == ""
    with pytest.raises(TypeError, match="Unsupported Job result refusal type"):
        renderer.render_job_result_refusal(error)


def test_environment_cannot_change_refusal_text(monkeypatch):
    error = cli_jobs.JobResultNotSucceededError("a" * 64, stored_state="QUEUED")
    expected = renderer.render_job_result_refusal(error)
    for name, value in (
        ("COLUMNS", "5"),
        ("TERM", "xterm"),
        ("NO_COLOR", "1"),
        ("LC_ALL", "unavailable_locale"),
        ("TZ", "unavailable_timezone"),
    ):
        monkeypatch.setenv(name, value)
    assert renderer.render_job_result_refusal(error) == expected
