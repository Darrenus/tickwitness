"""Observe existing offline verification without granting execution or new calls."""

import importlib.util
import json
import shutil
import subprocess
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RELEASED_PIN = "bf48709c9ff299666bf5962bc43091bbe0feb27242ec7cf16372cdcf77c5a08f"


@pytest.fixture
def smoke(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "legacy_evidence_smoke", ROOT / "scripts/smoke_evidence.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def sample(tmp_path):
    destination = tmp_path / "sample"
    shutil.copytree(ROOT / "examples/evidence-demo", destination)
    return destination


@pytest.fixture
def runner(smoke, monkeypatch):
    """Real CLI semantics in-process; these are units, not installed qualification."""
    from tickwitness.cli import main

    calls = []

    def run(argv, *, cwd, text, capture_output, check, timeout):
        assert argv[1:4] == ["-I", "-c", smoke._OFFLINE_GUARD]
        assert capture_output is True and check is False
        assert 0 < timeout <= 15 and cwd.is_dir()
        output, error = StringIO(), StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            status = main(argv[4:])
        out, err = output.getvalue(), error.getvalue()
        result = subprocess.CompletedProcess(
            argv, status, out if text else out.encode(), err if text else err.encode()
        )
        calls.append(result)
        return result

    monkeypatch.setattr(smoke.subprocess, "run", run)
    return calls


def observe(smoke, tmp_path, sample):
    report = tmp_path / "compatibility.json"
    records = tmp_path / "compatibility-records"
    return smoke.CompatibilityObservation(report, records), report, records


def fail_finish(owner, error):
    owner.finish(error)
    report = json.loads(owner.report.read_bytes())
    assert report["status"] == "FAILURE" and report["accepted"] is False
    return report


def test_released_anchor_uses_exact_existing_calls_and_keeps_full_evidence(
    smoke, runner, sample, tmp_path, capsys
):
    owner, report, records = observe(smoke, tmp_path, sample)
    original = smoke._inventory(sample)
    smoke._offline_diagnostics(
        "/requested/core/python", sample, tmp_path / "diagnostics", compatibility=owner
    )
    owner.finish()
    actual = json.loads(report.read_bytes())
    manifest = json.loads((sample / "manifest.json").read_bytes())
    expected_calls = len({entry["sha256"] for entry in manifest["roles"].values()}) + 9
    assert len(runner) == expected_calls == actual["diagnostics"]["calls"]
    assert actual["diagnostics"]["subprocess_api_invocations"] == expected_calls
    assert actual["status"] == "PASS" and actual["expected_bundle_id"] == RELEASED_PIN
    assert actual["actual_bundle_id"] == RELEASED_PIN == smoke._LEGACY_BUNDLE_ID
    assert actual["first_call"]["argv"] == runner[0].args
    assert actual["first_call"]["entry"] == ["-c", smoke._OFFLINE_GUARD]
    assert actual["first_call"]["exit_code"] == 0
    assert actual["first_call"]["requested_interpreter"] == "/requested/core/python"
    assert actual["first_call"]["child_pid"] == actual["first_call"]["child_version"] == "UNKNOWN"
    assert actual["first_call"]["installed_package_identity"] == "UNKNOWN"
    assert (records / "first.stdout.bin").read_bytes() == runner[0].stdout
    assert (records / "first.stderr.bin").read_bytes() == runner[0].stderr
    assert actual["first_call"]["stdout"]["process_stream_complete"] is True
    receipt = json.loads((records / actual["receipt"]["path"]).read_bytes())
    assert receipt["bundle_id"] == RELEASED_PIN
    assert receipt["accounting_verified"] is True and receipt["native_replayed"] is False
    assert smoke._inventory(sample) == original
    for path in sample.rglob("*"):
        if path.is_file():
            assert (records / "sample" / path.relative_to(sample)).read_bytes() == path.read_bytes()
    saved = json.loads((records / "artifact-files.json").read_bytes())
    assert saved == {
        name: row[-1]
        for name, row in smoke._inventory(records).items()
        if row[-1] is not None and name != "artifact-files.json"
    }
    assert actual["budget"]["record_bytes_charged"] <= 16 * 1024 * 1024
    assert len(report.read_bytes()) <= 1024 * 1024
    assert capsys.readouterr().out == (
        "Installed baseline diagnostics: guarded relocated verification, declared missing "
        "objects/aliases and unchanged generic refusals passed without new research.\n"
    )


def test_raw_capture_preserves_crlf_and_does_not_reencode_text(
    smoke, runner, sample, tmp_path, monkeypatch
):
    original_run = smoke.subprocess.run
    first = []

    def run(*args, **kwargs):
        result = original_run(*args, **kwargs)
        if not first:
            result.stdout = result.stdout.replace(b"\n", b"\r\n")
            result.stderr = b"observed diagnostic\r\n"
            first.append(result.stdout)
        return result

    monkeypatch.setattr(smoke.subprocess, "run", run)
    owner, _, records = observe(smoke, tmp_path, sample)
    smoke._offline_diagnostics(
        "/requested/python", sample, tmp_path / "diagnostics", compatibility=owner
    )
    owner.finish()
    assert (records / "first.stdout.bin").read_bytes() == first[0]
    assert (records / "first.stderr.bin").read_bytes() == b"observed diagnostic\r\n"


def test_default_custom_sample_mode_does_not_acquire_the_qualification_pin(
    smoke, runner, sample, tmp_path, monkeypatch
):
    monkeypatch.setattr(smoke, "_LEGACY_BUNDLE_ID", "0" * 64)
    smoke._offline_diagnostics("/requested/python", sample, tmp_path / "diagnostics")
    assert runner and isinstance(runner[0].stdout, str)


def test_wrong_pin_refuses_before_child_and_keeps_original_manifest(
    smoke, runner, sample, tmp_path, monkeypatch
):
    monkeypatch.setattr(smoke, "_LEGACY_BUNDLE_ID", "0" * 64)
    owner, _, records = observe(smoke, tmp_path, sample)
    before = smoke._inventory(sample)
    with pytest.raises(ValueError, match="pin mismatch") as failure:
        smoke._offline_diagnostics(
            "/requested/python", sample, tmp_path / "diagnostics", compatibility=owner
        )
    report = fail_finish(owner, failure.value)
    assert runner == [] and report["diagnostics"]["calls"] == 0
    assert report["first_call"] is None and report["actual_bundle_id"] == RELEASED_PIN
    assert (records / "sample-manifest.bin").read_bytes() == (sample / "manifest.json").read_bytes()
    assert smoke._inventory(sample) == before


def test_sample_limit_precedes_original_unbounded_inventory(smoke, sample, tmp_path, monkeypatch):
    owner, _, _ = observe(smoke, tmp_path, sample)
    original_inventory = smoke._inventory
    monkeypatch.setattr(smoke, "_SAMPLE_LIMIT", 1)

    def inventory(root):
        assert root != sample, "Oversized input reached the original inventory"
        return original_inventory(root)

    monkeypatch.setattr(smoke, "_inventory", inventory)
    with pytest.raises(ValueError, match="byte limit") as failure:
        smoke._offline_diagnostics(
            "/requested/python", sample, tmp_path / "diagnostics", compatibility=owner
        )
    assert fail_finish(owner, failure.value)["first_call"] is None


def test_timeout_keeps_raw_partial_streams_and_unknown_process_facts(
    smoke, sample, tmp_path, monkeypatch
):
    partial_out, partial_err = b'{"partial":\r\n', b"\xff\x00partial"

    def timeout(argv, **kwargs):
        assert kwargs["text"] is False and 0 < kwargs["timeout"] <= 15
        raise subprocess.TimeoutExpired(
            argv, kwargs["timeout"], output=partial_out, stderr=partial_err
        )

    monkeypatch.setattr(smoke.subprocess, "run", timeout)
    owner, _, records = observe(smoke, tmp_path, sample)
    with pytest.raises(subprocess.TimeoutExpired) as failure:
        smoke._offline_diagnostics(
            "/requested/python", sample, tmp_path / "diagnostics", compatibility=owner
        )
    report = fail_finish(owner, failure.value)
    assert report["diagnostics"]["calls"] == 1
    assert report["first_call"]["process_observation"] == "UNKNOWN"
    assert report["first_call"]["exit_code"] is None
    assert report["first_call"]["stdout"]["process_stream_complete"] is False
    assert (records / "first.stdout.bin").read_bytes() == partial_out
    assert (records / "first.stderr.bin").read_bytes() == partial_err


def test_start_error_is_not_an_empty_success_or_a_free_admission(
    smoke, sample, tmp_path, monkeypatch
):
    def fail(argv, **kwargs):
        raise FileNotFoundError("The requested interpreter could not start")

    monkeypatch.setattr(smoke.subprocess, "run", fail)
    owner, _, records = observe(smoke, tmp_path, sample)
    with pytest.raises(FileNotFoundError) as failure:
        smoke._offline_diagnostics(
            "/requested/python", sample, tmp_path / "diagnostics", compatibility=owner
        )
    report = fail_finish(owner, failure.value)
    assert report["diagnostics"]["calls"] == 1
    assert report["diagnostics"]["subprocess_api_invocations"] == 1
    assert report["first_call"]["process_observation"] == "UNKNOWN"
    assert report["first_call"]["stdout"] is report["first_call"]["stderr"] is None
    assert not (records / "first.stdout.bin").exists()


def test_added_evidence_work_cannot_reset_original_deadline(
    smoke, runner, sample, tmp_path, monkeypatch
):
    now = [0.0]
    monkeypatch.setattr(smoke.time, "monotonic", lambda: now[0])
    original_run = smoke.subprocess.run

    def run(*args, **kwargs):
        result = original_run(*args, **kwargs)
        now[0] = 91.0
        return result

    monkeypatch.setattr(smoke.subprocess, "run", run)
    owner, _, _ = observe(smoke, tmp_path, sample)
    with pytest.raises(AssertionError, match="deadline exhausted") as failure:
        smoke._offline_diagnostics(
            "/requested/python", sample, tmp_path / "diagnostics", compatibility=owner
        )
    report = fail_finish(owner, failure.value)
    assert len(runner) == 1 and owner.deadline == 90.0
    assert report["diagnostics"]["calls"] == 2
    assert report["diagnostics"]["subprocess_api_invocations"] == 1
    assert report["failure_source_observation"]["complete"] is False


def test_source_mutation_retains_both_actual_observations_and_refuses_pass(
    smoke, runner, sample, tmp_path, monkeypatch
):
    original_run = smoke.subprocess.run

    def run(*args, **kwargs):
        result = original_run(*args, **kwargs)
        if len(runner) == 1:
            path = sample / "manifest.json"
            path.write_bytes(path.read_bytes() + b"\n")
        return result

    monkeypatch.setattr(smoke.subprocess, "run", run)
    owner, _, records = observe(smoke, tmp_path, sample)
    with pytest.raises(AssertionError, match="original sample") as failure:
        smoke._offline_diagnostics(
            "/requested/python", sample, tmp_path / "diagnostics", compatibility=owner
        )
    report = fail_finish(owner, failure.value)
    assert report["failure_source_observation"] == {"complete": True, "unchanged": False}
    before = json.loads((records / "source-before.json").read_bytes())
    after = json.loads((records / "source-after.json").read_bytes())
    assert before["manifest.json"][-1] != after["manifest.json"][-1]


def test_later_original_assertion_cannot_leave_a_passing_first_receipt(
    smoke, runner, sample, tmp_path, monkeypatch
):
    original_run = smoke.subprocess.run

    def run(*args, **kwargs):
        result = original_run(*args, **kwargs)
        if len(runner) == 2:
            changed = json.loads(result.stdout)
            changed["accounting_verified"] = False
            result.stdout = json.dumps(changed).encode()
        return result

    monkeypatch.setattr(smoke.subprocess, "run", run)
    owner, _, records = observe(smoke, tmp_path, sample)
    with pytest.raises(AssertionError) as failure:
        smoke._offline_diagnostics(
            "/requested/python", sample, tmp_path / "diagnostics", compatibility=owner
        )
    report = fail_finish(owner, failure.value)
    assert len(runner) == 2 and report["diagnostics"]["diagnostics_complete"] is False
    assert json.loads((records / "receipt.json").read_bytes())["accounting_verified"] is True


@pytest.mark.parametrize("flag", ["--compatibility-report", "--compatibility-records"])
def test_paired_flags_refuse_before_main_or_output(smoke, tmp_path, monkeypatch, flag):
    def forbidden(*args):
        raise AssertionError("Pair validation must precede the old workflow")

    monkeypatch.setattr(smoke, "_main", forbidden)
    output = tmp_path / "must-stay-absent"
    with pytest.raises(SystemExit) as failure:
        smoke.main(["--python", "/requested/python", flag, str(output)])
    assert failure.value.code == 2 and not output.exists()


def test_main_failure_before_diagnostics_produces_no_false_pass(smoke, tmp_path, monkeypatch):
    def fail(*args):
        raise RuntimeError("Earlier producer failed")

    monkeypatch.setattr(smoke, "_main", fail)
    report, records = tmp_path / "report.json", tmp_path / "records"
    with pytest.raises(RuntimeError, match="Earlier producer"):
        smoke.main(
            [
                "--python",
                "/requested/python",
                "--compatibility-report",
                str(report),
                "--compatibility-records",
                str(records),
            ]
        )
    actual = json.loads(report.read_bytes())
    assert actual["accepted"] is False and actual["first_call"] is None
    assert actual["diagnostics"]["calls"] == 0
    assert (records / "artifact-files.json").is_file()


def test_evidence_persistence_failure_after_diagnostics_is_not_pass(
    smoke, runner, sample, tmp_path, monkeypatch
):
    injected = []

    def main_body(arguments, owner):
        smoke._offline_diagnostics(
            "/requested/python", sample, tmp_path / "diagnostics", compatibility=owner
        )
        actual_write = owner._write

        def write(name, raw, **kwargs):
            if name == "artifact-files.json" and not injected:
                injected.append(True)
                raise OSError("Declared evidence-index failure")
            return actual_write(name, raw, **kwargs)

        owner._write = write

    monkeypatch.setattr(smoke, "_main", main_body)
    report, records = tmp_path / "report.json", tmp_path / "records"
    with pytest.raises(OSError, match="evidence-index failure"):
        smoke.main(
            [
                "--python",
                "/requested/python",
                "--compatibility-report",
                str(report),
                "--compatibility-records",
                str(records),
            ]
        )
    actual = json.loads(report.read_bytes())
    assert actual["accepted"] is False and actual["diagnostics"]["diagnostics_complete"] is True
    assert (records / "failure.json").is_file() and (records / "artifact-files.json").is_file()


def test_existing_outputs_and_overlapping_roots_are_preserved(smoke, sample, tmp_path):
    report = tmp_path / "old.json"
    report.write_bytes(b"keep existing bytes")
    with pytest.raises(FileExistsError):
        smoke.CompatibilityObservation(report, tmp_path / "new-records")
    assert report.read_bytes() == b"keep existing bytes"
    assert not (tmp_path / "new-records").exists()
    with pytest.raises(ValueError, match="disjoint"):
        smoke.CompatibilityObservation(sample / "new-report.json", tmp_path / "records", (sample,))
    assert not (sample / "new-report.json").exists()


def test_record_limit_preserves_explicit_prefix_and_failure(smoke, sample, tmp_path, monkeypatch):
    monkeypatch.setattr(smoke, "_RECORD_LIMIT", 4096)
    monkeypatch.setattr(smoke, "_CONTROL_RESERVE", 2048)
    owner, report, records = observe(smoke, tmp_path, sample)
    with pytest.raises(ValueError, match="known prefix") as failure:
        owner._write("overflow.bin", b"x" * 4096)
    actual = fail_finish(owner, failure.value)
    assert (records / "overflow.bin").read_bytes() == b"x" * 2048
    assert actual["available_records"]["overflow.bin"]["complete"] is False
    assert sum(p.stat().st_size for p in records.rglob("*") if p.is_file()) <= 4096
    assert json.loads(report.read_bytes())["accepted"] is False
