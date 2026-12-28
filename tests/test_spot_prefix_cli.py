"""Canonical CLI/service agreement and safe bounded refusal before source access."""

import json
import os

import pytest
from spot_mapping_fixtures import disposition, encode_request, event, make_request

import tickwitness.cli_spot_prefix_query as adapter
from tickwitness.application.spot_prefix_query import query_synthetic_spot
from tickwitness.cli import main
from tickwitness.domain.data_evidence.spot_prefix_query import (
    MAX_REQUEST_BYTES,
    SpotPrefixQueryValidationError,
)


def fixture():
    return encode_request(
        make_request(
            events=[event()], parents=[disposition(), disposition("row", "applied", row=0)]
        )
    )


def args(root, filename="fixture.json", prefix="1", ceiling="0"):
    return [
        "query-synthetic-spot",
        filename,
        "--input-root",
        str(root),
        "--carrier-prefix",
        prefix,
        "--utc-ceiling-ns",
        ceiling,
    ]


def test_cli_same_cached_canonical_receipt_without_newline(tmp_path, capsys, monkeypatch):
    raw = fixture()
    (tmp_path / "fixture.json").write_bytes(raw)
    expected = query_synthetic_spot(raw, carrier_prefix=1, utc_ceiling_ns=0).canonical_bytes
    actual = adapter.query_synthetic_spot
    calls = []

    def observed(value, **kwargs):
        calls.append((value, kwargs))
        return actual(value, **kwargs)

    monkeypatch.setattr(adapter, "query_synthetic_spot", observed)
    assert main(args(tmp_path)) == 0
    captured = capsys.readouterr()
    assert captured.out.encode() == expected
    assert captured.err == ""
    assert calls == [(raw, {"carrier_prefix": 1, "utc_ceiling_ns": 0})]


@pytest.mark.parametrize("prefix", ["0", "1"])
def test_empty_or_complete_negative_is_a_receipt_not_an_input_error(tmp_path, capsys, prefix):
    event_row = event(action="insert")
    raw = encode_request(
        make_request(
            events=[event_row], parents=[disposition(), disposition("row", "applied", row=0)]
        )
    )
    (tmp_path / "fixture.json").write_bytes(raw)
    assert main(args(tmp_path, prefix=prefix)) == 0
    captured = capsys.readouterr()
    projection = json.loads(captured.out)["core"]["projection"]
    assert projection["decision"] == ("EMPTY" if prefix == "0" else "NOT_EVALUABLE")
    assert projection["book"] is None
    assert captured.err == ""


@pytest.mark.parametrize(
    "filename",
    [
        "../private.json",
        "/tmp/private.json",
        "fixture.txt",
        "a/../fixture.json",
        "a\\fixture.json",
        "missing.json",
    ],
)
def test_unsafe_paths_refuse_without_query_or_value_echo(tmp_path, capsys, monkeypatch, filename):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Unsafe path reached query")

    monkeypatch.setattr(adapter, "query_synthetic_spot", forbidden)
    assert main(args(tmp_path, filename)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err)["error"]["code"] == "unsafe_input"
    assert filename not in captured.err
    assert len(captured.err.encode()) <= 2048


@pytest.mark.parametrize("kind", ["symlink", "fifo", "directory", "oversized", "symlink_parent"])
def test_nonregular_or_oversized_path_never_reaches_query(tmp_path, capsys, monkeypatch, kind):
    if kind == "symlink":
        (tmp_path / "other.json").write_bytes(b"{}")
        (tmp_path / "fixture.json").symlink_to(tmp_path / "other.json")
    elif kind == "fifo":
        os.mkfifo(tmp_path / "fixture.json")
    elif kind == "directory":
        (tmp_path / "fixture.json").mkdir()
    elif kind == "oversized":
        (tmp_path / "fixture.json").write_bytes(b" " * (MAX_REQUEST_BYTES + 1))
    else:
        (tmp_path / "real").mkdir()
        (tmp_path / "real/fixture.json").write_bytes(b"{}")
        (tmp_path / "alias").symlink_to(tmp_path / "real", target_is_directory=True)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Nonregular input reached query")

    monkeypatch.setattr(adapter, "query_synthetic_spot", forbidden)
    filename = "alias/fixture.json" if kind == "symlink_parent" else "fixture.json"
    assert main(args(tmp_path, filename)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err)["error"]["code"] == "unsafe_input"


@pytest.mark.parametrize(
    ("prefix", "ceiling", "code"),
    [
        ("true", "0", "INVALID_CUTOFF_TYPE"),
        ("1.0", "0", "INVALID_CUTOFF_TYPE"),
        ("1", "secret-never-echo", "INVALID_CUTOFF_TYPE"),
        ("1", "9" * 6000, "INVALID_CUTOFF_TYPE"),
        ("1", str(2**63), "UTC_RANGE"),
    ],
)
def test_cutoff_error_before_file_read_and_no_value_echo(
    tmp_path, capsys, monkeypatch, prefix, ceiling, code
):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Bad cutoff opened source")

    monkeypatch.setattr(adapter, "read_regular_file", forbidden)
    assert main(args(tmp_path, prefix=prefix, ceiling=ceiling)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    error = json.loads(captured.err)["error"]
    assert error["code"] == "invalid_spot_prefix_query"
    assert error["message"].startswith(code + " at /")
    assert "secret-never-echo" not in captured.err
    assert "9" * 80 not in captured.err
    assert len(captured.err.encode()) <= 2048


def test_unknown_fields_and_bad_bundle_are_sanitized(tmp_path, capsys):
    document = json.loads(fixture())
    document["private-sentinel-never-echo"] = "private-sentinel-never-echo"
    (tmp_path / "fixture.json").write_text(json.dumps(document))
    assert main(args(tmp_path)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "private-sentinel-never-echo" not in captured.err
    assert json.loads(captured.err)["error"]["message"] == "INVALID_MAPPING_BUNDLE at /"


def test_cutoff_conflict_produces_no_partial_stdout(tmp_path, capsys):
    (tmp_path / "fixture.json").write_bytes(fixture())
    assert main(args(tmp_path, ceiling="-1")) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err)["error"]["message"].startswith("CUTOFF_CONFLICT at /")


def test_untrusted_exception_text_is_not_a_diagnostic():
    class UntrustedError(SpotPrefixQueryValidationError):
        def __str__(self):
            return "secret-payload\n" * 300

    assert (
        str(adapter.sanitized_validation_error(UntrustedError("INVALID_CUTOFF_TYPE", "/")))
        == "Synthetic prefix query was refused"
    )
