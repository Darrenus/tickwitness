"""Actual JUnit observations cannot become live-host qualification evidence."""

from __future__ import annotations

import errno
import importlib.util
import json
import os
import socket
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts/report_reference_contracts.py"
SPEC = importlib.util.spec_from_file_location("tickwitness_reference_ci_report", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
reporter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reporter)

SOURCE = "a" * 40
FIELDS = {
    "kind",
    "schema_version",
    "scope",
    "regression_status",
    "source_revision",
    "run_id",
    "run_attempt",
    "tests",
    "reason",
    "host_qualification",
    "legacy_GHA_reference",
    "product_m1",
    "independent_human_security",
}


def suite(cases=None, *, failures=0, errors=0, skipped=0, count=None, metadata=""):
    if cases is None:
        cases = ['<testcase classname="sample.Tests" name="test_one" time="0.01"/>']
    count = len(cases) if count is None else count
    return (
        f'<testsuite name="pytest" tests="{count}" failures="{failures}" errors="{errors}" '
        f'skipped="{skipped}" time="0.01" timestamp="2026-12-02T00:00:00" hostname="fixture">'
        + metadata
        + "".join(cases)
        + "</testsuite>"
    ).encode("utf-8")


def args(junit, output, *, source=SOURCE, run_id="42", attempt="1"):
    return [
        "--junit",
        str(junit),
        "--output",
        str(output),
        "--source-revision",
        source,
        "--run-id",
        run_id,
        "--run-attempt",
        attempt,
    ]


def observed(path):
    raw = path.read_bytes()
    result = json.loads(raw)
    assert set(result) == FIELDS
    assert result["kind"] == "reference_contract_regression_observation_v1"
    assert result["schema_version"] == 1
    assert result["scope"] == "SYNTHETIC_CONTRACT_REGRESSION_ONLY"
    assert result["host_qualification"] == "NOT_RUN"
    assert result["legacy_GHA_reference"] == "NOT_QUALIFIED"
    assert result["product_m1"] == "DISABLED"
    assert result["independent_human_security"] == "NOT_PERFORMED"
    assert result["source_revision"] == SOURCE
    assert result["run_id"] == "42" and result["run_attempt"] == "1"
    assert raw == (
        json.dumps(
            result, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":")
        )
        + "\n"
    ).encode("utf-8")
    assert raw.isascii() and len(raw) <= reporter.MAX_REPORT_BYTES == 16_384
    assert not any("charge" in key or "admission" in key or "probe" in key for key in result)
    return result


@pytest.mark.parametrize("wrapped", [False, True])
def test_complete_actual_cases_produce_stable_regression_only_pass(tmp_path, capsys, wrapped):
    cases = [
        '<testcase classname="sample.Tests" name="test_one"><properties>'
        '<property name="label" value="a&amp;b"/></properties>'
        "<system-out>captured &lt;data&gt;</system-out>"
        "<system-err>diagnostic</system-err></testcase>",
        '<testcase classname="another.Tests" name="test_one"/>',
    ]
    metadata = '<properties><property name="suite" value="synthetic"/></properties>'
    raw = suite(cases, metadata=metadata)
    if wrapped:
        raw = b'<?xml version="1.0" encoding="utf-8"?><testsuites name="pytest tests">' + raw
        raw += b"</testsuites>"
    junit = tmp_path / "actual.xml"
    junit.write_bytes(raw)
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    assert reporter.main(args(junit, first)) == reporter.main(args(junit, second)) == 0
    result = observed(first)
    assert result["regression_status"] == "PASS" and result["reason"] is None
    assert result["tests"] == {"tests": 2, "failures": 0, "errors": 0, "skipped": 0}
    assert first.read_bytes() == second.read_bytes() and junit.read_bytes() == raw
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "actual.xml",
        "first.json",
        "second.json",
    ]
    streams = capsys.readouterr()
    assert streams.out == streams.err == ""


