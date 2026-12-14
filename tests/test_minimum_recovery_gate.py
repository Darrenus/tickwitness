"""Exercise bounded evidence inspection without performing a recovery operation.

The installed qualification supplies real B01--B08 positive evidence. These units
exercise adversarial byte, I/O, and partial-record boundaries of that reader.
"""

import errno
import importlib.util
import json
import os
import socket
import sqlite3
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def checker():
    spec = importlib.util.spec_from_file_location(
        "minimum_recovery_gate_under_test", ROOT / "scripts/check_minimum_recovery.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def roots(tmp_path):
    result = {}
    for role in ("controls", "retention", "faults", "backup"):
        result[role] = tmp_path / role
        result[role].mkdir()
        (result[role] / "artifact-files.json").write_bytes(b"{}")
    return result


def records_for(checker, roots):
    records = checker.Records(roots, checker.ReadBudget())
    records.capture()
    return records


def add_record(checker, root, name, raw):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    manifest_path = root / "artifact-files.json"
    manifest = json.loads(manifest_path.read_bytes())
    manifest[name] = checker.sha(raw)
    manifest_path.write_bytes(checker.canonical(manifest))
    return path


def problem(checker, status, diagnostic, function, *args):
    with pytest.raises(checker.EvidenceProblem) as caught:
        function(*args)
    assert caught.value.status == status
    assert diagnostic in caught.value.diagnostic
    return caught.value


def test_parent_read_budget_is_shared_and_never_refunded(checker):
    parent = checker.ReadBudget(limit=7)
    first = checker.ReadBudget(limit=100, parent=parent)
    second = checker.ReadBudget(limit=100, parent=parent)
    first.reserve(4)
    first.observe(2)
    second.reserve(3)
    second.observe(1)
    problem(checker, checker.INSUFFICIENT, "actual_read_admission_limit", second.reserve, 1)
    assert (parent.charged, parent.confirmed) == (7, 3)
    assert (first.charged, first.confirmed) == (4, 2)
    assert (second.charged, second.confirmed) == (3, 1)


def test_child_deadline_is_clipped_to_parent(checker):
    now = [5.0]

    def clock():
        return now[0]

    parent = checker.ReadBudget(seconds=2, clock=clock)
    now[0] = 6.0
    child = checker.ReadBudget(seconds=100, parent=parent, clock=clock)
    assert child.deadline == parent.deadline == 7.0
    now[0] = 7.0
    problem(checker, checker.INSUFFICIENT, "deadline_exhausted", child.reserve, 1)
    assert child.charged == parent.charged == 0


@pytest.mark.parametrize("exhaustion", ["bytes", "deadline"])
def test_exhausted_budget_does_not_open_another_file(checker, roots, monkeypatch, exhaustion):
    now = [1.0]
    budget = checker.ReadBudget(limit=0 if exhaustion == "bytes" else 100, clock=lambda: now[0])
    if exhaustion == "deadline":
        now[0] = budget.deadline

    def forbidden_open(*args, **kwargs):
        raise AssertionError("an exhausted reader must not open a file")

    monkeypatch.setattr(checker.os, "open", forbidden_open)
    records = checker.Records(roots, budget)
    diagnostic = "exhausted" if exhaustion == "deadline" else "admission_limit"
    problem(checker, checker.INSUFFICIENT, diagnostic, records.capture)
    assert budget.charged == budget.confirmed == 0
    assert records.complete is False


def test_open_failure_keeps_admission_but_does_not_invent_observed_bytes(
    checker, roots, monkeypatch
):
    target = add_record(checker, roots["controls"], "a.bin", b"saved")
    original_open = checker.os.open

    def fail_selected(path, *args, **kwargs):
        if Path(path) == target:
            raise OSError(errno.EIO, "injected open failure")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(checker.os, "open", fail_selected)
    parent = checker.ReadBudget()
    budget = checker.ReadBudget(parent=parent)
    records = checker.Records(roots, budget)
    with pytest.raises(OSError, match="injected open failure"):
        records.capture()
    assert budget.charged == parent.charged == len(b"saved") + 1
    assert budget.confirmed == parent.confirmed == 0
    assert records.complete is False
    assert records.inventory["controls"]["files"] == {}


def test_capture_hashes_binary_bytes_and_the_manifest_itself(checker, roots):
    raw = b"\x00\xfffirst\r\nsecond\n"
    add_record(checker, roots["backup"], "streams/stdout.bin", raw)
    records = records_for(checker, roots)
    for role in checker.ROLES:
        records.manifest(role)
        manifest_raw = (roots[role] / "artifact-files.json").read_bytes()
        assert records.inventory[role]["files"]["artifact-files.json"] == {
            "sha256": checker.sha(manifest_raw),
            "size_bytes": len(manifest_raw),
        }
    assert records.raw("backup", "streams/stdout.bin") == raw
    assert records.inventory["backup"]["files"]["streams/stdout.bin"]["sha256"] == checker.sha(raw)
    assert records.complete is True
    assert records.budget.confirmed == sum(
        fact["size_bytes"] for row in records.inventory.values() for fact in row["files"].values()
    )


def test_same_size_bit_flip_is_an_integrity_rejection(checker, roots):
    path = add_record(checker, roots["backup"], "image.bin", b"abcd")
    path.write_bytes(b"abce")
    records = records_for(checker, roots)
    problem(checker, checker.REJECTED, "artifact_file_hash_mismatch", records.manifest, "backup")


def test_unlisted_file_is_rejected(checker, roots):
    (roots["backup"] / "unexpected.bin").write_bytes(b"unlisted")
    records = records_for(checker, roots)
    problem(checker, checker.REJECTED, "unmanifested_record_files", records.manifest, "backup")


def test_missing_manifest_leaf_is_insufficient_not_a_pass(checker, roots):
    manifest = roots["backup"] / "artifact-files.json"
    manifest.write_bytes(checker.canonical({"missing.bin": "0" * 64}))
    records = records_for(checker, roots)
    problem(
        checker,
        checker.INSUFFICIENT,
        "manifest_references_missing_files",
        records.manifest,
        "backup",
    )


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "fifo"])
def test_special_files_are_refused_before_open(checker, roots, tmp_path, monkeypatch, kind):
    target = roots["controls"] / "a-unsafe"
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"private")
    if kind == "symlink":
        target.symlink_to(outside)
    elif kind == "hardlink":
        os.link(outside, target)
    else:
        os.mkfifo(target)

    def forbidden_open(*args, **kwargs):
        raise AssertionError("unsafe file was opened")

    monkeypatch.setattr(checker.os, "open", forbidden_open)
    records = checker.Records(roots, checker.ReadBudget())
    problem(checker, checker.REJECTED, "unsafe_input_file", records.capture)
    assert records.budget.charged == records.budget.confirmed == 0
    assert outside.read_bytes() == b"private"


