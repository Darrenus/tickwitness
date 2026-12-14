"""Qualify precharges and coherent disposable mutations without research execution."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def module():
    scripts = Path(__file__).parents[1] / "scripts"
    sys.path.insert(0, str(scripts))
    try:
        spec = importlib.util.spec_from_file_location(
            "recovery_qualification_test", scripts / "qualify_minimum_recovery.py"
        )
        value = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = value
        spec.loader.exec_module(value)
    finally:
        sys.path.remove(str(scripts))
    return value


@pytest.fixture
def owner(module, tmp_path):
    roots = {role: tmp_path / role for role in module.ROLES}
    for root in roots.values():
        root.mkdir(mode=0o700)
    (roots["controls"] / "controls").mkdir()
    (roots["controls"] / "controls/core-worker.py").write_bytes(b"synthetic inert worker bytes\n")
    backup = roots["backup"]
    (backup / "transcripts").mkdir()
    observations = []
    children = [{"actual_operation_counters": {}} for _ in range(11)]
    for case, number, charged in (("B01", "0002", [2, 1, 1]), ("B08", "0011", [3, 1, 2])):
        directory = backup / "cases" / case
        directory.mkdir(parents=True)
        actual = {
            "operations_started": charged[0],
            "operations_returned": charged[0],
            "sqlite_backup_started": 1,
            "sqlite_backup_completed": 1,
            "restore_attempts_started": charged[2],
            "restore_publications": 1,
        }
        operation = {
            "kind": "restore",
            "fault": "parent_fsync",
            "published": True,
            "outcome": "IO_UNCONFIRMED",
            "durability": "UNKNOWN",
            "fault_hits": [{"origin": "injected_boundary", "errno": 5}],
        }
        data = {
            "case_id": case,
            "charged": charged,
            "actual": actual,
            "observations": [operation] if case == "B08" else [],
        }
        for name in (case + "-result.json", "parent-observation.json"):
            (directory / name).write_bytes(module.canonical(data))
        if case == "B08":
            (directory / "operation-3.json").write_bytes(module.canonical(operation))
        raw = module.canonical(data) + b"\n"
        (backup / "transcripts" / (number + ".stdout.bin")).write_bytes(raw)
        done = {
            "actual_operation_counters": actual,
            "stdout_raw": {
                "path": "transcripts/" + number + ".stdout.bin",
                "sha256": module.sha(raw),
                "size_bytes": len(raw),
            },
            "stdout_preview": raw.decode(),
            "decoded_previews_complete": True,
        }
        (backup / "transcripts" / (number + "-completion.json")).write_bytes(module.canonical(done))
        parent_raw = (directory / "parent-observation.json").read_bytes()
        observations.append(
            {
                "case_id": case,
                "record": f"cases/{case}/parent-observation.json",
                "sha256": module.sha(parent_raw),
                "size_bytes": len(parent_raw),
                "actual": actual,
                "charged": charged,
            }
        )
        children[int(number) - 1]["actual_operation_counters"] = actual
    (backup / "cases/B01/source").mkdir()
    (backup / "cases/B01/source/catalog.sqlite3").write_bytes(
        b"inert fixture, never queried as SQL\n"
    )
    report = {
        "observations": observations,
        "budget": {
            "children": children,
            "transcript_bytes_charged": sum(
                p.stat().st_size for p in (backup / "transcripts").iterdir()
            ),
        },
    }
    (backup / "report.json").write_bytes(module.canonical(report))
    for root in roots.values():
        hashes = {
            str(p.relative_to(root)): module.sha(p.read_bytes())
            for p in root.rglob("*")
            if p.is_file()
        }
        (root / "artifact-files.json").write_bytes(module.canonical(hashes))
    records = tmp_path / "records"
    records.mkdir(mode=0o700)
    value = module.Qualification("core", roots, records)
    value.original = module.Records(roots, module.ReadBudget(parent=value.shared))
    value.original.capture()
    return value


def tree(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("case,real_case,number", [("G03", "B01", "0002"), ("G05", "B08", "0011")])
def test_semantic_mutations_rehash_every_checked_reference(module, owner, case, real_case, number):
    before = {role: tree(root) for role, root in owner.roots.items()}
    (owner.records / case).mkdir()
    roots, fault = owner.mutate(case)
    copied = roots["backup"]
    manifest = json.loads((copied / "artifact-files.json").read_bytes())
    assert manifest == {
        name: module.sha(raw) for name, raw in tree(copied).items() if name != "artifact-files.json"
    }
    report = json.loads((copied / "report.json").read_bytes())
    ref = next(item for item in report["observations"] if item["case_id"] == real_case)
    raw_parent = (copied / ref["record"]).read_bytes()
    parent = json.loads(raw_parent)
    stdout = (copied / "transcripts" / (number + ".stdout.bin")).read_bytes()
    done = json.loads((copied / "transcripts" / (number + "-completion.json")).read_bytes())
    worker = json.loads((copied / "cases" / real_case / (real_case + "-result.json")).read_bytes())
    assert parent == worker == json.loads(stdout)
    assert ref["sha256"] == module.sha(raw_parent) and ref["size_bytes"] == len(raw_parent)
    assert done["stdout_raw"]["sha256"] == module.sha(stdout) and done["stdout_raw"][
        "size_bytes"
    ] == len(stdout)
    assert done["stdout_preview"] == stdout[:4096].decode()
    assert parent["actual"] == done["actual_operation_counters"] == ref["actual"]
    assert (
        report["budget"]["children"][int(number) - 1]["actual_operation_counters"]
        == parent["actual"]
    )
    assert report["budget"]["transcript_bytes_charged"] == sum(
        p.stat().st_size for p in (copied / "transcripts").iterdir()
    )
    if case == "G03":
        assert parent["actual"]["operations_started"] > parent["charged"][0]
        assert fault["intended_diagnostic"] == "actual_exceeds_charged"
    else:
        operation = parent["observations"][0]
        assert (
            operation["outcome"] == "COMPLETED"
            and operation["durability"] == "SYNC_CONFIRMED_IN_REHEARSAL"
        )
        assert operation["fault_hits"] == [{"origin": "injected_boundary", "errno": 5}]
        assert json.loads((copied / "cases/B08/operation-3.json").read_bytes()) == operation
        assert fault["intended_diagnostic"] == "B08_postpublish_unknown"
    assert {role: tree(root) for role, root in owner.roots.items()} == before


@pytest.mark.parametrize("case", ["G02", "G04", "G06"])
def test_other_negatives_keep_originals_and_intended_fault(module, owner, case):
    before = {role: tree(root) for role, root in owner.roots.items()}
    (owner.records / case).mkdir()
    roots, fault = owner.mutate(case)
    copied = roots[fault["copied_role"]]
    manifest = json.loads((copied / "artifact-files.json").read_bytes())
    target = copied / fault["target"]
    if case == "G02":
        assert module.sha(target.read_bytes()) != manifest[fault["target"]]
    elif case == "G04":
        assert not target.exists() and fault["target"] not in manifest
        done = json.loads((copied / "transcripts/0002-completion.json").read_bytes())
        assert done["stdout_raw"]["path"] == fault["target"]
    else:
        assert module.sha(target.read_bytes()) == manifest[fault["target"]]
        assert target.read_bytes() != (owner.roots["controls"] / fault["target"]).read_bytes()
        assert fault["backup_inventories_unchanged"] is True
    assert {role: tree(root) for role, root in owner.roots.items()} == before


def test_precharge_remains_when_admission_cannot_be_saved(module, owner, monkeypatch):
    (owner.records / "G01").mkdir()
    calls = []

    def fail(*args, **kwargs):
        raise OSError("controlled persistence failure")

    monkeypatch.setattr(module, "write_report", fail)
    monkeypatch.setattr(module, "check_recovery", lambda *args, **kwargs: calls.append(True))
    with pytest.raises(OSError, match="persistence"):
        owner.run_case("G01", owner.roots, {})
    assert owner.calls == 1 and calls == [] and owner.observations == []


def test_seventh_invocation_is_never_started(module, owner, monkeypatch):
    owner.calls = 6
    monkeypatch.setattr(
        module, "check_recovery", lambda *args, **kwargs: pytest.fail("seventh call")
    )
    with pytest.raises(module.EvidenceProblem, match="six_invocation_limit"):
        owner.run_case("G06", owner.roots, {})
    assert owner.calls == 6


def test_copy_limit_refuses_before_writing(module, owner):
    owner.copy_charged = 128 * module.MIB - 1
    target = owner.records / "absent"
    with pytest.raises(module.EvidenceProblem, match="copy_limit"):
        owner.write_copy(target, b"ab", new=True)
    assert not target.exists() and owner.copy_charged == 128 * module.MIB - 1


def test_partial_real_write_is_preserved_and_not_refunded(module, owner, monkeypatch):
    target = owner.records / "partial"
    actual_open = Path.open

    class Short:
        def __enter__(self):
            self.stream = actual_open(target, "xb")
            return self

        def __exit__(self, *args):
            self.stream.close()

        def write(self, raw):
            return self.stream.write(raw[:2])

    monkeypatch.setattr(
        Path, "open", lambda p, *a, **k: Short() if p == target else actual_open(p, *a, **k)
    )
    with pytest.raises(OSError, match="Short disposable"):
        owner.write_copy(target, b"abcdef", new=True)
    assert owner.copy_charged == 6 and owner.copy_confirmed == 2
    with actual_open(target, "rb") as stream:
        assert stream.read() == b"ab"


def test_wrong_semantic_oracle_cannot_pass_qualification(module, owner, monkeypatch):
    (owner.records / "G03").mkdir()
    owner.calls = 2
    monkeypatch.setattr(
        module,
        "check_recovery",
        lambda *a, **k: {
            "status": module.REJECTED,
            "issues": [{"diagnostic": "artifact_file_hash_mismatch"}],
            "inputs_unchanged": True,
        },
    )
    with pytest.raises(module.EvidenceProblem, match="unexpected_result"):
        owner.run_case("G03", owner.roots, {})
    assert owner.calls == 3 and owner.observations[-1]["required_oracle_hit"] is False


def test_expired_shared_budget_stops_before_invocation(module, owner, monkeypatch):
    owner.shared.deadline = 0
    monkeypatch.setattr(module, "check_recovery", lambda *a, **k: pytest.fail("expired call"))
    with pytest.raises(module.EvidenceProblem, match="deadline"):
        owner.run_case("G01", owner.roots, {})
    assert owner.calls == 0 and owner.copy_charged == 0


@pytest.mark.parametrize("revision", ["pr128-v1", "prior-report-json8-v1"])
def test_one_explicit_revision_and_one_budget_reach_all_six_calls(
    module, owner, monkeypatch, revision
):
    owner = module.Qualification(
        "core", owner.roots, owner.records, clock=lambda: 0.0, backup_driver_revision=revision
    )
    calls = []

    def inspect(profile, roots, *, budget, backup_driver_revision):
        number = len(calls)
        calls.append((profile, roots, budget, backup_driver_revision))
        case = module.CASES[number]
        return {
            "status": module.EXPECTED[number],
            "issues": []
            if case == "G01"
            else [{"diagnostic": module.EXPECTED_DIAGNOSTICS[case]}],
            "inputs_unchanged": True,
        }

    monkeypatch.setattr(module, "check_recovery", inspect)
    for case in module.CASES:
        (owner.records / case).mkdir()
        owner.run_case(case, owner.roots, {})
    assert len(calls) == owner.calls == 6
    assert all(item[0] == "core" and item[1] is owner.roots for item in calls)
    assert all(item[2] is owner.shared and item[3] == revision for item in calls)
    assert owner.shared.limit == 1024 * module.MIB
    assert owner.shared.deadline - owner.shared.started == 90
    with pytest.raises(module.EvidenceProblem, match="six_invocation_limit"):
        owner.run_case("G06", owner.roots, {})
    assert len(calls) == 6


def test_qualification_unknown_revision_does_not_normalize_or_read_inputs(module, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("unknown qualification revision accessed inputs")

    monkeypatch.setattr(module, "Path", forbidden)
    monkeypatch.setattr(module, "ReadBudget", forbidden)
    with pytest.raises(module.EvidenceProblem, match="unsupported_backup_driver_revision"):
        module.Qualification("core", object(), object(), backup_driver_revision="unknown")