@pytest.mark.parametrize("outcome", ["failure", "error"])
def test_actual_failure_and_error_remain_failure_and_nonzero(tmp_path, capsys, outcome):
    child = f'<{outcome} message="real test outcome" type="AssertionError">trace</{outcome}>'
    raw = suite(
        [f'<testcase classname="sample.Tests" name="test_one">{child}</testcase>'],
        failures=int(outcome == "failure"),
        errors=int(outcome == "error"),
    )
    junit, output = tmp_path / "actual.xml", tmp_path / "report.json"
    junit.write_bytes(raw)
    assert reporter.main(args(junit, output)) == 1
    result = observed(output)
    assert result["regression_status"] == "FAILURE" and result["reason"] is None
    assert result["tests"]["failures" if outcome == "failure" else "errors"] == 1
    assert junit.read_bytes() == raw and capsys.readouterr().out == ""


@pytest.mark.parametrize("kind", ["ordinary", "xfail", "failure-and-skip"])
def test_any_observed_skip_or_xfail_is_unknown_not_success(tmp_path, kind):
    cases = [
        '<testcase classname="sample.Tests" name="skipped">'
        '<skipped type="pytest.xfail" message="not run"/></testcase>'
        if kind == "xfail"
        else '<testcase classname="sample.Tests" name="skipped"><skipped/></testcase>'
    ]
    if kind == "failure-and-skip":
        cases.append('<testcase classname="sample.Tests" name="failed"><failure/></testcase>')
    junit, output = tmp_path / "actual.xml", tmp_path / "report.json"
    junit.write_bytes(suite(cases, skipped=1, failures=int(kind == "failure-and-skip")))
    assert reporter.main(args(junit, output)) == 2
    result = observed(output)
    assert result["regression_status"] == "UNKNOWN"
    assert result["tests"]["skipped"] == 1 and result["reason"]


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"<testsuite",
        suite([], count=0),
        suite([], count=1),
        suite(count=9),
        suite(failures=1),
        suite(errors=1),
        suite(skipped=1),
        suite().replace(b'tests="1"', b'tests="-1"'),
        suite().replace(b'tests="1"', b'tests="1.0"'),
        suite().replace(b'tests="1"', b'tests="NaN"'),
        suite().replace(b'tests="1"', b'tests="01"'),
        suite().replace(b'failures="0" ', b""),
        suite().replace(b'classname="sample.Tests"', b'classname=""'),
        suite().replace(b'name="test_one"', b'name=" "'),
        suite(
            [
                '<testcase classname="same" name="duplicate"/>',
                '<testcase classname="same" name="duplicate"/>',
            ]
        ),
        suite(['<testcase classname="sample" name="x"><failure/><error/></testcase>']),
        suite(['<testcase classname="sample" name="x"><failure/><failure/></testcase>']),
        suite(['<testcase classname="sample" name="x"><unknown/></testcase>']),
        suite(['<testcase classname="sample" name="x" status="passed"/>']),
        suite(
            ['<testcase classname="sample" name="x"><system-out><nested/></system-out></testcase>']
        ),
        suite(['<testcase classname="sample" name="x"><system-out/><system-out/></testcase>']),
        suite(metadata='<properties><not-a-property name="x" value="y"/></properties>'),
        suite(metadata='<properties><property name="x"/></properties>'),
        suite(
            metadata='<properties><property name="x" value="y"><nested/></property></properties>'
        ),
        suite(metadata="<unknown/>"),
        suite(metadata="unstructured text"),
        suite(metadata="<!-- unrecognized XML node -->"),
        suite(metadata="<?unrecognized instruction?>"),
        b"<other/>",
        b"<testsuites/>",
        b"<testsuites>" + suite() + suite() + b"</testsuites>",
        b'<testsuites tests="9" failures="0" errors="0" skipped="0">' + suite() + b"</testsuites>",
        b'<testsuites tests="1">' + suite() + b"</testsuites>",
        b'<testsuites unexpected="yes">' + suite() + b"</testsuites>",
        b"<testsuites><system-out/>" + suite() + b"</testsuites>",
        suite().replace(b"<testsuite ", b'<testsuite xmlns="unexpected" '),
        suite(
            [
                '<testcase classname="" name="tests.test_module">'
                + '<error message="collection failure"/></testcase>'
            ],
            errors=1,
        ),
    ],
)
def test_malformed_incomplete_or_ambiguous_junit_never_passes(tmp_path, raw):
    junit, output = tmp_path / "actual.xml", tmp_path / "report.json"
    junit.write_bytes(raw)
    assert reporter.main(args(junit, output)) == 2
    result = observed(output)
    assert result["regression_status"] == "UNKNOWN" and result["tests"] is None
    assert result["reason"] and len(result["reason"]) < 160
    assert junit.read_bytes() == raw


