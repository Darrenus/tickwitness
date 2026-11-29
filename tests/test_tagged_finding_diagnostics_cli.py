"""Fourteen-role file facts stay local to read-only finding verification."""

import builtins
import errno
import os
import shutil
from pathlib import Path

import pytest
from test_evidence_bundles import artifacts as baseline_artifacts
from test_search_evidence_bundles import artifacts as search_artifacts
from test_tagged_evidence_bundles import artifacts as pair_artifacts
from test_tagged_finding_bundles import ROLES as FINDING_ROLES
from test_tagged_finding_bundles import artifacts as finding_artifacts
from test_tagged_findings import finding_case as finding_case
from test_tagged_pair_diagnostics import inventory
from test_tagged_pair_diagnostics_cli import (
    error_output,
    generic,
    guard_reads,
    verify_arguments,
)

from tickwitness import cli_tagged_findings as finding_cli
from tickwitness.application.tagged_findings import verify_finding_package
from tickwitness.cli import main
from tickwitness.domain.evidence.run_records import canonical
from tickwitness.domain.evidence.tagged_finding_report import build_tagged_finding_report
from tickwitness.infrastructure import evidence_bundles as shared_io
from tickwitness.infrastructure.evidence_bundles import export_bundle
from tickwitness.infrastructure.search_evidence_bundles import export_search_evidence_bundle
from tickwitness.infrastructure.tagged_evidence_bundles import export_tagged_pair_bundle
from tickwitness.infrastructure.tagged_finding_bundles import (
    TaggedFindingMissingObjectError,
    export_tagged_finding_bundle,
)
from tickwitness.infrastructure.tagged_finding_registry import LocalTaggedFindingRegistry


def arguments(root, *, expected=None, command="verify-tagged-findings"):
    return verify_arguments(root, command=command, expected=expected)


def guard(monkeypatch, *, authority_root=None, authority_events=None, publication=None):
    """Use existing read guards; only one test permits an explicit export window."""
    attempts = guard_reads(
        monkeypatch, authority_root=authority_root, authority_events=authority_events
    )
    real_import = builtins.__import__
    real_write = shared_io._write_file
    real_rename = shared_io._rename_exclusive

    def forbidden(*args, **kwargs):
        attempts.append("unexpected_publication_or_native")
        raise AssertionError("Finding verification cannot publish or execute native code")

    def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
        names = [name, *(f"{name}.{item}" for item in (fromlist or ()) if isinstance(item, str))]
        if any(
            item.startswith(
                (
                    "tickwitness.infrastructure._nautilus_native",
                    "tickwitness.infrastructure._queue_native",
                    "tickwitness.infrastructure._tagged_queue_native",
                )
            )
            for item in names
        ):
            return forbidden()
        return real_import(name, globals, locals, fromlist, level)

    def write(*args, **kwargs):
        if publication is not None and publication["active"]:
            return real_write(*args, **kwargs)
        return forbidden(*args, **kwargs)

    def rename(*args, **kwargs):
        if publication is not None and publication["active"]:
            return real_rename(*args, **kwargs)
        return forbidden(*args, **kwargs)

    monkeypatch.setattr(shared_io, "_write_file", write)
    monkeypatch.setattr(shared_io, "_rename_exclusive", rename)
    monkeypatch.setattr(builtins, "__import__", guarded_import)
    return attempts


def missing_context(error, package, sha256):
    roles = sorted(
        role
        for role, reference in package.manifest["roles"].items()
        if reference["sha256"] == sha256
    )
    assert error == {
        "code": "research_store_integrity_or_io_failure",
        "message": error["message"],
        "reason": "tagged_finding_object_missing",
        "role": roles[0],
        "roles": roles,
        "sha256": sha256,
    }


@pytest.fixture
def semantic_finding(finding_case):
    case = finding_case
    report = build_tagged_finding_report(case.frozen.protocol, case.pair)
    package = export_tagged_finding_bundle(
        case.root / "finding",
        {
            **case.pair,
            "finding_protocol": case.frozen.protocol.canonical_bytes,
            "finding_report": report.canonical_bytes,
        },
    )
    expected = verify_finding_package(package, expected_bundle_id=package.bundle_id)
    return case, case.root / "finding", package, expected


