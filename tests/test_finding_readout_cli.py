"""Markdown reads the existing sealed finding once; JSON and refusals stay intact."""

import argparse
import json
import re
import shutil

import pytest
from test_evidence_bundles import artifacts as baseline_artifacts
from test_finding_readout import SECTIONS, finding_package
from test_tagged_finding_diagnostics_cli import guard, missing_context
from test_tagged_pair_diagnostics import inventory

from tickwitness import cli_finding_readout as renderer
from tickwitness import cli_tagged_findings as finding_cli
from tickwitness.application import finding_readout as application
from tickwitness.application.research import ConfirmationAccessDenied
from tickwitness.application.tagged_findings import verify_finding_package
from tickwitness.cli import main
from tickwitness.domain.evidence.run_records import EvidenceValidationError, canonical
from tickwitness.infrastructure.evidence_bundles import export_bundle
from tickwitness.infrastructure.tagged_finding_bundles import export_tagged_finding_bundle


def arguments(root, *, output_format=None, expected=None):
    result = ["verify-tagged-findings", str(root)]
    if expected is not None:
        result.extend(["--expected-bundle-id", expected])
    if output_format is not None:
        result.extend(["--format", output_format])
    return result


def blocks(text):
    """Independently decode complete fences, preserving their physical section order."""
    lines = text.splitlines()
    result = {}
    position = 0
    while position < len(lines):
        if not lines[position].startswith("## "):
            position += 1
            continue
        name = lines[position][3:]
        assert name not in result
        position += 1
        while position < len(lines) and lines[position] == "":
            position += 1
        opened = re.fullmatch(r"(`{3,})json", lines[position])
        assert opened is not None
        fence = opened[1]
        position += 1
        start = position
        while position < len(lines) and lines[position] != fence:
            position += 1
        assert position < len(lines)
        result[name] = json.loads("\n".join(lines[start:position]))
        position += 1
    assert tuple(result) == SECTIONS
    return result


def sealed(root, case="false_false"):
    package = finding_package(case)
    assert export_tagged_finding_bundle(root, package.artifacts) == package
    return package


@pytest.mark.parametrize("case", ["false_false", "true_false", "true_true"])
def test_markdown_reads_once_fully_verifies_once_then_renders_all_twelve_blocks(
    tmp_path, capsys, monkeypatch, case
):
    root = tmp_path / "finding"
    package = sealed(root, case)
    expected = application.read_finding_readout(package, expected_bundle_id=package.bundle_id)
    before = inventory(tmp_path)
    real_read = finding_cli.read_tagged_finding_bundle
    real_verify = application.verify_finding_package
    real_render = finding_cli.render_finding_readout
    events = []

    def read(path):
        events.append("read")
        result = real_read(path)
        events.append("loaded")
        return result

    def verify(value, **options):
        assert value == package and options["expected_bundle_id"] == package.bundle_id
        events.append("verify")
        result = real_verify(value, **options)
        events.append("verified")
        return result

    def render(value):
        events.append("render")
        result = real_render(value)
        events.append("rendered")
        return result

    attempts = guard(monkeypatch)
    monkeypatch.setattr(finding_cli, "read_tagged_finding_bundle", read)
    monkeypatch.setattr(application, "verify_finding_package", verify)
    monkeypatch.setattr(finding_cli, "render_finding_readout", render)
    assert main(arguments(root, output_format="markdown", expected=package.bundle_id)) == 0
    streams = capsys.readouterr()
    assert streams.err == "" and streams.out.startswith("# ") and streams.out.endswith("\n")
    assert blocks(streams.out) == expected.document
    assert events == ["read", "loaded", "verify", "verified", "render", "rendered"]
    assert inventory(tmp_path) == before and attempts == []


