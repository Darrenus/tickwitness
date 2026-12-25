"""Opt-in refusal views preserve machine routes and never reinterpret failed verification."""

import argparse
import json
from io import StringIO

import pytest

from tickwitness import cli
from tickwitness import cli_finding_errors as renderer
from tickwitness import cli_tagged_findings as finding_cli
from tickwitness.application.research import ConfirmationAccessDenied
from tickwitness.domain.evidence.run_records import EvidenceValidationError, canonical
from tickwitness.domain.evidence.tagged_finding_report import TaggedFindingIneligibleError
from tickwitness.infrastructure.evidence_bundles import (
    BundleError,
    BundleNotFoundError,
    export_bundle,
)
from tickwitness.infrastructure.tagged_finding_bundles import (
    TaggedFindingMissingObjectError,
    export_tagged_finding_bundle,
)

BOUNDARY = (
    "Verification did not complete; this is not evidence of no counterexample.\n"
    "Live consumed and remaining budget are UNKNOWN; no retry or refund is authorized.\n"
)
GUIDANCE = {
    "confirmation": "Confirmation is unavailable here. Do not bypass split controls.",
    "invalid": (
        "Evidence or pin/profile is invalid. Retain originals and independently check "
        "the complete package and pin."
    ),
    "missing-root": ("Locate the complete original directory. Do not create an empty replacement."),
    "missing-leaf": (
        "Request the complete sealed package matching the independently obtained pin. "
        "Do not patch individual objects."
    ),
    "bundle": (
        "Preserve the package and diagnostic. Integrity/IO is unresolved; "
        "no automatic repair is authorized."
    ),
    "io": (
        "Preserve the diagnostic and inspect access/storage outside this command. "
        "No automatic repair is authorized."
    ),
}


class FutureMissingObjectError(TaggedFindingMissingObjectError):
    reason = "future_missing_reason"


def route_case(route):
    message = "source details: missing object is not proof of a cause"
    if route == "confirmation":
        return ConfirmationAccessDenied(message), 5, "confirmation_access_denied"
    if route == "invalid":
        return EvidenceValidationError(message), 2, "invalid_research_evidence"
    if route == "missing-root":
        return BundleNotFoundError(message), 4, "research_evidence_not_found"
    if route in {"missing-leaf", "future-leaf"}:
        kind = (
            TaggedFindingMissingObjectError if route == "missing-leaf" else FutureMissingObjectError
        )
        return (
            kind(("back_evaluation", "front_evaluation"), "a" * 64),
            3,
            "research_store_integrity_or_io_failure",
        )
    if route == "bundle":
        return BundleError(message), 3, "research_store_integrity_or_io_failure"
    assert route == "io"
    return OSError(message), 3, "io_failure"


def context(error, code, *, missing=False):
    details = {"code": code, "message": str(error)}
    if missing:
        details.update(
            reason=error.reason,
            role=error.role,
            roles=list(error.roles),
            sha256=error.sha256,
        )
    return details


def expected_text(exit_code, code, details, guidance):
    return (
        f"Finding verification refused\nExit: {exit_code}\nCode: {code}\n\n"
        + BOUNDARY
        + "\nGuidance\n"
        + guidance
        + "\n\nDetails (escaped JSON data)\n```json\n"
        + json.dumps(details, sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2)
        + "\n```\n"
    )


def expected_fallback(exit_code, code):
    return (
        f"Finding verification refused\nExit: {exit_code}\nCode: {code}\n\n"
        "Details omitted: exceeded the 16384-byte limit or could not be serialized.\n"
        + BOUNDARY
        + "Retain original evidence and diagnostics. No automatic repair was attempted.\n"
    )


def arguments(root, *, error_format=None, output_format=None, expected=None):
    argv = ["verify-tagged-findings", str(root)]
    if error_format is not None:
        argv.extend(["--error-format", error_format])
    if output_format is not None:
        argv.extend(["--format", output_format])
    if expected is not None:
        argv.extend(["--expected-bundle-id", expected])
    return argv