def test_recorded_relocated_finding_keeps_exact_receipt_and_unverified_limits(
    semantic_finding, tmp_path, capsys, monkeypatch
):
    _, source, package, expected = semantic_finding
    copied = tmp_path / "relocated"
    shutil.copytree(source, copied)
    assert expected["finalization_status"] == "FINAL"
    assert expected["finalization_basis"] == "sealed_finding_evidence_content_v1"
    assert expected["report"]["finalization"]["report_publication_state"] == "UNASSERTED"
    for field in (
        "native_replayed",
        "author_signature_verified",
        "human_domain_approval_verified",
        "original_publication_verified",
        "confirmation_reference_checked",
        "full_attempt_ledger_checked",
        "ledger_commitment_checked",
    ):
        assert expected[field] is False
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    assert main(arguments(copied, expected=package.bundle_id)) == 0
    captured = capsys.readouterr()
    assert captured.err == "" and captured.out.encode() == canonical(expected) + b"\n"
    assert inventory(tmp_path) == before and attempts == []


@pytest.mark.parametrize("role", FINDING_ROLES)
def test_each_recorded_role_has_exact_finding_context_without_writes(
    semantic_finding, tmp_path, capsys, monkeypatch, role
):
    _, source, package, _ = semantic_finding
    copied = tmp_path / "damaged"
    shutil.copytree(source, copied)
    reference = package.manifest["roles"][role]
    (copied / reference["ref"]).unlink()
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    error = error_output(arguments(copied, expected=package.bundle_id), capsys)
    missing_context(error, package, reference["sha256"])
    assert str(tmp_path) not in error["message"]
    assert inventory(tmp_path) == before and attempts == []


@pytest.mark.parametrize("case", ["partial-alias", "all-aliases", "multiple-missing"])
def test_opaque_aliases_and_multiple_absences_report_only_declared_file_facts(
    tmp_path, capsys, monkeypatch, case
):
    payload = finding_artifacts()
    if case == "partial-alias":
        payload["finding_protocol"] = payload["finding_report"] = b"shared opaque bytes"
    elif case == "all-aliases":
        payload = dict.fromkeys(FINDING_ROLES, b"one opaque object for all fourteen roles")
    source = tmp_path / "source"
    package = export_tagged_finding_bundle(source, payload)
    copied = tmp_path / "damaged"
    shutil.copytree(source, copied)
    roles = (
        ("protocol", "raw", "finding_report")
        if case == "multiple-missing"
        else ("finding_report",)
    )
    missing = {package.manifest["roles"][role]["sha256"] for role in roles}
    for sha256 in sorted(missing, reverse=True):
        (copied / "objects" / "sha256" / sha256).unlink()
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    error = error_output(arguments(copied), capsys)
    missing_context(error, package, min(missing))
    assert inventory(tmp_path) == before and attempts == []


@pytest.mark.parametrize("missing", ["root", "manifest.json", "objects", "objects/sha256"])
def test_root_manifest_and_container_absence_keep_generic_original_routes(
    semantic_finding, tmp_path, capsys, monkeypatch, missing
):
    _, source, _, _ = semantic_finding
    copied = tmp_path / "damaged"
    if missing != "root":
        shutil.copytree(source, copied)
        victim = copied / missing
        if victim.is_dir():
            shutil.rmtree(victim)
        else:
            victim.unlink()
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    error = error_output(arguments(copied), capsys, 4 if missing == "root" else 3)
    code = (
        "research_evidence_not_found"
        if missing == "root"
        else "research_store_integrity_or_io_failure"
    )
    generic(error, code)
    assert inventory(tmp_path) == before and attempts == []


@pytest.mark.parametrize("damage", ["noncanonical", "corrupt-object", "rehashed-report"])
def test_invalid_bytes_and_rehashed_semantic_attacks_never_gain_missing_context(
    semantic_finding, tmp_path, capsys, monkeypatch, damage
):
    _, source, package, _ = semantic_finding
    copied = tmp_path / "damaged"
    if damage == "rehashed-report":
        payload = package.artifacts
        payload["finding_report"] = b'{"self_attested":true}'
        export_tagged_finding_bundle(copied, payload)
    else:
        shutil.copytree(source, copied)
        if damage == "noncanonical":
            manifest = copied / "manifest.json"
            manifest.write_bytes(manifest.read_bytes() + b"\n")
        else:
            victim = copied / package.manifest["roles"]["finding_report"]["ref"]
            original = victim.read_bytes()
            victim.write_bytes(b"!" + original[1:])
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    semantic = damage == "rehashed-report"
    error = error_output(arguments(copied), capsys, 2 if semantic else 3)
    code = "invalid_research_evidence" if semantic else "research_store_integrity_or_io_failure"
    generic(error, code)
    assert inventory(tmp_path) == before and attempts == []


