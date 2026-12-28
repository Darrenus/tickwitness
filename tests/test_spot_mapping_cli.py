"""Synthetic mapper CLI shares exact service bytes and safe-input refusal."""

import json
import os
from pathlib import Path

import pytest

import tickwitness.cli_spot_source_mapping as adapter
from tickwitness.application.spot_source_mapping import derive_synthetic_spot
from tickwitness.cli import main
from tickwitness.domain.data_evidence.spot_source_mapping_types import (
    MAX_REQUEST_BYTES,
    SpotSourceMappingValidationError,
)

ROOT = Path(__file__).resolve().parents[1]


def args(root, filename="fixture.json"):
    return ["map-synthetic-spot", filename, "--input-root", str(root)]


def test_cli_same_original_bytes_without_newline(tmp_path, capsys, monkeypatch):
    raw = (ROOT / "examples/spot-source-mapping.synthetic.json").read_bytes()
    (tmp_path / "fixture.json").write_bytes(raw)
    expected = derive_synthetic_spot(raw).canonical_bytes
    actual = adapter.derive_synthetic_spot
    calls = []

    def observed(request):
        calls.append(request)
        return actual(request)

    monkeypatch.setattr(adapter, "derive_synthetic_spot", observed)
    assert main(args(tmp_path)) == 0
    captured = capsys.readouterr()
    assert captured.out.encode() == expected
    assert captured.err == ""
    assert calls == [raw]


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
def test_unsafe_paths_never_map_or_echo_path(tmp_path, capsys, monkeypatch, filename):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Unsafe input reached mapping")

    monkeypatch.setattr(adapter, "derive_synthetic_spot", forbidden)
    assert main(args(tmp_path, filename)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err)["error"]["code"] == "unsafe_input"
    assert filename not in captured.err
    assert len(captured.err.encode()) <= 2048


@pytest.mark.parametrize("kind", ["symlink", "fifo", "directory", "oversized", "symlink_parent"])
def test_nonregular_or_oversized_inputs_fail_before_mapping(tmp_path, capsys, monkeypatch, kind):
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
        raise AssertionError("Invalid input reached mapping")

    monkeypatch.setattr(adapter, "derive_synthetic_spot", forbidden)
    filename = "alias/fixture.json" if kind == "symlink_parent" else "fixture.json"
    assert main(args(tmp_path, filename)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err)["error"]["code"] == "unsafe_input"


def test_unknown_fields_and_secret_values_are_not_diagnostics(tmp_path, capsys):
    request = json.loads((ROOT / "examples/spot-source-mapping.synthetic.json").read_bytes())
    secret = "private-sentinel-never-echo"
    request[secret] = secret
    (tmp_path / "fixture.json").write_text(json.dumps(request))
    assert main(args(tmp_path)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert secret not in captured.err
    assert len(captured.err.encode()) <= 2048
    assert json.loads(captured.err)["error"]["code"] == "invalid_spot_mapping"


def test_complete_semantic_rejection_is_explicit_negative_not_cli_failure(tmp_path, capsys):
    request = json.loads((ROOT / "examples/spot-source-mapping.synthetic.json").read_bytes())
    events = [json.loads(line) for line in request["source_events_jsonl"].splitlines()]
    events[0]["receive_timestamp"] = "1970-02-30T00:00:00Z"
    request["source_events_jsonl"] = "".join(json.dumps(row) + "\n" for row in events)
    (tmp_path / "fixture.json").write_text(json.dumps(request))
    assert main(args(tmp_path)) == 0
    captured = capsys.readouterr()
    manifest = json.loads(json.loads(captured.out)["manifest_json"])
    assert manifest["outcome"] == "COMPLETE_ACCOUNTED_WITH_REJECTIONS"
    assert manifest["accounting"]["rejected_events"] == 2
    assert manifest["accounting"]["mapped_events"] == 4
    assert manifest["gates"]["actual_product_observation"] == "NOT_QUALIFIED"
    assert captured.err == ""


def test_adapter_sanitizes_untrusted_exception_text():
    error = SpotSourceMappingValidationError("INVALID_REQUEST", "/")
    assert "INVALID_REQUEST" in str(adapter.sanitized_validation_error(error))

    class UntrustedError(SpotSourceMappingValidationError):
        def __str__(self):
            return "secret-payload\n" * 300

    assert (
        str(adapter.sanitized_validation_error(UntrustedError("INVALID_REQUEST", "/")))
        == "Synthetic mapping request was refused"
    )