@pytest.mark.parametrize(
    "route",
    ["confirmation", "invalid", "missing-root", "missing-leaf", "bundle", "io", "future-leaf"],
)
def test_only_explicit_text_changes_existing_typed_refusal_presentation(
    tmp_path, capsys, monkeypatch, route
):
    error, exit_code, code = route_case(route)
    calls = []

    def refuse(namespace):
        calls.append(namespace.error_format)
        raise error

    monkeypatch.setattr(cli, "execute_tagged_finding_command", refuse)
    original = context(error, code, missing=isinstance(error, TaggedFindingMissingObjectError))
    default_bytes = (
        json.dumps(
            {"error": original}, sort_keys=isinstance(error, TaggedFindingMissingObjectError)
        )
        + "\n"
    )
    for mode in (None, "json"):
        assert cli.main(arguments(tmp_path / "source", error_format=mode)) == exit_code
        captured = capsys.readouterr()
        assert captured.out == "" and captured.err == default_bytes
    assert cli.main(arguments(tmp_path / "source", error_format="text")) == exit_code
    captured = capsys.readouterr()
    guidance = GUIDANCE["bundle" if route == "future-leaf" else route]
    projected = context(error, code, missing=route == "missing-leaf")
    assert captured.out == ""
    assert captured.err == expected_text(exit_code, code, projected, guidance)
    assert calls == ["json", "json", "text"]
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "route", ["confirmation", "invalid", "missing-root", "missing-leaf", "bundle", "io"]
)
def test_text_refusal_builds_completely_before_one_stderr_write(tmp_path, monkeypatch, route):
    error, exit_code, code = route_case(route)
    events = []
    real_render = cli.render_finding_refusal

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
    monkeypatch.setattr(cli, "execute_tagged_finding_command", refuse)
    monkeypatch.setattr(cli, "render_finding_refusal", render)
    monkeypatch.setattr(cli.sys, "stderr", stderr)
    monkeypatch.setattr(cli.sys, "stdout", stdout)
    assert cli.main(arguments(tmp_path, error_format="text")) == exit_code
    assert events == ["execute", "render", "rendered", "write"]
    assert stdout.getvalue() == ""
    assert stderr.getvalue() == expected_text(
        exit_code, code, context(error, code, missing=route == "missing-leaf"), GUIDANCE[route]
    )


@pytest.mark.parametrize(
    "message",
    [
        "line\n```\n[link](javascript:bad) <script>bad</script>\r\t\x00\x07\x1b[31m\x7f",
        '\u202e\u2066\u2028\u2029\u00e9\U0001f600 "quoted" \\path',
    ],
)
def test_untrusted_messages_are_json_data_without_terminal_or_fence_injection(message):
    error = EvidenceValidationError(message)
    exit_code, rendered = renderer.render_finding_refusal(error)
    assert exit_code == 2 and rendered.isascii()
    assert all(ord(char) >= 32 or char == "\n" for char in rendered)
    assert "\x7f" not in rendered
    assert rendered.count("\n```json\n") == 1 and rendered.count("\n```\n") == 1
    before, details = rendered.split("\n```json\n", 1)
    assert message not in before
    assert json.loads(details.removesuffix("\n```\n")) == {
        "code": "invalid_research_evidence",
        "message": message,
    }
    code = "invalid_research_evidence"
    assert rendered == expected_text(2, code, context(error, code), GUIDANCE["invalid"])


@pytest.mark.parametrize(
    "route", ["confirmation", "invalid", "missing-root", "missing-leaf", "bundle", "io"]
)
def test_oversize_refusal_replaces_entire_view_without_changing_route(route):
    error, exit_code, code = route_case(route)
    error.args = ("untrusted-large-sentinel" + "\U0001f600" * 20_000,)
    actual_exit, rendered = renderer.render_finding_refusal(error)
    assert actual_exit == exit_code and renderer.MAX_REFUSAL_BYTES == 16_384
    assert rendered == expected_fallback(exit_code, code)
    assert len(rendered.encode("utf-8")) <= 16_384
    assert "untrusted-large-sentinel" not in rendered and "```" not in rendered


@pytest.mark.parametrize("fault", ["not-serializable", "nan", "cycle"])
def test_unserializable_missing_context_is_completely_omitted(fault):
    error, exit_code, code = route_case("missing-leaf")
    if fault == "not-serializable":
        error.sha256 = object()
    elif fault == "nan":
        error.sha256 = float("nan")
    else:
        loop = []
        loop.append(loop)
        error.sha256 = loop
    assert renderer.render_finding_refusal(error) == (exit_code, expected_fallback(exit_code, code))