@pytest.mark.parametrize(
    "reference",
    ["../secret", "/secret", "nested/../secret", "./secret", "nested//secret", "nested\\secret"],
)
def test_unsafe_references_are_rejected_without_lookup(checker, roots, reference):
    records = checker.Records(roots, checker.ReadBudget())
    problem(checker, checker.REJECTED, "unsafe_record_reference", records.raw, "backup", reference)


@pytest.mark.parametrize(
    "raw,diagnostic",
    [
        (b'{"x":1,"x":2}', "duplicate_json_field"),
        (b'{"x":NaN}', "nonfinite_json_value"),
        (b'{"x":Infinity}', "nonfinite_json_value"),
        (b'{"x":', "invalid_json"),
        (b"\xff", "invalid_json"),
    ],
)
def test_invalid_json_is_rejected(checker, roots, raw, diagnostic):
    add_record(checker, roots["backup"], "record.json", raw)
    records = records_for(checker, roots)
    problem(checker, checker.REJECTED, diagnostic, records.json, "backup", "record.json")


def test_json_size_limit_preserves_bytes_but_does_not_parse(checker, roots):
    raw = b" " * (8 * checker.MIB + 1)
    add_record(checker, roots["backup"], "large.json", raw)
    records = records_for(checker, roots)
    assert records.raw("backup", "large.json") == raw
    problem(
        checker, checker.INSUFFICIENT, "json_record_limit", records.json, "backup", "large.json"
    )