@pytest.mark.parametrize("error_number", [errno.EACCES, errno.EIO, errno.ENOTDIR, errno.ELOOP])
def test_open_io_failure_cannot_be_classified_from_missing_object_words(
    semantic_finding, tmp_path, capsys, monkeypatch, error_number
):
    _, source, package, _ = semantic_finding
    sha256 = package.manifest["roles"]["finding_report"]["sha256"]
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    real_open = os.open
    observed = []

    def denied(path, flags, *args, **kwargs):
        if path == sha256 and kwargs.get("dir_fd") is not None:
            observed.append(path)
            raise OSError(error_number, "Missing tagged finding evidence object for role(s)")
        return real_open(path, flags, *args, **kwargs)

    with monkeypatch.context() as fault:
        fault.setattr(os, "open", denied)
        error = error_output(arguments(source), capsys)
    generic(error)
    assert observed and inventory(tmp_path) == before and attempts == []


def test_real_open_time_unlink_reports_the_leaf_that_actually_disappeared(
    semantic_finding, tmp_path, capsys, monkeypatch
):
    _, source, package, _ = semantic_finding
    copied = tmp_path / "open-race"
    shutil.copytree(source, copied)
    reference = package.manifest["roles"]["finding_report"]
    before = inventory(tmp_path)
    expected_after = dict(before)
    del expected_after[(copied / reference["ref"]).relative_to(tmp_path).as_posix()]
    attempts = guard(monkeypatch)
    real_open, real_unlink = os.open, os.unlink
    removed = []

    def disappear(path, flags, *args, **kwargs):
        if path == reference["sha256"] and kwargs.get("dir_fd") is not None and not removed:
            real_unlink(path, dir_fd=kwargs["dir_fd"])
            removed.append(path)
        return real_open(path, flags, *args, **kwargs)

    with monkeypatch.context() as fault:
        fault.setattr(os, "open", disappear)
        error = error_output(arguments(copied), capsys)
    missing_context(error, package, reference["sha256"])
    assert removed == [reference["sha256"]]
    assert inventory(tmp_path) == expected_after and attempts == []


def test_post_open_enoent_remains_generic_and_closes_the_open_descriptor(
    semantic_finding, tmp_path, capsys, monkeypatch
):
    _, source, package, _ = semantic_finding
    sha256 = package.manifest["roles"]["finding_report"]["sha256"]
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    real_open, real_fstat, real_close = os.open, os.fstat, os.close
    opened, closed = [], []

    def observe_open(path, flags, *args, **kwargs):
        descriptor = real_open(path, flags, *args, **kwargs)
        if path == sha256 and kwargs.get("dir_fd") is not None:
            opened.append(descriptor)
        return descriptor

    def fail_fstat(descriptor):
        if descriptor in opened:
            raise FileNotFoundError(errno.ENOENT, "post-open metadata unavailable")
        return real_fstat(descriptor)

    def observe_close(descriptor):
        closed.append(descriptor)
        return real_close(descriptor)

    with monkeypatch.context() as fault:
        fault.setattr(os, "open", observe_open)
        fault.setattr(os, "fstat", fail_fstat)
        fault.setattr(os, "close", observe_close)
        error = error_output(arguments(source), capsys)
    generic(error)
    assert len(opened) == 1 and opened[0] in closed
    with pytest.raises(OSError) as failure:
        real_fstat(opened[0])
    assert failure.value.errno == errno.EBADF
    assert inventory(tmp_path) == before and attempts == []


@pytest.mark.parametrize("gate", ["confirmation", "malformed-pin"])
def test_early_gate_precedes_finding_read_or_repository_construction(
    tmp_path, capsys, monkeypatch, gate
):
    def forbidden(*args, **kwargs):
        raise AssertionError("The gate must precede finding IO")

    monkeypatch.setattr(finding_cli, "read_tagged_finding_bundle", forbidden)
    attempts = guard(monkeypatch)
    argv = arguments(tmp_path / "absent", expected="invalid")
    if gate == "confirmation":
        argv.extend(["--split", "confirmation"])
    error = error_output(argv, capsys, 5 if gate == "confirmation" else 2)
    code = "confirmation_access_denied" if gate == "confirmation" else "invalid_research_evidence"
    generic(error, code)
    assert inventory(tmp_path) == {} and attempts == []


@pytest.mark.parametrize("missing_leaf", [False, True])
def test_well_formed_wrong_pin_follows_the_original_complete_finding_read(
    semantic_finding, tmp_path, capsys, monkeypatch, missing_leaf
):
    _, source, package, _ = semantic_finding
    reference = package.manifest["roles"]["finding_report"]
    if missing_leaf:
        (source / reference["ref"]).unlink()
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    error = error_output(arguments(source, expected="0" * 64), capsys, 3 if missing_leaf else 2)
    if missing_leaf:
        missing_context(error, package, reference["sha256"])
    else:
        generic(error, "invalid_research_evidence")
    assert inventory(tmp_path) == before and attempts == []