@pytest.mark.parametrize("field", ["role", "roles", "sha256"])
def test_every_missing_leaf_context_value_stays_inside_escaped_json(field):
    error, exit_code, code = route_case("missing-leaf")
    hostile = '\n```\n\x1b[31m\u202e" [link](javascript:bad)'
    setattr(error, field, [hostile] if field == "roles" else hostile)
    actual_exit, rendered = renderer.render_finding_refusal(error)
    assert actual_exit == exit_code
    assert rendered == expected_text(
        exit_code, code, context(error, code, missing=True), GUIDANCE["missing-leaf"]
    )
    assert rendered.isascii() and "\x1b" not in rendered and "\u202e" not in rendered
    assert rendered.count("\n```json\n") == 1 and rendered.count("\n```\n") == 1


def test_oversize_cli_refusal_is_one_complete_fallback_write(tmp_path, monkeypatch):
    code = "invalid_research_evidence"
    error = EvidenceValidationError("large-private-sentinel" * 20_000)
    writes = []

    def refuse(namespace):
        raise error

    class RecordingStream(StringIO):
        def write(self, value):
            writes.append(value)
            return super().write(value)

    stdout = StringIO()
    monkeypatch.setattr(cli, "execute_tagged_finding_command", refuse)
    monkeypatch.setattr(cli.sys, "stderr", RecordingStream())
    monkeypatch.setattr(cli.sys, "stdout", stdout)
    assert cli.main(arguments(tmp_path, error_format="text")) == 2
    assert writes == [expected_fallback(2, code)] and stdout.getvalue() == ""


def test_environment_does_not_change_refusal_bytes(monkeypatch):
    error, _, _ = route_case("missing-leaf")
    expected = renderer.render_finding_refusal(error)
    for name, value in (
        ("COLUMNS", "5"),
        ("TERM", "xterm"),
        ("NO_COLOR", "1"),
        ("LC_ALL", "unavailable_locale"),
        ("TZ", "unavailable_timezone"),
    ):
        monkeypatch.setenv(name, value)
    assert renderer.render_finding_refusal(error) == expected


def test_exact_complete_limit_is_accepted_and_one_byte_more_uses_whole_fallback():
    code = "invalid_research_evidence"
    _, base = renderer.render_finding_refusal(EvidenceValidationError(""))
    length = 16_384 - len(base.encode("utf-8"))
    error = EvidenceValidationError("x" * length)
    exit_code, accepted = renderer.render_finding_refusal(error)
    assert exit_code == 2 and len(accepted.encode("utf-8")) == 16_384
    assert accepted == expected_text(2, code, context(error, code), GUIDANCE["invalid"])
    assert renderer.render_finding_refusal(EvidenceValidationError("x" * (length + 1))) == (
        2,
        expected_fallback(2, code),
    )


@pytest.mark.parametrize(
    "error", [RuntimeError("unmapped"), ValueError("unmapped"), TypeError("unmapped")]
)
def test_unmapped_exceptions_are_not_swallowed_or_rendered(tmp_path, capsys, monkeypatch, error):
    def refuse(namespace):
        raise error

    def forbidden(value):
        raise AssertionError("Unmapped exceptions cannot enter the refusal renderer")

    monkeypatch.setattr(cli, "execute_tagged_finding_command", refuse)
    monkeypatch.setattr(cli, "render_finding_refusal", forbidden)
    with pytest.raises(type(error), match="unmapped"):
        cli.main(arguments(tmp_path, error_format="text"))
    captured = capsys.readouterr()
    assert captured.out == captured.err == ""
    with pytest.raises(TypeError, match="Unsupported finding refusal type"):
        renderer.render_finding_refusal(error)