def test_oversized_sparse_file_is_refused_before_open(checker, roots, monkeypatch):
    target = roots["controls"] / "a-oversized.bin"
    with target.open("wb") as stream:
        stream.truncate(64 * checker.MIB + 1)

    def forbidden_open(*args, **kwargs):
        raise AssertionError("oversized file was opened")

    monkeypatch.setattr(checker.os, "open", forbidden_open)
    records = checker.Records(roots, checker.ReadBudget())
    problem(checker, checker.INSUFFICIENT, "individual_file_read_limit", records.capture)
    assert records.budget.charged == records.budget.confirmed == 0


def test_real_file_scan_limit_retains_only_the_bounded_prefix(checker, roots):
    (roots["controls"] / "artifact-files.json").unlink()
    for index in range(4097):
        (roots["controls"] / f"{index:04d}.bin").touch()
    records = checker.Records(roots, checker.ReadBudget())
    problem(checker, checker.INSUFFICIENT, "regular_file_scan_limit", records.capture)
    assert len(records.inventory["controls"]["files"]) == 4096
    assert records.file_count == 4097
    assert records.budget.charged == 4096 and records.budget.confirmed == 0
    assert records.complete is False


def test_real_directory_scan_limit_counts_all_four_roots(checker, roots):
    for index in range(4093):
        (roots["controls"] / f"directory-{index:04d}").mkdir()
    records = checker.Records(roots, checker.ReadBudget())
    problem(checker, checker.INSUFFICIENT, "directory_scan_limit", records.capture)
    assert records.directory_count == 4097
    assert len(records.inventory["controls"]["directories"]) == 4093
    assert records.complete is False


@pytest.mark.parametrize("failure", ["unsupported_profile", "missing_path", "open_error"])
def test_incomplete_capture_never_becomes_a_success(checker, roots, monkeypatch, failure):
    profile = "unregistered-profile" if failure == "unsupported_profile" else "core"
    if failure == "missing_path":
        roots["controls"] = roots["controls"] / "not-present"
    if failure == "open_error":

        def fail_open(*args, **kwargs):
            raise OSError(errno.EIO, "injected capture failure")

        monkeypatch.setattr(checker.os, "open", fail_open)
    report = checker.check_recovery(profile, roots)
    assert report["status"] == checker.INSUFFICIENT
    assert checker.exit_for(report) == 2
    assert report["issues"]
    if failure != "unsupported_profile":
        assert report["inventory_complete"] == {"before": False, "after": False}
        assert report["inputs_unchanged"] == "UNKNOWN"


def test_observed_contradiction_survives_later_inventory_io_failure(checker, roots, monkeypatch):
    original_capture = checker.Records.capture
    calls = []

    def capture(records):
        calls.append(records)
        if len(calls) == 2:
            raise OSError(errno.EIO, "after-capture failure")
        return original_capture(records)

    def reject_gate(gate):
        checker.reject("deliberate_semantic_contradiction")

    monkeypatch.setattr(checker.Records, "capture", capture)
    monkeypatch.setattr(checker.Gate, "run", reject_gate)
    report = checker.check_recovery("core", roots)
    assert report["status"] == checker.REJECTED and checker.exit_for(report) == 1
    assert [row["status"] for row in report["issues"]] == [checker.REJECTED, checker.INSUFFICIENT]
    assert report["inventory_complete"] == {"before": True, "after": False}
    assert report["inputs_unchanged"] == "UNKNOWN"