@pytest.mark.parametrize(
    ("profile", "command"),
    [
        ("baseline", "verify-tagged-findings"),
        ("pair", "verify-tagged-findings"),
        ("search", "verify-tagged-findings"),
        ("finding", "verify-evidence"),
        ("finding", "verify-tagged-queue-pair"),
        ("finding", "verify-search-evidence"),
    ],
)
def test_wrong_profiles_do_not_gain_finding_missing_context(
    tmp_path, capsys, monkeypatch, profile, command
):
    root = tmp_path / "wrong-profile"
    exporter, payload = {
        "baseline": (export_bundle, baseline_artifacts),
        "pair": (export_tagged_pair_bundle, pair_artifacts),
        "search": (export_search_evidence_bundle, search_artifacts),
        "finding": (export_tagged_finding_bundle, finding_artifacts),
    }[profile]
    package = exporter(root, payload())
    (root / package.manifest["roles"]["raw"]["ref"]).unlink()
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    error = error_output(arguments(root, command=command), capsys)
    generic(error)
    assert inventory(tmp_path) == before and attempts == []


def test_actual_issuer_post_publication_missing_leaf_stays_generic_and_retains_output(
    finding_case, capsys, monkeypatch
):
    case = finding_case
    source, registry, output = case.root / "pair", case.root / "registry", case.root / "issued"
    before_source, before_registry = inventory(source), inventory(registry)
    real_export = finding_cli.export_tagged_finding_bundle
    real_read = finding_cli.read_tagged_finding_bundle
    real_source_read = finding_cli.read_tagged_pair_bundle
    real_get, real_unlink = LocalTaggedFindingRegistry.get, os.unlink
    events, published, after_fault, typed = [], [], [], []
    publication = {"active": False}
    attempts = guard(
        monkeypatch,
        authority_root=registry,
        authority_events=events,
        publication=publication,
    )

    def authority_get(repository, protocol_id):
        assert protocol_id == case.finding_id
        events.append("authority_get")
        return real_get(repository, protocol_id)

    def source_read(path):
        assert Path(path) == source
        events.append("source")
        return real_source_read(path)

    def export_then_unlink(path, payload):
        assert Path(path) == output and published == []
        events.append("export")
        publication["active"] = True
        try:
            package = real_export(path, payload)
        finally:
            publication["active"] = False
        published.append(package)
        real_unlink(output / package.manifest["roles"]["finding_report"]["ref"])
        after_fault.append(inventory(case.root))
        return package

    def actual_reread(path):
        assert Path(path) == output and len(published) == 1
        events.append("reread")
        try:
            return real_read(path)
        except TaggedFindingMissingObjectError as error:
            typed.append(error)
            raise

    def no_cleanup(*args, **kwargs):
        attempts.append("post_publication_cleanup")
        raise AssertionError("The already published output must be preserved")

    monkeypatch.setattr(LocalTaggedFindingRegistry, "get", authority_get)
    monkeypatch.setattr(finding_cli, "read_tagged_pair_bundle", source_read)
    monkeypatch.setattr(finding_cli, "export_tagged_finding_bundle", export_then_unlink)
    monkeypatch.setattr(finding_cli, "read_tagged_finding_bundle", actual_reread)
    monkeypatch.setattr(os, "unlink", no_cleanup)
    monkeypatch.setattr(os, "remove", no_cleanup)
    monkeypatch.setattr(os, "rmdir", no_cleanup)
    monkeypatch.setattr(shutil, "rmtree", no_cleanup)
    error = error_output(
        [
            "issue-tagged-findings",
            case.finding_id,
            str(source),
            "--expected-bundle-id",
            case.source.bundle_id,
            "--registry",
            str(registry),
            "--output",
            str(output),
        ],
        capsys,
    )
    generic(error)
    assert events == ["authority_constructor", "authority_get", "source", "export", "reread"]
    assert len(published) == len(typed) == len(after_fault) == 1
    assert error["message"] == str(typed[0])
    assert output.is_dir() and (output / "manifest.json").is_file()
    assert not (output / published[0].manifest["roles"]["finding_report"]["ref"]).exists()
    assert inventory(case.root) == after_fault[0]
    assert inventory(source) == before_source and inventory(registry) == before_registry
    assert attempts == []