@pytest.mark.parametrize(
    "gate", ["confirmation", "malformed-pin", "success-format", "error-format"]
)
def test_direct_namespace_gate_order_precedes_reader(tmp_path, monkeypatch, gate):
    reads = []

    def forbidden(value):
        reads.append(value)
        raise AssertionError("Invalid arguments cannot read evidence")

    monkeypatch.setattr(finding_cli, "read_tagged_finding_bundle", forbidden)
    namespace = argparse.Namespace(
        command="verify-tagged-findings",
        directory=tmp_path,
        split="confirmation" if gate == "confirmation" else "development",
        expected_bundle_id="invalid" if gate in {"confirmation", "malformed-pin"} else "0" * 64,
        format="html" if gate != "error-format" else "json",
        error_format="html",
    )
    kind = ConfirmationAccessDenied if gate == "confirmation" else EvidenceValidationError
    with pytest.raises(kind) as caught:
        finding_cli.execute(namespace)
    if gate == "malformed-pin":
        assert "Identity" in str(caught.value)
    elif gate == "success-format":
        assert str(caught.value) == "Unsupported finding reading format"
    elif gate == "error-format":
        assert str(caught.value) == "Unsupported finding error reading format"
    assert reads == []


def test_unknown_error_format_is_argparse_refusal_before_execution(tmp_path, capsys, monkeypatch):
    def forbidden(namespace):
        raise AssertionError("The parser must reject the option before execution")

    monkeypatch.setattr(cli, "execute_tagged_finding_command", forbidden)
    with pytest.raises(SystemExit) as caught:
        cli.main(arguments(tmp_path, error_format="html"))
    captured = capsys.readouterr()
    assert caught.value.code == 2 and captured.out == ""
    assert "--error-format" in captured.err and "invalid choice" in captured.err


@pytest.mark.parametrize(
    "command",
    ["issue-tagged-findings", "inspect-tagged-finding-protocol", "verify-tagged-queue-pair"],
)
def test_error_format_is_not_added_to_other_commands(tmp_path, capsys, command):
    if command == "verify-tagged-queue-pair":
        argv = [command, str(tmp_path)]
    else:
        argv = [command, "0" * 64, "--registry", str(tmp_path)]
        if command == "issue-tagged-findings":
            argv.extend(
                [str(tmp_path), "--expected-bundle-id", "1" * 64, "--output", str(tmp_path / "out")]
            )
    with pytest.raises(SystemExit) as caught:
        cli.main([*argv, "--error-format", "text"])
    captured = capsys.readouterr()
    assert caught.value.code == 2 and captured.out == "" and "--error-format" in captured.err


@pytest.fixture
def finding_tools():
    # Test-directory imports are lazy: full-suite collection has not added all paths yet.
    from test_finding_readout import finding_package
    from test_tagged_finding_diagnostics_cli import guard
    from test_tagged_pair_diagnostics import inventory

    return finding_package, guard, inventory


@pytest.mark.parametrize("truth", ["false_false", "true_false", "true_true"])
@pytest.mark.parametrize("output_format", [None, "json", "markdown"])
def test_text_error_mode_keeps_all_success_bytes_and_exact_read_verify_once(
    tmp_path, capsys, monkeypatch, finding_tools, truth, output_format
):
    package_factory, guard, inventory = finding_tools
    root = tmp_path / "finding"
    package = export_tagged_finding_bundle(root, package_factory(truth).artifacts)
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    assert cli.main(arguments(root, output_format=output_format, expected=package.bundle_id)) == 0
    original = capsys.readouterr()
    events = []
    real_read = finding_cli.read_tagged_finding_bundle
    if output_format == "markdown":
        from tickwitness.application import finding_readout

        module, name = finding_readout, "verify_finding_package"
    else:
        module, name = finding_cli, "verify_finding_package"
    real_verify = getattr(module, name)

    def read(path):
        events.append("read")
        return real_read(path)

    def verify(value, **options):
        events.append("verify")
        return real_verify(value, **options)

    def forbidden(error):
        raise AssertionError("Successful verification cannot enter the error renderer")

    monkeypatch.setattr(finding_cli, "read_tagged_finding_bundle", read)
    monkeypatch.setattr(module, name, verify)
    monkeypatch.setattr(cli, "render_finding_refusal", forbidden)
    assert (
        cli.main(
            arguments(
                root, error_format="text", output_format=output_format, expected=package.bundle_id
            )
        )
        == 0
    )
    actual = capsys.readouterr()
    assert actual.out == original.out and actual.err == original.err == ""
    assert events == ["read", "verify"]
    assert inventory(tmp_path) == before and attempts == []