@pytest.mark.parametrize(
    "raw",
    [
        b'<!DOCTYPE testsuite [<!ENTITY injected "expanded">]>' + suite(),
        b'<!DOCTYPE testsuite SYSTEM "file:///must-not-open">' + suite(),
        b'<!ENTITY injected "expanded">' + suite(),
        b'<!doctype testsuite [<!entity injected "expanded">]>' + suite(),
        ("<!DOCTYPE testsuite [<!ENTITY injected 'expanded'>]>" + suite().decode()).encode(
            "utf-16"
        ),
        suite().decode().encode("utf-32"),
        b'<?xml version="1.0" encoding="UTF-16"?>' + suite(),
        b"<?xml version='1.0' encoding = 'utf-16'?>" + suite(),
        b'<?xml version="1.0" encoding="ISO-8859-1"?>' + suite(),
        b"\x00" + suite(),
        b"\xff" + suite(),
    ],
)
def test_unsafe_xml_is_unknown_before_the_xml_parser(tmp_path, monkeypatch, raw):
    calls = []

    def forbidden(*values, **options):
        calls.append(values)
        raise AssertionError("Unsafe declarations/encoding cannot reach the XML parser")

    monkeypatch.setattr(reporter.ET, "fromstring", forbidden)
    junit, output = tmp_path / "actual.xml", tmp_path / "report.json"
    junit.write_bytes(raw)
    assert reporter.main(args(junit, output)) == 2 and calls == []
    assert observed(output)["regression_status"] == "UNKNOWN"
    assert junit.read_bytes() == raw


@pytest.mark.parametrize("kind", ["missing", "symlink", "directory", "fifo", "oversize"])
def test_unsafe_missing_or_oversize_input_is_unknown(tmp_path, kind):
    junit, output = tmp_path / "actual.xml", tmp_path / "report.json"
    if kind == "symlink":
        target = tmp_path / "target.xml"
        target.write_bytes(suite())
        junit.symlink_to(target)
    elif kind == "directory":
        junit.mkdir()
    elif kind == "fifo":
        os.mkfifo(junit)
    elif kind == "oversize":
        junit.write_bytes(b"x" * (reporter.MAX_JUNIT_BYTES + 1))
    assert reporter.main(args(junit, output)) == 2
    assert observed(output)["regression_status"] == "UNKNOWN"
    if kind == "symlink":
        assert junit.is_symlink() and target.read_bytes() == suite()


@pytest.mark.parametrize("field", ["source", "run_id", "attempt"])
@pytest.mark.parametrize("value", ["", "0", "-1", "1.0", "01", "\u0661", "1\n"])
def test_invalid_metadata_refuses_before_read_or_publication(
    tmp_path, capsys, monkeypatch, field, value
):
    def forbidden(path):
        raise AssertionError("Invalid invocation metadata cannot read JUnit")

    monkeypatch.setattr(reporter, "_read_junit", forbidden)
    junit, output = tmp_path / "actual.xml", tmp_path / "report.json"
    options = {"source": SOURCE, "run_id": "42", "attempt": "1", field: value}
    assert reporter.main(args(junit, output, **options)) == 3
    streams = capsys.readouterr()
    assert streams.out == "" and streams.err == "Reference regression metadata is invalid.\n"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("source", ["A" * 40, "a" * 39, "a" * 41, "g" * 40])