@pytest.mark.parametrize("case", ["false_false", "true_false", "true_true"])
@pytest.mark.parametrize("output_format", [None, "json"])
def test_default_and_explicit_json_keep_original_receipt_bytes_and_original_verifier_path(
    tmp_path, capsys, monkeypatch, case, output_format
):
    root = tmp_path / "finding"
    package = sealed(root, case)
    expected = verify_finding_package(package, expected_bundle_id=package.bundle_id)
    before = inventory(tmp_path)
    real_read = finding_cli.read_tagged_finding_bundle
    real_verify = finding_cli.verify_finding_package
    events = []

    def forbidden(*args, **kwargs):
        raise AssertionError("JSON must not enter the new readout or renderer")

    def read(path):
        events.append("read")
        return real_read(path)

    def verify(value, **options):
        events.append("verify")
        return real_verify(value, **options)

    attempts = guard(monkeypatch)
    monkeypatch.setattr(finding_cli, "read_finding_readout", forbidden)
    monkeypatch.setattr(finding_cli, "render_finding_readout", forbidden)
    monkeypatch.setattr(finding_cli, "read_tagged_finding_bundle", read)
    monkeypatch.setattr(finding_cli, "verify_finding_package", verify)
    assert main(arguments(root, output_format=output_format, expected=package.bundle_id)) == 0
    streams = capsys.readouterr()
    assert streams.err == "" and streams.out.encode() == canonical(expected) + b"\n"
    assert events == ["read", "verify"]
    assert inventory(tmp_path) == before and attempts == []


def test_markdown_is_byte_identical_on_repeat_and_relocation(tmp_path, capsys, monkeypatch):
    source = tmp_path / "original"
    package = sealed(source)
    moved = tmp_path / "different-parent" / "relocated"
    moved.parent.mkdir()
    shutil.copytree(source, moved)
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    outputs = []
    for path in (source, source, moved):
        assert main(arguments(path, output_format="markdown", expected=package.bundle_id)) == 0
        streams = capsys.readouterr()
        assert streams.err == ""
        outputs.append(streams.out.encode())
    assert outputs[0] == outputs[1] == outputs[2]
    assert str(tmp_path).encode() not in outputs[0]
    assert inventory(tmp_path) == before and attempts == []


@pytest.mark.parametrize("gate", ["confirmation", "malformed-pin"])
def test_markdown_early_gates_precede_reader_and_renderer(tmp_path, capsys, monkeypatch, gate):
    def forbidden(*args, **kwargs):
        raise AssertionError("The original gate must precede finding IO or presentation")

    monkeypatch.setattr(finding_cli, "read_tagged_finding_bundle", forbidden)
    monkeypatch.setattr(finding_cli, "render_finding_readout", forbidden)
    attempts = guard(monkeypatch)
    argv = arguments(tmp_path / "absent", output_format="markdown", expected="invalid")
    if gate == "confirmation":
        argv.extend(["--split", "confirmation"])
    assert main(argv) == (5 if gate == "confirmation" else 2)
    streams = capsys.readouterr()
    error = json.loads(streams.err)["error"]
    assert streams.out == "" and set(error) == {"code", "message"}
    assert error["code"] == (
        "confirmation_access_denied" if gate == "confirmation" else "invalid_research_evidence"
    )
    assert inventory(tmp_path) == {} and attempts == []


@pytest.mark.parametrize("gate", ["confirmation", "malformed-pin", "format"])
def test_direct_namespace_unknown_format_preserves_prior_gate_order(
    tmp_path, capsys, monkeypatch, gate
):
    def forbidden(*args, **kwargs):
        raise AssertionError("Invalid format must not open a finding")

    monkeypatch.setattr(finding_cli, "read_tagged_finding_bundle", forbidden)
    attempts = guard(monkeypatch)
    namespace = argparse.Namespace(
        command="verify-tagged-findings",
        directory=tmp_path / "absent",
        expected_bundle_id="invalid" if gate != "format" else "0" * 64,
        split="confirmation" if gate == "confirmation" else "development",
        format="html",
    )
    failure = ConfirmationAccessDenied if gate == "confirmation" else EvidenceValidationError
    with pytest.raises(failure) as caught:
        finding_cli.execute(namespace)
    if gate == "malformed-pin":
        assert "Identity" in str(caught.value)
    elif gate == "format":
        assert "format" in str(caught.value)
    streams = capsys.readouterr()
    assert streams.out == streams.err == ""
    assert inventory(tmp_path) == {} and attempts == []


def test_argparse_unknown_format_keeps_parser_stderr(tmp_path, capsys, monkeypatch):
    attempts = guard(monkeypatch)
    with pytest.raises(SystemExit) as caught:
        main(arguments(tmp_path / "absent", output_format="html"))
    streams = capsys.readouterr()
    assert caught.value.code == 2 and streams.out == ""
    assert "invalid choice" in streams.err and "--format" in streams.err
    assert inventory(tmp_path) == {} and attempts == []