@pytest.mark.parametrize(
    "fault",
    [
        "missing-leaf",
        "missing-root",
        "missing-manifest",
        "rehashed-report",
        "wrong-profile",
        "wrong-pin",
        "wrong-pin-and-missing",
        "malformed-pin",
        "confirmation",
    ],
)
@pytest.mark.parametrize("output_format", ["json", "markdown"])
def test_real_package_refusals_keep_original_routes_context_and_source(
    tmp_path, capsys, monkeypatch, finding_tools, fault, output_format
):
    package_factory, guard, inventory = finding_tools
    root = tmp_path / "finding"
    original = package_factory()
    pin = original.bundle_id
    if fault == "wrong-profile":
        from test_evidence_bundles import artifacts

        export_bundle(root, artifacts())
    elif fault not in {"missing-root", "malformed-pin", "confirmation"}:
        payload = original.artifacts
        if fault == "rehashed-report":
            report = json.loads(payload["finding_report"])
            report["finalization"]["report_publication_state"] = "PUBLISHED"
            payload["finding_report"] = canonical(report)
        actual_package = export_tagged_finding_bundle(root, payload)
        pin = actual_package.bundle_id  # The genuine rehashed attack uses its own manifest pin.
        if fault in {"missing-leaf", "wrong-pin-and-missing"}:
            (root / actual_package.manifest["roles"]["finding_report"]["ref"]).unlink()
        elif fault == "missing-manifest":
            (root / "manifest.json").unlink()
    if fault in {"wrong-pin", "wrong-pin-and-missing"}:
        pin = "0" * 64
    elif fault in {"malformed-pin", "confirmation"}:
        pin = "invalid"
    argv = arguments(root, expected=pin, output_format=output_format)
    if fault == "confirmation":
        argv.extend(["--split", "confirmation"])
    before = inventory(tmp_path)
    attempts = guard(monkeypatch)
    exit_code = cli.main(argv)
    machine = capsys.readouterr()
    details = json.loads(machine.err)["error"]
    assert machine.out == ""
    assert cli.main([*argv, "--error-format", "text"]) == exit_code
    human = capsys.readouterr()
    assert human.out == ""
    guidance_key = {
        "confirmation": "confirmation",
        "missing-root": "missing-root",
        "missing-leaf": "missing-leaf",
        "wrong-pin-and-missing": "missing-leaf",
        "wrong-profile": "bundle",
        "missing-manifest": "bundle",
    }.get(fault, "invalid")
    expected_exit = {
        "confirmation": 5,
        "missing-root": 4,
        "missing-leaf": 3,
        "bundle": 3,
        "invalid": 2,
    }
    assert exit_code == expected_exit[guidance_key]
    assert human.err == expected_text(exit_code, details["code"], details, GUIDANCE[guidance_key])
    if guidance_key == "missing-leaf":
        reference = original.manifest["roles"]["finding_report"]
        aliases = sorted(
            role
            for role, ref in original.manifest["roles"].items()
            if ref["sha256"] == reference["sha256"]
        )
        assert details["reason"] == "tagged_finding_object_missing"
        assert details["sha256"] == reference["sha256"] and details["roles"] == aliases
        assert set(details) == {"code", "message", "reason", "role", "roles", "sha256"}
    else:
        assert set(details) == {"code", "message"}
    assert inventory(tmp_path) == before and attempts == []


def test_text_keeps_the_exit_and_facts_of_a_valid_but_ineligible_pair(
    tmp_path, capsys, monkeypatch
):
    def refuse(_namespace):
        raise TaggedFindingIneligibleError("runs_not_comparable", "b" * 64)

    monkeypatch.setattr(cli, "execute_tagged_finding_command", refuse)
    codes, printed = [], []
    for error_format in (None, "text"):
        codes.append(cli.main(arguments(tmp_path / "bundle", error_format=error_format)))
        printed.append(capsys.readouterr().err)
    machine = json.loads(printed[0])["error"]
    details = json.loads(printed[1].split("```json\n")[1].split("\n```")[0])
    assert codes == [9, 9] and details == machine
    assert f"Exit: 9\nCode: {machine['code']}\n" in printed[1]