def test_input_change_after_fake_positive_is_rejected(checker, roots, monkeypatch):
    target = add_record(checker, roots["backup"], "data.bin", b"before")

    def mutate(gate):
        target.write_bytes(b"after!")
        gate.checks["synthetic_helper_only"] = True

    monkeypatch.setattr(checker.Gate, "run", mutate)
    report = checker.check_recovery("core", roots)
    assert report["status"] == checker.REJECTED
    assert report["inventory_complete"] == {"before": True, "after": True}
    assert report["inputs_unchanged"] is False
    assert any(
        row["diagnostic"] == "checker_changed_or_observed_changed_inputs"
        for row in report["issues"]
    )


def test_reader_uses_no_sqlite_network_or_subprocess(checker, roots, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("evidence inspection attempted execution or external I/O")

    monkeypatch.setattr(sqlite3, "connect", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    records = records_for(checker, roots)
    for role in checker.ROLES:
        records.manifest(role)
    report = checker.check_recovery("core", roots)
    assert report["status"] == checker.INSUFFICIENT
    assert report["inputs_unchanged"] is True
    assert report["inventory_complete"] == {"before": True, "after": True}


class FakeRecords:
    """Partial semantic records; never a fabricated full positive qualification."""

    def __init__(self, values, inventory=None):
        self.values = values
        self.inventory = inventory or {}

    def json(self, role, name):
        return self.values[(role, name)]

    def manifest(self, role):
        return None


def child_budget(checker):
    return {
        "limits": {
            "child_wait_seconds": 30,
            "children": 24,
            "operations": 32,
            "restore": 8,
            "shared_admission_wait_seconds": 180,
            "sqlite_backup": 8,
        },
        "children_charged": 11,
        "grants_charged": [19, 3, 7],
        "raw_image_grants_charged_bytes": 64 * checker.MIB,
        "elapsed_seconds": 1,
        "children": [None] * 11,
    }


@pytest.mark.parametrize("field,value", [("actual_execution", "UNKNOWN"), ("exit_code", None)])
def test_unknown_actual_child_execution_remains_insufficient(checker, field, value):
    admitted = {
        "case": "identity",
        "number": "0001",
        "pid": None,
        "started": False,
        "actual_execution": "UNKNOWN",
    }
    done = {
        "case": "identity",
        "pid": 42,
        "started": True,
        "exit_code": 0,
        "actual_execution": "COMPLETED",
    }
    done[field] = value
    records = FakeRecords(
        {
            ("backup", "transcripts/0001-admission.json"): admitted,
            ("backup", "transcripts/0001-started.json"): {"pid": 42},
            ("backup", "transcripts/0001-completion.json"): done,
        }
    )
    report = {"budget": child_budget(checker)}
    problem(
        checker,
        checker.INSUFFICIENT,
        "unknown_actual_helper_execution",
        checker.Gate(records, "core").children,
        report,
    )


def test_changed_advertised_cap_is_rejected_even_with_lower_charges(checker):
    budget = child_budget(checker)
    budget["limits"]["operations"] = 33
    assert budget["grants_charged"][0] < budget["limits"]["operations"]
    gate = checker.Gate(FakeRecords({}), "core")
    problem(
        checker,
        checker.REJECTED,
        "backup_operational_limit_contract",
        gate.children,
        {"budget": budget},
    )


def controls_records(*, core, lifecycle=None):
    report = {
        "kind": "installed_job_controls_acceptance_v1",
        "accepted": True,
        "core_only_profile": core,
        "native_lifecycle": lifecycle,
        "scope": {"actual_native_controls": not core, "research_budget_reset": False},
    }
    return FakeRecords(
        {("controls", "job-controls-smoke/report.json"): report},
        {"controls": {"files": {"transcripts/0001.json": {}}}},
    )


def test_native_lifecycle_absence_is_insufficient(checker):
    gate = checker.Gate(controls_records(core=False), "ubuntu-24.04")
    problem(checker, checker.INSUFFICIENT, "native_lifecycle_missing", gate.old_formats)


@pytest.mark.parametrize(
    "mutation,diagnostic",
    [
        ("profile", "core_native_profile_mismatch"),
        ("lifecycle", "core_claims_native_lifecycle"),
        ("native_scope", "native_scope_mismatch"),
    ],
)
def test_observed_core_native_contradictions_are_rejected(checker, mutation, diagnostic):
    records = controls_records(core=True)
    report = records.values[("controls", "job-controls-smoke/report.json")]
    if mutation == "profile":
        report["core_only_profile"] = False
    elif mutation == "lifecycle":
        report["native_lifecycle"] = {"research_after_ack_unchanged": True}
    else:
        report["scope"]["actual_native_controls"] = True
    problem(checker, checker.REJECTED, diagnostic, checker.Gate(records, "core").old_formats)


def test_wrong_backup_driver_pin_is_rejected_before_deeper_helpers(checker):
    records = FakeRecords(
        {
            ("backup", "report.json"): {
                "schema_version": 1,
                "kind": "installed_dataset_backup_rehearsal_v1",
                "accepted": True,
                "failure": None,
                "source_driver_sha256": "0" * 64,
            }
        }
    )
    problem(
        checker, checker.REJECTED, "backup_report_driver_pin", checker.Gate(records, "core").run
    )


DRIVER_PINS = {
    "pr128-v1": "9c5a16107bd61910a4afa72497c1f03380d7271a0005156fbe619913f16beb76",
    "prior-report-json8-v1": "b1be2e28c3dc8d89e67bdfa6370f20440b56d3cec5410150691cfc22a87abff9",
}


def driver_text(revision):
    # Archived source is inert text, never imported or executed by these tests.
    path = (
        ROOT / "tests/fixtures/recovery/pr128-backup-driver.py.txt"
        if revision == "pr128-v1"
        else ROOT / "scripts/smoke_dataset_backup.py"
    )
    return path.read_bytes().decode("utf-8")


def test_driver_registry_is_literal_and_legacy_remains_the_default(checker):
    assert checker.BACKUP_DRIVER_REVISIONS == DRIVER_PINS
    assert checker.DEFAULT_BACKUP_DRIVER_REVISION == "pr128-v1"
    assert checker.BACKUP_DRIVER_SHA == DRIVER_PINS["pr128-v1"]
    for revision, expected in DRIVER_PINS.items():
        assert checker.sha(driver_text(revision).encode()) == expected
        assert checker.select_backup_driver_sha256(revision) == expected
    gate = checker.Gate(FakeRecords({}), "core")
    assert gate.backup_driver_sha256 == DRIVER_PINS["pr128-v1"]


def test_report_pin_records_selection_and_default_shape_stays_legacy(checker, roots):
    default = checker.check_recovery("core", roots)
    legacy = checker.check_recovery("core", roots, backup_driver_revision="pr128-v1")
    current = checker.check_recovery("core", roots, backup_driver_revision="prior-report-json8-v1")
    assert default.keys() == legacy.keys() == current.keys()
    for report in (default, legacy):
        assert report["backup_driver_sha256"] == DRIVER_PINS["pr128-v1"]
    assert current["backup_driver_sha256"] == DRIVER_PINS["prior-report-json8-v1"]
    for report in (default, legacy, current):
        assert report["status"] == checker.INSUFFICIENT
        assert report["inputs_unchanged"] is True
    default["budget"].pop("elapsed_seconds")
    legacy["budget"].pop("elapsed_seconds")
    assert default == legacy


@pytest.mark.parametrize("revision", ["unknown", "", None, [], {"revision": "pr128-v1"}])
def test_unknown_revision_refuses_before_roots_budget_or_inventory(checker, monkeypatch, revision):
    def forbidden(*args, **kwargs):
        pytest.fail("unknown revision must refuse before input IO or budget construction")

    monkeypatch.setattr(checker, "Path", forbidden)
    monkeypatch.setattr(checker, "ReadBudget", forbidden)
    monkeypatch.setattr(checker.Records, "capture", forbidden)
    report = checker.check_recovery("core", object(), object(), backup_driver_revision=revision)
    assert report["status"] == checker.INSUFFICIENT and checker.exit_for(report) == 2
    assert report["issues"] == [
        {"status": checker.INSUFFICIENT, "diagnostic": "unsupported_backup_driver_revision"}
    ]
    assert report["backup_driver_sha256"] == "UNKNOWN"
    assert report["inputs_before"] == report["inputs_after"] == report["checks"] == {}
    assert report["inventory_complete"] == {"before": False, "after": False}
    assert report["inputs_unchanged"] == "UNKNOWN"
    assert report["budget"]["read_bytes_charged"] == 0
    assert report["budget"]["read_bytes_confirmed"] == 0


@pytest.mark.parametrize("revision", list(DRIVER_PINS))
@pytest.mark.parametrize(
    "mutation,diagnostic",
    [
        ("none", None),
        ("header", "backup_report_driver_pin"),
        ("admission", "backup_helper_driver_pin"),
        ("completion", "backup_helper_driver_pin"),
        ("full_entry", "backup_helper_driver_pin"),
        ("tampered_entry", "backup_helper_driver_pin"),
        ("all_stage_argv", "child_argv_admission_binding"),
        ("duplicate_stage_argv", "child_argv_admission_binding"),
    ],
)
def test_selected_driver_binds_coherently_rehashed_records(
    checker, roots, monkeypatch, revision, mutation, diagnostic
):
    other = next(item for item in DRIVER_PINS if item != revision)
    expected = DRIVER_PINS[revision]
    argv = [
        "/reviewed/python",
        "-I",
        "-B",
        "--worker",
        "identity",
        "--grant",
        "[0,0,0]",
        "--driver-sha256",
        expected,
    ]
    entry = ["-c", "inert saved source", driver_text(revision)]
    admitted = {
        "case": "identity",
        "number": "0001",
        "pid": None,
        "started": False,
        "actual_execution": "UNKNOWN",
        "driver_sha256": expected,
        "entry": list(entry),
        "argv": list(argv),
        "grant_charged": [0, 0, 0],
        "charged_child": 1,
    }
    done = {
        "case": "identity",
        "pid": 42,
        "started": True,
        "exit_code": 0,
        "actual_execution": "COMPLETED",
        "output_complete": True,
        "cleanup": None,
        "driver_sha256": expected,
        "entry": list(entry),
        "argv": list(argv),
    }
    started = {"pid": 42, "argv": list(argv)}
    report = {
        "schema_version": 1,
        "kind": "installed_dataset_backup_rehearsal_v1",
        "accepted": True,
        "failure": None,
        "source_driver_sha256": expected,
        "scope": {
            "beta": False,
            "external_humans": "PENDING",
            "fixture_only": True,
            "m1": "DISABLED",
            "product_backup_api": False,
            "research_execution": False,
        },
        "budget": child_budget(checker),
        "interpreter_identity": {"executable": "/reviewed/python"},
    }
    if mutation == "header":
        report["source_driver_sha256"] = DRIVER_PINS[other]
    elif mutation in ("admission", "completion"):
        target = admitted if mutation == "admission" else done
        target["driver_sha256"] = DRIVER_PINS[other]
        target["entry"][2] = driver_text(other)
    elif mutation == "full_entry":
        for target in (admitted, done):
            target["driver_sha256"] = DRIVER_PINS[other]
            target["entry"][2] = driver_text(other)
    elif mutation == "tampered_entry":
        for target in (admitted, done):
            target["entry"][2] += "\n# changed inert source\n"
    elif mutation == "all_stage_argv":
        for target in (admitted, started, done):
            target["argv"][-1] = DRIVER_PINS[other]
    elif mutation == "duplicate_stage_argv":
        for target in (admitted, started, done):
            target["argv"].extend(["--driver-sha256", DRIVER_PINS[other]])
    values = {
        "report.json": report,
        "transcripts/0001-admission.json": admitted,
        "transcripts/0001-started.json": started,
        "transcripts/0001-completion.json": done,
    }
    for name, value in values.items():
        add_record(checker, roots["backup"], name, checker.canonical(value))
    records = records_for(checker, roots)
    gate = checker.Gate(records, "core", backup_driver_revision=revision)
    # Exercise manifests, header and first-child pin boundaries only. The real
    # four-profile remote G01 remains responsible for full B01--B08 acceptance.
    monkeypatch.setattr(gate, "old_roots", lambda report: None)
    monkeypatch.setattr(gate, "old_formats", lambda: None)
    if diagnostic:
        problem(checker, checker.REJECTED, diagnostic, gate.run)
    else:
        # Missing next-stage data proves all preceding pin/argv checks passed;
        # it deliberately cannot manufacture a whole-gate PASS.
        with pytest.raises(KeyError, match="image_grant_charged"):
            gate.run()


def test_report_is_new_disjoint_and_byte_exact(checker, roots, tmp_path):
    destination = tmp_path / "result.json"
    report = {"status": checker.INSUFFICIENT, "message": "保留已知结果"}
    before = {role: (root / "artifact-files.json").read_bytes() for role, root in roots.items()}
    checker.write_report(destination, report, roots.values())
    assert destination.read_bytes() == checker.canonical(report)
    assert {
        role: (root / "artifact-files.json").read_bytes() for role, root in roots.items()
    } == before
    with pytest.raises(FileExistsError):
        checker.write_report(destination, {"replacement": True}, roots.values())
    assert destination.read_bytes() == checker.canonical(report)


def test_report_inside_input_is_refused_without_creating_file(checker, roots):
    destination = roots["backup"] / "new-report.json"
    with pytest.raises(ValueError, match="disjoint"):
        checker.write_report(destination, {}, roots.values())
    assert not destination.exists()


def test_dangling_output_symlink_is_preserved_and_not_followed(checker, roots, tmp_path):
    target = tmp_path / "not-yet-existing.json"
    destination = tmp_path / "report-link.json"
    destination.symlink_to(target)
    with pytest.raises(FileExistsError):
        checker.write_report(destination, {}, roots.values())
    assert destination.is_symlink() and destination.readlink() == target
    assert not target.exists()


def test_oversized_report_does_not_create_output(checker, roots, tmp_path):
    destination = tmp_path / "report.json"
    problem(
        checker,
        checker.INSUFFICIENT,
        "report_size_limit",
        checker.write_report,
        destination,
        {"oversized": "x" * checker.MIB},
        roots.values(),
    )
    assert not destination.exists()


def test_short_report_write_keeps_actual_prefix_and_raises(checker, roots, tmp_path, monkeypatch):
    destination = tmp_path / "report.json"
    original_open = Path.open

    class ShortWriter:
        def __init__(self, stream):
            self.stream = stream

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return self.stream.__exit__(*args)

        def write(self, raw):
            return self.stream.write(raw[:5])

    def open_selected(path, mode="r", *args, **kwargs):
        stream = original_open(path, mode, *args, **kwargs)
        return ShortWriter(stream) if path == destination and mode == "xb" else stream

    monkeypatch.setattr(Path, "open", open_selected)
    report = {"status": checker.INSUFFICIENT, "known": "prefix"}
    with pytest.raises(OSError, match="Incomplete"):
        checker.write_report(destination, report, roots.values())
    assert destination.read_bytes() == checker.canonical(report)[:5]


def test_cli_report_io_failure_returns_two_with_no_success_stdout(
    checker, roots, tmp_path, monkeypatch, capsys
):
    destination = tmp_path / "existing.json"
    destination.write_bytes(b"preserved")
    argv = ["check_minimum_recovery.py", "--profile", "core", "--report", str(destination)]
    for role, path in roots.items():
        argv.extend(["--" + role + "-records", str(path)])
    monkeypatch.setattr(checker.sys, "argv", argv)
    assert checker.main() == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    diagnostic = json.loads(captured.err)
    assert diagnostic["status"] == checker.INSUFFICIENT and diagnostic["report_persisted"] is False
    assert destination.read_bytes() == b"preserved"