@pytest.mark.parametrize("command", ["issue-tagged-findings", "inspect-tagged-finding-protocol"])
def test_format_is_not_added_to_authority_or_issuer(tmp_path, capsys, monkeypatch, command):
    argv = [command, "0" * 64]
    if command == "issue-tagged-findings":
        argv.extend(
            [
                str(tmp_path / "source"),
                "--expected-bundle-id",
                "1" * 64,
                "--output",
                str(tmp_path / "output"),
            ]
        )
    argv.extend(["--registry", str(tmp_path / "registry"), "--format", "markdown"])
    attempts = guard(monkeypatch)
    with pytest.raises(SystemExit) as caught:
        main(argv)
    streams = capsys.readouterr()
    assert caught.value.code == 2 and streams.out == "" and "--format" in streams.err
    assert inventory(tmp_path) == {} and attempts == []


@pytest.mark.parametrize(
    "fault",
    [
        "missing-leaf",
        "missing-root",
        "missing-manifest",
        "corrupt-object",
        "rehashed-report",
        "wrong-profile",
        "wrong-pin",
        "wrong-pin-and-missing",
        "noncanonical",
        "standalone-report",
    ],
)
def test_failed_markdown_keeps_exact_json_refusal_and_never_prints_a_heading(
    tmp_path, capsys, monkeypatch, fault
):
    root = tmp_path / "finding"
    package = finding_package()
    reference = package.manifest["roles"]["finding_report"]
    if fault == "wrong-profile":
        export_bundle(root, baseline_artifacts())
    elif fault == "standalone-report":
        root.write_bytes(package.artifacts["finding_report"])
    elif fault != "missing-root":
        payload = package.artifacts
        if fault == "rehashed-report":
            report = json.loads(payload["finding_report"])
            report["finalization"]["report_publication_state"] = "PUBLISHED"
            payload["finding_report"] = canonical(report)
        export_tagged_finding_bundle(root, payload)
        if fault in {"missing-leaf", "wrong-pin-and-missing"}:
            (root / reference["ref"]).unlink()
        elif fault == "missing-manifest":
            (root / "manifest.json").unlink()
        elif fault == "corrupt-object":
            victim = root / reference["ref"]
            body = victim.read_bytes()
            victim.write_bytes(b"!" + body[1:])
        elif fault == "noncanonical":
            manifest = root / "manifest.json"
            manifest.write_bytes(manifest.read_bytes() + b"\n")
    pin = "0" * 64 if fault in {"wrong-pin", "wrong-pin-and-missing"} else None
    expected_exit = (
        4 if fault == "missing-root" else 2 if fault in {"wrong-pin", "rehashed-report"} else 3
    )
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)

    def forbidden(*args, **kwargs):
        raise AssertionError("An invalid package must not enter the renderer")

    monkeypatch.setattr(finding_cli, "render_finding_readout", forbidden)
    refusals = []
    for output_format in (None, "markdown"):
        assert main(arguments(root, output_format=output_format, expected=pin)) == expected_exit
        streams = capsys.readouterr()
        assert streams.out == ""
        refusals.append(streams.err)
    assert refusals[0] == refusals[1]
    error = json.loads(refusals[1])["error"]
    if fault in {"missing-leaf", "wrong-pin-and-missing"}:
        missing_context(error, package, reference["sha256"])
    else:
        assert set(error) == {"code", "message"}
    assert inventory(tmp_path) == before and attempts == []


def test_complete_size_refusal_is_mapped_before_any_success_stdout(tmp_path, capsys, monkeypatch):
    root = tmp_path / "finding"
    package = sealed(root)
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    monkeypatch.setattr(renderer, "MAX_MARKDOWN_BYTES", 1)
    assert main(arguments(root, output_format="markdown", expected=package.bundle_id)) == 2
    streams = capsys.readouterr()
    assert streams.out == ""
    error = json.loads(streams.err)["error"]
    assert set(error) == {"code", "message"} and error["code"] == "invalid_research_evidence"
    assert "65536" in error["message"]
    assert inventory(tmp_path) == before and attempts == []