def test_source_revision_requires_exact_lowercase_sha(tmp_path, source):
    assert reporter.main(args(tmp_path / "missing", tmp_path / "report", source=source)) == 3
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("collision", ["file", "symlink", "same-as-input"])
def test_existing_output_is_never_overwritten_or_followed(tmp_path, capsys, collision):
    junit, output = tmp_path / "actual.xml", tmp_path / "report.json"
    raw = suite()
    junit.write_bytes(raw)
    if collision == "same-as-input":
        output = junit
    elif collision == "symlink":
        target = tmp_path / "do-not-overwrite"
        target.write_bytes(b"original")
        output.symlink_to(target)
    else:
        output.write_bytes(b"original")
    before = sorted(path.name for path in tmp_path.iterdir())
    assert reporter.main(args(junit, output)) == 3
    assert junit.read_bytes() == raw
    assert sorted(path.name for path in tmp_path.iterdir()) == before
    if collision == "symlink":
        assert output.is_symlink() and target.read_bytes() == b"original"
    elif collision == "file":
        assert output.read_bytes() == b"original"
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("fault", ["partial-write", "zero-write", "fsync", "link"])
def test_output_io_failure_cannot_publish_a_partial_report(tmp_path, capsys, monkeypatch, fault):
    junit, output = tmp_path / "actual.xml", tmp_path / "report.json"
    raw = suite()
    junit.write_bytes(raw)
    original_write = reporter.os.write
    written = []

    def broken_write(descriptor, data):
        if fault == "zero-write":
            return 0
        if not written:
            written.append(original_write(descriptor, data[:7]))
            return written[-1]
        raise OSError(errno.EIO, "fixture write failure")

    def broken(*values, **options):
        raise OSError(errno.EIO, "fixture publication failure")

    if fault in {"partial-write", "zero-write"}:
        monkeypatch.setattr(reporter.os, "write", broken_write)
    else:
        monkeypatch.setattr(reporter.os, fault, broken)
    assert reporter.main(args(junit, output)) == 3
    assert not output.exists() and junit.read_bytes() == raw
    assert sorted(path.name for path in tmp_path.iterdir()) == ["actual.xml"]
    streams = capsys.readouterr()
    assert streams.out == "" and streams.err == "Reference regression report publication refused.\n"


def test_bound_is_checked_before_creating_any_output(tmp_path, capsys):
    junit, output = tmp_path / "actual.xml", tmp_path / "report.json"
    raw = suite()
    junit.write_bytes(raw)
    assert reporter.main(args(junit, output, run_id="9" * 20_000)) == 3
    assert not output.exists() and junit.read_bytes() == raw
    assert sorted(path.name for path in tmp_path.iterdir()) == ["actual.xml"]
    assert "complete byte bound" in capsys.readouterr().err


def test_one_bounded_input_read_and_no_subprocess_or_network(tmp_path, monkeypatch, capsys):
    junit, output = tmp_path / "actual.xml", tmp_path / "report.json"
    raw = suite()
    junit.write_bytes(raw)
    original_read = reporter.os.read
    reads, forbidden_calls = [], []

    def read(descriptor, limit):
        reads.append(limit)
        return original_read(descriptor, limit)

    def forbidden(*values, **options):
        forbidden_calls.append(values)
        raise AssertionError("A regression reporter cannot execute a command or use network")

    monkeypatch.setattr(reporter.os, "read", read)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    assert reporter.main(args(junit, output)) == 0
    assert reads == [reporter.MAX_JUNIT_BYTES + 1] and forbidden_calls == []
    assert observed(output)["regression_status"] == "PASS" and junit.read_bytes() == raw
    assert capsys.readouterr().out == ""


def test_replaced_regular_input_is_unknown_instead_of_accepting_the_old_snapshot(
    tmp_path, monkeypatch
):
    junit, output = tmp_path / "actual.xml", tmp_path / "report.json"
    replacement = tmp_path / "replacement.xml"
    junit.write_bytes(suite())
    replacement.write_bytes(suite(errors=1))
    original_read = reporter.os.read
    swapped = []

    def read(descriptor, limit):
        raw = original_read(descriptor, limit)
        if not swapped:
            replacement.replace(junit)
            swapped.append(True)
        return raw

    monkeypatch.setattr(reporter.os, "read", read)
    assert reporter.main(args(junit, output)) == 2
    assert swapped == [True] and observed(output)["regression_status"] == "UNKNOWN"


def test_missing_required_cli_arguments_do_not_create_a_report(tmp_path, capsys):
    with pytest.raises(SystemExit) as caught:
        reporter.main(["--junit", str(tmp_path / "missing")])
    assert caught.value.code == 2 and list(tmp_path.iterdir()) == []
    assert capsys.readouterr().out == ""
