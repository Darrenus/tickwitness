"""Actual decimal-grid CLI, safe inputs, no execution authority and shipped walkthrough."""

import builtins
import hashlib
import importlib
import json
import runpy
import socket
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

import tickwitness.cli as cli_module
from tickwitness.cli import main

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "examples/decimal-grid"
FIXTURE_NAMES = ("units.json", "positive.json", "negative.json")
SCOPE_FLAGS = (
    "source_metadata_verified",
    "clock_accuracy_verified",
    "order_rules_verified",
    "funding_verified",
    "fees_verified",
    "native_conversion_verified",
    "replay_qualified",
    "normalized_dataset_admitted",
)


def arguments(*, root=FIXTURES, declaration="units.json", samples="positive.json"):
    return [
        "inspect-decimal-grid",
        declaration,
        samples,
        "--input-root",
        str(root),
    ]


def fixture_hashes():
    return {
        name: hashlib.sha256((FIXTURES / name).read_bytes()).hexdigest() for name in FIXTURE_NAMES
    }


def copy_fixtures(directory):
    for name in FIXTURE_NAMES:
        (directory / name).write_bytes((FIXTURES / name).read_bytes())


def forbid_authority(monkeypatch):
    original_import = builtins.__import__
    original_module = importlib.import_module

    def import_guard(name, *args, **kwargs):
        if name.startswith("nautilus_trader"):
            raise AssertionError("Decimal-grid inspection attempted a native import")
        return original_import(name, *args, **kwargs)

    def module_guard(name, *args, **kwargs):
        if name.startswith("nautilus_trader"):
            raise AssertionError("Decimal-grid inspection attempted a native module")
        return original_module(name, *args, **kwargs)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Decimal-grid inspection acquired execution or storage authority")

    monkeypatch.setattr(builtins, "__import__", import_guard)
    monkeypatch.setattr(importlib, "import_module", module_guard)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(sqlite3, "connect", forbidden)
    for name in (
        "LocalDatasetStore",
        "LocalProtocolRegistry",
        "SubprocessReplayAdapter",
        "ContractReplayAdapter",
        "negotiate_replay_adapter",
        "import_events",
        "freeze_protocol",
        "replay_dataset",
        "read_protocol_data",
        "execute_job_command",
        "execute_experiment_command",
        "execute_unit_inspection_command",
    ):
        monkeypatch.setattr(cli_module, name, forbidden)


def read_receipt(capsys):
    captured = capsys.readouterr()
    assert captured.err == ""
    document = json.loads(captured.out)
    assert (
        captured.out
        == json.dumps(
            document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
        + "\n"
    )
    assert document["input_basis"] == "caller_decimal_samples"
    assert document["unit_basis"] == "caller_declared"
    for flag in SCOPE_FLAGS:
        assert document[flag] is False
    return document


def test_actual_cli_positive_and_zero_without_any_execution_or_store(tmp_path, capsys, monkeypatch):
    before = fixture_hashes()
    forbid_authority(monkeypatch)
    assert main(arguments()) == 0
    receipt = read_receipt(capsys)
    assert receipt["status"] == "representable"
    assert receipt["sample_count"] == 2
    assert receipt["scalar_check_count"] == 4
    assert receipt["finding_count"] == 0
    assert receipt["samples_input_sha256"] == before["positive.json"]
    assert [row["sample_index"] for row in receipt["results"]] == [0, 1]
    assert receipt["results"][0]["price"]["integer_count"] == "19999"
    assert receipt["results"][0]["quantity"]["integer_count"] == "3"
    assert receipt["results"][1]["price"]["integer_count"] == "20000"
    assert receipt["results"][1]["quantity"] == {
        "value": "0",
        "status": "representable",
        "integer_count": "0",
        "ratio_numerator": "0",
        "ratio_denominator": "1",
    }
    assert fixture_hashes() == before
    assert not list(tmp_path.iterdir())


def test_actual_cli_off_grid_and_overflow_are_complete_negative_exit_zero(capsys, monkeypatch):
    forbid_authority(monkeypatch)
    assert main(arguments(samples="negative.json")) == 0
    receipt = read_receipt(capsys)
    assert receipt["status"] == "not_representable"
    assert receipt["sample_count"] == 2
    assert receipt["scalar_check_count"] == 4
    assert receipt["finding_count"] == 3
    assert len(receipt["results"]) == 2
    expected = (
        (receipt["results"][0]["price"], "non_integral_grid", "99999", "5"),
        (receipt["results"][0]["quantity"], "non_integral_grid", "7", "2"),
        (
            receipt["results"][1]["price"],
            "grid_count_out_of_range",
            "1844674407370955161600",
            "1",
        ),
    )
    for result, status, numerator, denominator in expected:
        assert result["status"] == status
        assert result["integer_count"] is None
        assert result["ratio_numerator"] == numerator
        assert result["ratio_denominator"] == denominator
    assert receipt["results"][1]["quantity"]["integer_count"] == "0"


@pytest.mark.parametrize(
    "mutation",
    ["unknown", "float", "bool", "duplicate", "empty", "zero_price", "unicode", "too_many"],
)
def test_malformed_sample_refuses_whole_invocation(tmp_path, capsys, monkeypatch, mutation):
    copy_fixtures(tmp_path)
    raw = (tmp_path / "positive.json").read_text(encoding="utf-8")
    document = json.loads(raw)
    if mutation == "unknown":
        document["samples"][1]["source_verified"] = True
    elif mutation == "float":
        document["samples"][1]["price"] = 100.0
    elif mutation == "bool":
        document["samples"][1]["quantity"] = True
    elif mutation == "empty":
        document["samples"] = []
    elif mutation == "zero_price":
        document["samples"][1]["price"] = "0"
    elif mutation == "unicode":
        document["samples"][1]["quantity"] = chr(0x0661)
    elif mutation == "too_many":
        document["samples"] = [{"price": "1", "quantity": "0"}] * 129
    raw = (
        raw.replace('"price": "100"', '"price": "100", "price": "101"')
        if mutation == "duplicate"
        else json.dumps(document)
    )
    (tmp_path / "positive.json").write_text(raw, encoding="utf-8")
    forbid_authority(monkeypatch)
    assert main(arguments(root=tmp_path)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err)["error"]["code"] == "invalid_decimal_grid_inspection"


@pytest.mark.parametrize("mutation", ["unknown", "float", "bool", "duplicate"])
def test_bad_declaration_keeps_grid_error_category(tmp_path, capsys, mutation):
    copy_fixtures(tmp_path)
    raw = (tmp_path / "units.json").read_text(encoding="utf-8")
    document = json.loads(raw)
    if mutation == "unknown":
        document["source_verified"] = True
    elif mutation == "float":
        document["price_increment"] = 0.005
    elif mutation == "bool":
        document["schema_version"] = True
    raw = (
        raw.replace('"schema_version": 1', '"schema_version": 1, "schema_version": 1')
        if mutation == "duplicate"
        else json.dumps(document)
    )
    (tmp_path / "units.json").write_text(raw, encoding="utf-8")
    assert main(arguments(root=tmp_path)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err)["error"]["code"] == "invalid_decimal_grid_inspection"


@pytest.mark.parametrize("unsafe", ["traversal", "symlink", "oversize", "missing"])
def test_safe_file_boundary_retains_unsafe_input_exit_two(tmp_path, capsys, unsafe):
    copy_fixtures(tmp_path)
    name = "positive.json"
    if unsafe == "traversal":
        name = "../positive.json"
    elif unsafe == "symlink":
        (tmp_path / "link.json").symlink_to(tmp_path / "positive.json")
        name = "link.json"
    elif unsafe == "oversize":
        (tmp_path / name).write_bytes(b" " * 32_769)
    else:
        name = "absent.json"
    assert main(arguments(root=tmp_path, samples=name)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err)["error"]["code"] == "unsafe_input"


def test_exact_safe_file_limit_keeps_raw_identity_and_no_storage_option(tmp_path, capsys):
    copy_fixtures(tmp_path)
    original = (tmp_path / "positive.json").read_bytes()
    padded = original + b" " * (32_768 - len(original))
    (tmp_path / "positive.json").write_bytes(padded)
    assert main(arguments(root=tmp_path)) == 0
    receipt = read_receipt(capsys)
    assert receipt["samples_input_sha256"] == hashlib.sha256(padded).hexdigest()
    assert main(arguments()) == 0
    original_receipt = read_receipt(capsys)
    assert receipt["samples_id"] == original_receipt["samples_id"]
    with pytest.raises(SystemExit) as stopped:
        main([*arguments(root=tmp_path), "--store", str(tmp_path / "store")])
    assert stopped.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert not (tmp_path / "store").exists()


def test_shipped_walkthrough_uses_actual_installed_cli_and_keeps_fixtures(
    tmp_path, capsys, monkeypatch
):
    before = fixture_hashes()
    workspace = tmp_path / "original-grid-example"
    example = ROOT / "examples/inspect_decimal_grid.py"
    monkeypatch.setattr(sys, "argv", [str(example), "--work-dir", str(workspace)])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(example), run_name="__main__")
    assert stopped.value.code == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["protected_bytes_unchanged"] is True
    assert summary["positive"]["status"] == "representable"
    assert summary["negative"]["finding_count"] == 3
    assert fixture_hashes() == before
    for name, key in (("positive.json", "positive"), ("negative.json", "negative")):
        stdout = (workspace / (name + ".receipt.json")).read_bytes()
        assert json.loads(stdout) == summary[key]
        assert stdout.endswith(b"\n")
        assert (
            summary[key]["samples_input_sha256"]
            == hashlib.sha256((workspace / "inputs" / name).read_bytes()).hexdigest()
        )
        assert summary[key]["normalized_dataset_admitted"] is False
    for name in FIXTURE_NAMES:
        assert (workspace / "inputs" / name).read_bytes() == (FIXTURES / name).read_bytes()
    assert set(workspace.iterdir()) == {
        workspace / "inputs",
        workspace / "positive.json.receipt.json",
        workspace / "negative.json.receipt.json",
    }


def test_shipped_walkthrough_refuses_existing_directory_before_any_process(
    tmp_path, capsys, monkeypatch
):
    marker = tmp_path / "keep.bin"
    marker.write_bytes(b"original-protected-bytes")

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Existing workspace must refuse before running the CLI")

    monkeypatch.setattr(subprocess, "Popen", forbidden)
    example = ROOT / "examples/inspect_decimal_grid.py"
    monkeypatch.setattr(sys, "argv", [str(example), "--work-dir", str(tmp_path)])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(example), run_name="__main__")
    assert stopped.value.code == 2
    assert marker.read_bytes() == b"original-protected-bytes"
    assert set(tmp_path.iterdir()) == {marker}
    assert "error" in json.loads(capsys.readouterr().out)
